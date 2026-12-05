"""
Standalone Intuitive Wrapper for NVIDIA KumoTabular
===================================================

A clean, user-friendly wrapper around NVIDIA's KumoTabular model.

Features:
  1. Plain Data Inputs: Accepts pandas DataFrames, NumPy arrays, or dicts.
     Automatically handles TableTensor conversion, type inference, and scaling.
  2. Flexible Weights:
     - Load from a local file: weights_path="path/to/regressor.pt"
     - Or download automatically from Hugging Face: size="small" | "medium" | "large"
  3. Clean Uncertainty API:
     Returns KumoPrediction with .median, .lower, .upper, .uncertainty, and .to_dataframe().
  4. Device Agnostic: Auto-detects CPU / CUDA or lets you specify device="cpu" | "cuda".
"""

from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple, Union
import os
import sys
import numpy as np
import pandas as pd
try:
    import torch
except ImportError:
    torch = None  # type: ignore[assignment]

try:                                   # NVIDIA's foundation-model package is optional; the rest of kernel.models must load without it
    import sdm
except ImportError:
    sdm = None

AVAILABLE = sdm is not None


def _find_checkpoint(filename: str = "regressor.pt") -> Optional[Path]:
    """Search for the checkpoint in standard project locations."""
    package_root = Path(__file__).resolve().parent.parent.parent
    candidates = [
        # 1. Main package directory checkpoints (o5-shape-preview-headless/checkpoints)
        package_root / "checkpoints" / "kumo_tabular" / filename,
        # 2. Relative to current working directory
        Path.cwd() / "checkpoints" / "kumo_tabular" / filename,
    ]
    for c in candidates:
        if c.is_file():
            return c
    return None


DEFAULT_REGRESSOR_PATH = _find_checkpoint("regressor.pt")


@dataclass
class KumoPrediction:
    """Clean container for KumoTabular prediction results."""
    median: np.ndarray          # 50th percentile (expected value)
    lower: np.ndarray           # Lower credible bound (e.g. 10th percentile for 80% CI)
    upper: np.ndarray           # Upper credible bound (e.g. 90th percentile for 80% CI)
    uncertainty: np.ndarray      # Spread: upper - lower
    quantiles_df: pd.DataFrame  # Full 999 quantiles (q001 to q999)

    def to_dataframe(self) -> pd.DataFrame:
        """Return summary predictions as a pandas DataFrame."""
        return pd.DataFrame({
            "median": self.median,
            "lower": self.lower,
            "upper": self.upper,
            "uncertainty": self.uncertainty,
        })

    def __getitem__(self, key: str) -> np.ndarray:
        if key == "median":
            return self.median
        elif key == "lower":
            return self.lower
        elif key == "upper":
            return self.upper
        elif key == "uncertainty":
            return self.uncertainty
        elif key in self.quantiles_df.columns:
            return self.quantiles_df[key].to_numpy()
        raise KeyError(f"Key '{key}' not found in KumoPrediction")


