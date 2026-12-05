"""
In-Memory Surrogate Store for Kernel Simulation Intelligence.
=============================================================

Manages in-memory lifecycle of trained surrogate models (AdaptiveSurrogate
and KumoTabular) with automatic domain boundary tracking, unified uncertainty
inference, and dataset loaders.
"""

from __future__ import annotations

import math
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple, Union

import numpy as np
import pandas as pd
try:
    import torch
except ImportError:
    torch = None  # type: ignore[assignment]

# Ensure headless root is in sys.path
_HEADLESS_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_HEADLESS_ROOT) not in sys.path:
    sys.path.insert(0, str(_HEADLESS_ROOT))

try:
    from kernel.models import AdaptiveSurrogate, SurrogateConfig, KumoTabular, KUMO_AVAILABLE
except ImportError:
    KUMO_AVAILABLE = False
    AdaptiveSurrogate = None
    SurrogateConfig = None
    KumoTabular = None


def load_dataset(data: Union[dict, list, str, Path, pd.DataFrame]) -> pd.DataFrame:
    """Load arbitrary user data formats into a clean pandas DataFrame."""
    if isinstance(data, pd.DataFrame):
        return data.copy()
    elif isinstance(data, dict):
        if all(isinstance(v, list) for v in data.values()):
            return pd.DataFrame(data)
        return pd.DataFrame([data])
    elif isinstance(data, list):
        if not data:
            raise ValueError("Input dataset list is empty.")
        if isinstance(data[0], dict):
            return pd.DataFrame(data)
        elif isinstance(data[0], (list, tuple)):
            cols = [f"col_{i}" for i in range(len(data[0]))]
            return pd.DataFrame(data, columns=cols)
        raise ValueError("Unsupported list structure for dataset.")
    elif isinstance(data, (str, Path)):
        try:
            from tools.tool_scope import tool_scope
        except ImportError:
            csv_path = Path(data).resolve()
        else:
            csv_path = tool_scope.resolve(data, must_exist=True)

        if not csv_path.is_file():
            raise FileNotFoundError(f"Dataset CSV file not found: {csv_path}")
        return pd.read_csv(csv_path)
    raise TypeError(f"Unsupported dataset type: {type(data)}")


@dataclass
class ManagedSurrogate:
    """A registered surrogate model in the store."""
    surrogate_id: str
    backend: Literal["adaptive_ensemble", "kumo_tabular"]
    model: Any
    features: List[str]
    target: str
    feature_ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    target_stats: Dict[str, float] = field(default_factory=dict)
    fit_metrics: Dict[str, Any] = field(default_factory=dict)
    training_samples: int = 0
    created_at: float = field(default_factory=time.time)

    def is_in_domain(self, query_dict: Dict[str, float]) -> Tuple[bool, List[str]]:
        """Check if parameter candidate lies within the trained envelope."""
        violations = []
        for feat, val in query_dict.items():
            if feat in self.feature_ranges:
                f_min, f_max = self.feature_ranges[feat]
                margin = (f_max - f_min) * 0.10
                if val < (f_min - margin) or val > (f_max + margin):
                    violations.append(f"{feat}={val:.4g} outside [{f_min:.4g}, {f_max:.4g}]")
        return len(violations) == 0, violations

    def predict_unified(
        self,
        df_query: pd.DataFrame,
        confidence: float = 0.80,
    ) -> List[Dict[str, Any]]:
        """
        Produce predictions with calibrated uncertainty.
        Returns:
            List of dicts with keys: parameters, median, lower, upper, uncertainty.
        """
        for feat in self.features:
            if feat not in df_query.columns:
                raise ValueError(f"Missing required feature: '{feat}'")

        if self.backend == "adaptive_ensemble":
            X_tensor = torch.tensor(df_query[self.features].to_numpy(dtype=np.float32))
            mean_arr, std_arr = self.model.predict(X_tensor)
            mean_1d = mean_arr.flatten()
            std_1d = std_arr.flatten()

            z = 1.2816 if confidence == 0.80 else 1.95996
            lower_1d = mean_1d - z * std_1d
            upper_1d = mean_1d + z * std_1d
            uncertainty_1d = upper_1d - lower_1d

        elif self.backend == "kumo_tabular":
            preds = self.model.predict(df_query[self.features], confidence=confidence)
            mean_1d = preds.median.flatten()
            lower_1d = preds.lower.flatten()
            upper_1d = preds.upper.flatten()
            uncertainty_1d = preds.uncertainty.flatten()

        else:
            raise ValueError(f"Unknown backend: {self.backend}")

        results = []
        for i in range(len(df_query)):
            params = {f: float(df_query.iloc[i][f]) for f in self.features}
            results.append({
                "parameters": params,
                "median": round(float(mean_1d[i]), 6),
                "lower": round(float(lower_1d[i]), 6),
                "upper": round(float(upper_1d[i]), 6),
                "uncertainty": round(float(uncertainty_1d[i]), 6),
            })
        return results


class SurrogateStore:
    """Registry maintaining active surrogate models."""

    def __init__(self):
        self._surrogates: Dict[str, ManagedSurrogate] = {}

    def register(self, surrogate: ManagedSurrogate):
        self._surrogates[surrogate.surrogate_id] = surrogate

    def get(self, surrogate_id: str) -> Optional[ManagedSurrogate]:
        return self._surrogates.get(surrogate_id)

    def delete(self, surrogate_id: str) -> bool:
        if surrogate_id in self._surrogates:
            del self._surrogates[surrogate_id]
            return True
        return False

    def list_all(self) -> List[Dict[str, Any]]:
        return [
            {
                "surrogate_id": s.surrogate_id,
                "backend": s.backend,
                "target": s.target,
                "features": s.features,
                "training_samples": s.training_samples,
                "fit_metrics": s.fit_metrics,
            }
            for s in self._surrogates.values()
        ]

    def clear(self):
        self._surrogates.clear()


default_store = SurrogateStore()

__all__ = [
    "AdaptiveSurrogate",
    "SurrogateConfig",
    "KumoTabular",
    "ManagedSurrogate",
    "SurrogateStore",
    "default_store",
    "load_dataset",
]