class KumoTabular:
    """
    Intuitive standalone interface for NVIDIA's KumoTabular Foundation Model.

    Dedicated regression model with 999 output quantiles.
    Defaults to managed local checkpoint in main project directory at:
    `checkpoints/kumo_tabular/regressor.pt` (size: 'large').

    Usage:
        # 1. Initialize (uses managed local large checkpoint automatically)
        model = KumoTabular()

        # 2. In-context Fit (builds KV cache of labeled examples - zero backprop!)
        model.fit(X_context, y_context)

        # 3. Predict candidates with uncertainty
        preds = model.predict(X_query, confidence=0.80)
        print(preds.median)
        print(preds.uncertainty)
    """

    def __init__(
        self,
        weights_path: Optional[str] = None,
        size: Literal["small", "medium", "large"] = "large",
        device: Optional[Union[str, torch.device]] = None,
    ):
        if torch is None or sdm is None:
            raise ImportError("The KumoTabular foundation model needs both 'torch' and 'sdm', which are not installed here. Use backend='adaptive_ensemble' for numeric data.")
        self.task_str = "regression"
        self.task = sdm.Task.regression
        self.size = size

        # Device selection
        if device is None:
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        else:
            self.device = torch.device(device)

        # Resolve weights path: prefer managed main project directory checkpoints
        resolved_weights = weights_path
        if resolved_weights is None and DEFAULT_REGRESSOR_PATH is not None:
            resolved_weights = str(DEFAULT_REGRESSOR_PATH)

        self.weights_path = resolved_weights

        # Initialize underlying high-level KumoTabular model
        if self.weights_path is not None:
            if not os.path.isfile(self.weights_path):
                raise FileNotFoundError(f"Specified weights file not found: {self.weights_path}")
            self.sdm_model = sdm.models.KumoTabular(
                task="regression",
                size=size,
                pretrained=False,
                device=self.device,
            )
            ckpt = torch.load(self.weights_path, map_location=self.device, weights_only=True)
            self.sdm_model.models[self.task].load_state_dict(ckpt, assign=True)
        else:
            # Fallback to HuggingFace cache if local file is missing
            self.sdm_model = sdm.models.KumoTabular(
                task="regression",
                size=size,
                pretrained=True,
                device=self.device,
            )

        self.sdm_model.eval()
        self._target_col = "__target__"
        self._is_fitted = False

    def _to_dataframe(self, data: Any, default_prefix: str = "feature") -> pd.DataFrame:
        """Converts inputs (numpy, list, dict, DataFrame) to pandas DataFrame."""
        if isinstance(data, pd.DataFrame):
            return data.copy()
        elif isinstance(data, pd.Series):
            return data.to_frame()
        elif isinstance(data, np.ndarray):
            if data.ndim == 1:
                return pd.DataFrame({default_prefix: data})
            cols = [f"{default_prefix}_{i}" for i in range(data.shape[1])]
            return pd.DataFrame(data, columns=cols)
        elif isinstance(data, dict):
            return pd.DataFrame(data)
        elif isinstance(data, (list, tuple)):
            arr = np.array(data)
            return self._to_dataframe(arr, default_prefix=default_prefix)
        raise TypeError(f"Unsupported data type: {type(data)}")

    def fit(
        self,
        X_context: Union[pd.DataFrame, np.ndarray, Dict[str, Any], List],
        y_context: Union[pd.DataFrame, pd.Series, np.ndarray, List],
        num_estimators: int = 2,
    ) -> KumoTabular:
        """
        Populate the Transformer's Key-Value cache with context examples.
        NOTE: This is zero-shot In-Context Learning — NO gradient updates occur.

        Args:
            X_context: Features of known runs (N rows, D features).
            y_context: Labels/metrics of known runs (N rows).
            num_estimators: Number of stochastic ensemble passes (default: 2).
        """
        df_x = self._to_dataframe(X_context, default_prefix="x")

        if isinstance(y_context, pd.Series):
            df_y = y_context.to_frame(name=self._target_col)
        elif isinstance(y_context, (np.ndarray, list)):
            df_y = pd.DataFrame({self._target_col: np.array(y_context).flatten()})
        else:
            df_y = self._to_dataframe(y_context, default_prefix=self._target_col)
            if self._target_col not in df_y.columns:
                df_y.columns = [self._target_col]

        # Combine into single DataFrame for TableTensor inference
        df_full = pd.concat([df_x.reset_index(drop=True), df_y.reset_index(drop=True)], axis=1)

        overrides = {self._target_col: "numerical"}
        stypes = sdm.infer_stypes(df_full, overrides=overrides)

        table_context = sdm.TableTensor.from_pandas(df=df_full, stypes=stypes, device=self.device)

        # Build KV cache in high-level model
        self.sdm_model.fit(
            x=table_context.drop_columns(self._target_col),
            y=table_context[:, self._target_col],
            num_estimators=num_estimators,
        )

        self._feature_cols = list(df_x.columns)
        self._is_fitted = True
        return self

    def predict(
        self,
        X_query: Union[pd.DataFrame, np.ndarray, Dict[str, Any], List],
        confidence: float = 0.80,
    ) -> KumoPrediction:
        """
        Predict values and quantiles for new query candidate rows.

        Args:
            X_query: Candidate rows to evaluate (M rows, D features).
            confidence: Desired credible interval coverage (default: 0.80 -> 80% CI).

        Returns:
            KumoPrediction object with .median, .lower, .upper, .uncertainty, .to_dataframe()
        """
        if not self._is_fitted:
            raise RuntimeError("Model has not been fitted yet! Call .fit(X_context, y_context) first.")

        df_q = self._to_dataframe(X_query, default_prefix="x")

        # Align columns
        if hasattr(self, "_feature_cols") and len(self._feature_cols) == len(df_q.columns):
            df_q.columns = self._feature_cols

        stypes = sdm.infer_stypes(df_q)
        table_query = sdm.TableTensor.from_pandas(df=df_q, stypes=stypes, device=self.device)

        # High-level predict handles un-standardization back to original scale!
        quantiles_table = self.sdm_model.predict(table_query)
        quantiles_df = quantiles_table.to_arrow().to_pandas()

        quantiles_arr = quantiles_df.to_numpy()

        # Compute percentiles for the requested confidence interval
        alpha = (1.0 - confidence) / 2.0
        lower_idx = max(1, min(998, int(round(alpha * 1000))))
        upper_idx = max(1, min(998, int(round((1.0 - alpha) * 1000))))
        median_idx = 500

        median = quantiles_arr[:, median_idx - 1]
        lower = quantiles_arr[:, lower_idx - 1]
        upper = quantiles_arr[:, upper_idx - 1]
        uncertainty = upper - lower

        return KumoPrediction(
            median=median,
            lower=lower,
            upper=upper,
            uncertainty=uncertainty,
            quantiles_df=quantiles_df,
        )

    def clear(self):
        """Clears the internal Key-Value cache."""
        self.sdm_model.clear()
        self._is_fitted = False

    def __call__(
        self,
        X_context: Any,
        y_context: Any,
        X_query: Any,
        confidence: float = 0.80,
    ) -> KumoPrediction:
        """One-shot in-context evaluation: fit and predict in a single line."""
        self.fit(X_context, y_context)
        preds = self.predict(X_query, confidence=confidence)
        self.clear()
        return preds


__all__ = ["KumoTabular", "KumoPrediction"]
