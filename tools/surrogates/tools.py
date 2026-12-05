"""
Kernel Surrogate Intelligence Tools for AI Agent.
==================================================

Comprehensive suite of 12 production-grade surrogate modeling, candidate
screening, active learning, sensitivity analysis, and multi-objective optimization
tools for the simulation agent.

Provides direct access to:
  - Adaptive Neural Ensemble (PyTorch ResMLP Deep Ensemble with active learning)
  - NVIDIA KumoTabular Foundation Model (In-context learning with 999 quantiles)

Usage:
    from tools.surrogates import surrogate_tools
    agent.tools.include(surrogate_tools)
"""

from __future__ import annotations

import math
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

import numpy as np
import pandas as pd
from ai import ToolCollection

from .store import (
    AdaptiveSurrogate,
    KumoTabular,
    KUMO_AVAILABLE,
    ManagedSurrogate,
    SurrogateStore,
    default_store,
    load_dataset,
)


def _build_surrogate_tools(store: Optional[SurrogateStore] = None) -> ToolCollection:
    """Build the 12 surrogate tools bound to a SurrogateStore."""
    surrogate_store = store or default_store
    tools = ToolCollection()

    # ─────────────────────────────────────────────────────────────────────────
    # 1. fit_surrogate
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def fit_surrogate(
        data: Union[dict, list, str],
        target: str,
        features: Optional[List[str]] = None,
        backend: Literal["kumo_tabular", "adaptive_ensemble", "auto"] = "kumo_tabular",
        surrogate_id: Optional[str] = None,
    ) -> dict:
        """Fit a neural surrogate model on simulation or experimental data.

        Learns a high-speed surrogate mapping parameters to simulation outcomes,
        providing calibrated uncertainty estimates for downstream candidate screening.

        Args:
            data: Observed experiment results as a list of dicts, dict of columns, or path to CSV/JSON.
            target: The outcome metric column to predict (e.g. 'peak_g', 'energy', 'cost').
            features: Parameter feature names to train on. If omitted, all non-target columns are used.
            backend: Surrogate architecture: 'adaptive_ensemble' (ResMLP Deep Ensemble),
                     'kumo_tabular' (NVIDIA Foundation Model), or 'auto' (selects best based on data).
            surrogate_id: Optional identifier for the trained model. Auto-generated if omitted.
        """
        try:
            df = load_dataset(data)
        except Exception as exc:
            return {"success": False, "error": f"Failed to load dataset: {exc}"}

        if target not in df.columns:
            return {
                "success": False,
                "error": f"Target column '{target}' not found in data. Available columns: {list(df.columns)}",
            }

        # Filter out rows where target is NaN
        df = df.dropna(subset=[target]).reset_index(drop=True)
        N = len(df)
        if N < 4:
            return {
                "success": False,
                "error": f"At least 4 samples required to fit a surrogate; got {N}.",
            }

        # Determine features
        if features is None:
            features = [c for c in df.columns if c != target]
        else:
            missing = [f for f in features if f not in df.columns]
            if missing:
                return {
                    "success": False,
                    "error": f"Features {missing} not found in data.",
                }

        if not features:
            return {"success": False, "error": "No feature columns provided or found."}

        # Inspect feature types
        has_non_numeric = any(
            not pd.api.types.is_numeric_dtype(df[col]) for col in features
        )

        chosen_backend = backend
        if chosen_backend == "auto":
            if has_non_numeric:
                chosen_backend = "kumo_tabular"
            else:
                chosen_backend = "adaptive_ensemble"

        if chosen_backend == "kumo_tabular" and not KUMO_AVAILABLE and not has_non_numeric:
            chosen_backend = "adaptive_ensemble"      # the foundation model is not installed; numeric data does not need it
        if chosen_backend == "kumo_tabular" and not KUMO_AVAILABLE:
            return {"success": False, "error": "Categorical features need the KumoTabular foundation model, which is not installed here (package 'sdm')."}

        if chosen_backend == "adaptive_ensemble" and has_non_numeric:
            return {
                "success": False,
                "error": "adaptive_ensemble only supports numerical features. Use 'kumo_tabular' for categorical/text features.",
            }

        # Calculate domain ranges and target statistics
        feat_ranges = {}
        for feat in features:
            if pd.api.types.is_numeric_dtype(df[feat]):
                feat_ranges[feat] = (
                    float(df[feat].min()),
                    float(df[feat].max()),
                )

        target_vals = df[target].to_numpy(dtype=float)
        target_stats = {
            "min": float(np.min(target_vals)),
            "max": float(np.max(target_vals)),
            "mean": float(np.mean(target_vals)),
            "std": float(np.std(target_vals)),
        }

        t0 = time.time()
        try:
            if chosen_backend == "adaptive_ensemble":
                if AdaptiveSurrogate is None:
                    return {
                        "success": False,
                        "error": "AdaptiveSurrogate could not be imported.",
                    }
                model = AdaptiveSurrogate()
                X_mat = df[features].to_numpy(dtype=np.float32)
                Y_mat = df[[target]].to_numpy(dtype=np.float32)
                model.fit(X_mat, Y_mat, verbose=False)
                fit_time = round(time.time() - t0, 3)

                # Training evaluation metrics
                preds_mean, _ = model.predict(X_mat)
                residuals = Y_mat.flatten() - preds_mean.flatten()
                mae = float(np.mean(np.abs(residuals)))
                rmse = float(np.sqrt(np.mean(residuals**2)))
                y_var = float(np.var(Y_mat.flatten()))
                r2 = float(1.0 - (rmse**2) / (y_var + 1e-8)) if y_var > 1e-8 else 1.0

            elif chosen_backend == "kumo_tabular":
                if KumoTabular is None:
                    return {
                        "success": False,
                        "error": "KumoTabular could not be imported.",
                    }
                model = KumoTabular(size="large")
                model.fit(df[features], df[target], num_estimators=2)
                fit_time = round(time.time() - t0, 3)

                # Quick self-prediction metrics
                preds = model.predict(df[features], confidence=0.80)
                residuals = target_vals - preds.median
                mae = float(np.mean(np.abs(residuals)))
                rmse = float(np.sqrt(np.mean(residuals**2)))
                y_var = float(np.var(target_vals))
                r2 = float(1.0 - (rmse**2) / (y_var + 1e-8)) if y_var > 1e-8 else 1.0
            else:
                return {"success": False, "error": f"Unsupported backend: {chosen_backend}"}

        except Exception as exc:
            return {"success": False, "error": f"Model training failed: {exc}"}

        s_id = surrogate_id or f"surr_{target}_{uuid.uuid4().hex[:6]}"
        managed = ManagedSurrogate(
            surrogate_id=s_id,
            backend=chosen_backend,
            model=model,
            features=features,
            target=target,
            feature_ranges=feat_ranges,
            target_stats=target_stats,
            fit_metrics={
                "r2_score": round(r2, 4),
                "mae": round(mae, 4),
                "rmse": round(rmse, 4),
                "fit_time_sec": fit_time,
            },
            training_samples=N,
        )
        surrogate_store.register(managed)

        return {
            "success": True,
            "surrogate_id": s_id,
            "backend": chosen_backend,
            "training_samples": N,
            "features": features,
            "target": target,
            "fit_metrics": managed.fit_metrics,
            "target_statistics": target_stats,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 2. predict_surrogate
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def predict_surrogate(
        surrogate_id: str,
        candidates: Union[list, dict, str],
        confidence: float = 0.80,
    ) -> dict:
        """Predict outcomes and credible intervals for candidate configurations.

        Args:
            surrogate_id: ID of the fitted surrogate model.
            candidates: List of parameter dicts, single parameter dict, or path to candidate CSV/JSON.
            confidence: Credible interval coverage between 0.50 and 0.99 (default: 0.80).
        """
        managed = surrogate_store.get(surrogate_id)
        if not managed:
            return {
                "success": False,
                "error": f"Surrogate '{surrogate_id}' not found. Call list_surrogates to view available models.",
            }

        try:
            df_candidates = load_dataset(candidates)
        except Exception as exc:
            return {"success": False, "error": f"Failed to load candidate input: {exc}"}

        if len(df_candidates) == 0:
            return {"success": False, "error": "Empty candidates provided."}

        # Verify required features exist
        missing = [f for f in managed.features if f not in df_candidates.columns]
        if missing:
            return {
                "success": False,
                "error": f"Candidate data missing required features: {missing}",
            }

        try:
            preds = managed.predict_unified(df_candidates, confidence=confidence)
            return {
                "success": True,
                "surrogate_id": surrogate_id,
                "target": managed.target,
                "confidence_level": confidence,
                "count": len(preds),
                "predictions": preds,
            }
        except Exception as exc:
            return {"success": False, "error": f"Prediction failed: {exc}"}

    # ─────────────────────────────────────────────────────────────────────────
    # 3. screen_candidates
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def screen_candidates(
        surrogate_id: str,
        candidates: Union[list, dict, str],
        goal: Literal["minimize", "maximize"] = "minimize",
        constraints: Optional[Dict[str, Dict[str, float]]] = None,
        top_k: int = 5,
        max_uncertainty: Optional[float] = None,
    ) -> dict:
        """Screen and rank candidate configurations against constraints in milliseconds.

        Evaluates hundreds or thousands of candidate parameters, eliminates infeasible
        or overly uncertain designs, and returns the top performing candidates.

        Args:
            surrogate_id: ID of the fitted surrogate.
            candidates: Candidate parameter configurations (list of dicts, or CSV/JSON path).
            goal: Optimization goal: 'minimize' or 'maximize' the surrogate's target.
            constraints: Optional parameter or target limits, e.g. {'mass': {'max': 1.5}, 'cost': {'max': 20.0}}.
            top_k: Number of top candidates to return (default: 5).
            max_uncertainty: Optional filter discarding candidates whose uncertainty exceeds this value.
        """
        managed = surrogate_store.get(surrogate_id)
        if not managed:
            return {"success": False, "error": f"Surrogate '{surrogate_id}' not found."}

        try:
            df_candidates = load_dataset(candidates)
        except Exception as exc:
            return {"success": False, "error": f"Failed to load candidates: {exc}"}

        total_screened = len(df_candidates)
        if total_screened == 0:
            return {"success": False, "error": "Candidates dataset is empty."}

        preds = managed.predict_unified(df_candidates, confidence=0.80)

        # Apply constraints and filters
        feasible_items = []
        for p in preds:
            params = p["parameters"]
            val = p["median"]
            unc = p["uncertainty"]

            # Uncertainty check
            if max_uncertainty is not None and unc > max_uncertainty:
                continue

            # Constraints check
            violates = False
            if constraints:
                for var_name, bounds in constraints.items():
                    test_val = params.get(var_name, val if var_name == managed.target else None)
                    if test_val is None:
                        continue
                    if "min" in bounds and test_val < bounds["min"]:
                        violates = True
                        break
                    if "max" in bounds and test_val > bounds["max"]:
                        violates = True
                        break

            if not violates:
                feasible_items.append(p)

        reverse_sort = goal == "maximize"
        feasible_items.sort(key=lambda x: x["median"], reverse=reverse_sort)
        top_candidates = feasible_items[:top_k]

        summary = (
            f"Screened {total_screened} candidates. {len(feasible_items)} were feasible. "
            f"Top design achieved predicted {managed.target}={top_candidates[0]['median'] if top_candidates else 'N/A'} "
            f"({goal}d)."
        )

        return {
            "success": True,
            "surrogate_id": surrogate_id,
            "target": managed.target,
            "goal": goal,
            "total_screened": total_screened,
            "feasible_count": len(feasible_items),
            "top_candidates": top_candidates,
            "summary": summary,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 4. acquire_next_experiments
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def acquire_next_experiments(
        surrogate_id: str,
        candidate_pool: Optional[Union[list, str]] = None,
        parameter_ranges: Optional[Dict[str, Dict[str, Any]]] = None,
        strategy: Literal["ucb", "lcb", "max_uncertainty", "expected_improvement"] = "ucb",
        batch_size: int = 3,
        goal: Literal["minimize", "maximize"] = "minimize",
        beta: float = 2.0,
    ) -> dict:
        """Active learning acquisition: Suggest the most informative experiments to run next.

        Uses Bayesian acquisition functions (LCB/UCB, Expected Improvement, Maximum Epistemic Uncertainty)
        to identify the next parameter points that maximize simulation progress and resolve model blind spots.

        Args:
            surrogate_id: ID of the fitted surrogate.
            candidate_pool: Optional list of candidate dicts or CSV path to sample from.
            parameter_ranges: Optional search space bounds (e.g. {'mass': {'min': 0.1, 'max': 2.0}})
                              used to auto-generate a diverse candidate pool if candidate_pool is omitted.
            strategy: Acquisition method:
                      - 'ucb' / 'lcb': Lower/Upper confidence bound (balance exploration & exploitation)
                      - 'max_uncertainty': Pure epistemic exploration to resolve model blind spots
                      - 'expected_improvement': Maginitude of anticipated improvement over current best
            batch_size: Number of experiment configurations to suggest (default: 3).
            goal: 'minimize' or 'maximize' target metric.
            beta: Exploration trade-off weight (higher = more exploration of unknown parameter space).
        """
        managed = surrogate_store.get(surrogate_id)
        if not managed:
            return {"success": False, "error": f"Surrogate '{surrogate_id}' not found."}

        # Resolve pool
        if candidate_pool is not None:
            df_pool = load_dataset(candidate_pool)
        elif parameter_ranges is not None:
            # Generate Latin Hypercube candidate pool across bounds
            from scipy.stats.qmc import LatinHypercube

            num_pool = max(400, batch_size * 100)
            dim = len(parameter_ranges)
            sampler = LatinHypercube(d=dim, seed=42)
            sample_unit = sampler.random(n=num_pool)

            pool_records = []
            param_names = list(parameter_ranges.keys())
            for row in sample_unit:
                rec = {}
                for j, p_name in enumerate(param_names):
                    cfg = parameter_ranges[p_name]
                    p_min = cfg.get("min", 0.0)
                    p_max = cfg.get("max", 1.0)
                    val = p_min + row[j] * (p_max - p_min)
                    if cfg.get("type") == "int":
                        val = int(round(val))
                    else:
                        val = round(float(val), 5)
                    rec[p_name] = val
                pool_records.append(rec)
            df_pool = pd.DataFrame(pool_records)
        else:
            return {
                "success": False,
                "error": "Either candidate_pool or parameter_ranges must be provided.",
            }

        preds = managed.predict_unified(df_pool, confidence=0.80)
        best_known = (
            managed.target_stats.get("min", 0.0)
            if goal == "minimize"
            else managed.target_stats.get("max", 0.0)
        )

        scored_candidates = []
        for p in preds:
            m = p["median"]
            unc = p["uncertainty"]
            # approx std from uncertainty span
            sigma = unc / 2.56

            if strategy in ["ucb", "lcb"]:
                if goal == "minimize":
                    # We want to minimize, so lower median is good, high unc is good
                    acq_score = -(m - beta * sigma)
                else:
                    acq_score = m + beta * sigma
            elif strategy == "max_uncertainty":
                acq_score = unc
            elif strategy == "expected_improvement":
                diff = (best_known - m) if goal == "minimize" else (m - best_known)
                if sigma > 1e-6:
                    z = diff / sigma
                    from scipy.stats import norm

                    ei = diff * norm.cdf(z) + sigma * norm.pdf(z)
                else:
                    ei = max(0.0, diff)
                acq_score = float(ei)
            else:
                acq_score = unc

            scored_candidates.append({**p, "acquisition_score": float(acq_score)})

        scored_candidates.sort(key=lambda x: x["acquisition_score"], reverse=True)

        # Select diverse top candidates
        selected = []
        for cand in scored_candidates:
            if len(selected) >= batch_size:
                break
            selected.append(cand)

        suggestions = []
        for rank, item in enumerate(selected, 1):
            suggestions.append({
                "rank": rank,
                "parameters": item["parameters"],
                "predicted_value": item["median"],
                "uncertainty_spread": item["uncertainty"],
                "acquisition_score": round(item["acquisition_score"], 4),
                "rationale": (
                    f"Acquisition strategy '{strategy}' ranked this parameter point #{rank} "
                    f"with predicted {managed.target}={item['median']} (±{round(item['uncertainty']/2, 3)})."
                ),
            })

        return {
            "success": True,
            "surrogate_id": surrogate_id,
            "target": managed.target,
            "strategy": strategy,
            "goal": goal,
            "suggested_experiments": suggestions,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 5. generate_candidate_space
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def generate_candidate_space(
        parameter_ranges: Dict[str, Dict[str, Any]],
        num_samples: int = 500,
        sampling_method: Literal["lhs", "sobol", "uniform"] = "lhs",
        output_path: Optional[str] = None,
    ) -> dict:
        """Procedurally generate candidate design configurations across parameter ranges.

        Creates space-filling design configurations using Latin Hypercube (LHS),
        Sobol sequences, or Uniform random sampling, supporting float, int, and categorical choices.

        Args:
            parameter_ranges: Dictionary defining each parameter. Example:
                              {'mass': {'min': 0.1, 'max': 2.0, 'type': 'float'},
                               'fins': {'min': 2, 'max': 6, 'type': 'int'},
                               'material': {'values': ['plastic', 'aluminum', 'carbon'], 'type': 'categorical'}}
            num_samples: Number of candidate parameter sets to generate (default: 500).
            sampling_method: 'lhs' (Latin Hypercube), 'sobol' (Sobol sequence), or 'uniform'.
            output_path: Optional file path (CSV or JSON) to save the generated candidate space.
        """
        if not parameter_ranges:
            return {"success": False, "error": "parameter_ranges cannot be empty."}

        param_names = list(parameter_ranges.keys())
        num_params = len(param_names)

        # Separate numeric vs categorical
        numeric_params = []
        categorical_params = []
        for p in param_names:
            p_type = parameter_ranges[p].get("type", "float")
            if p_type == "categorical" or "values" in parameter_ranges[p]:
                categorical_params.append(p)
            else:
                numeric_params.append(p)

        n_num = len(numeric_params)
        if n_num > 0:
            if sampling_method == "lhs":
                from scipy.stats.qmc import LatinHypercube

                sampler = LatinHypercube(d=n_num, seed=np.random.randint(1, 10000))
                raw_matrix = sampler.random(n=num_samples)
            elif sampling_method == "sobol":
                from scipy.stats.qmc import Sobol

                # Sobol requires power of 2 for optimal balance
                m_pow = int(math.ceil(math.log2(max(num_samples, 2))))
                sampler = Sobol(d=n_num, seed=np.random.randint(1, 10000))
                raw_matrix = sampler.random_base2(m=m_pow)[:num_samples]
            else:
                raw_matrix = np.random.uniform(0.0, 1.0, size=(num_samples, n_num))
        else:
            raw_matrix = np.empty((num_samples, 0))

        candidates = []
        for i in range(num_samples):
            rec = {}
            for j, p_name in enumerate(numeric_params):
                cfg = parameter_ranges[p_name]
                p_min = float(cfg.get("min", 0.0))
                p_max = float(cfg.get("max", 1.0))
                val = p_min + raw_matrix[i, j] * (p_max - p_min)
                if cfg.get("type") == "int":
                    rec[p_name] = int(round(val))
                else:
                    rec[p_name] = round(float(val), 5)

            for p_name in categorical_params:
                choices = parameter_ranges[p_name].get("values", [])
                if choices:
                    rec[p_name] = np.random.choice(choices)

            candidates.append(rec)

        df_out = pd.DataFrame(candidates)
        saved_file = None
        if output_path:
            try:
                from tools.tool_scope import tool_scope
            except ImportError:
                p = Path(output_path).resolve()
            else:
                try:
                    p = tool_scope.resolve(output_path, write=True)
                except ValueError as exc:
                    return {"success": False, "error": str(exc)}
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.suffix.lower() == ".json":
                df_out.to_json(p, orient="records", indent=2)
            else:
                df_out.to_csv(p, index=False)
            saved_file = str(p)

        return {
            "success": True,
            "num_generated": len(candidates),
            "sampling_method": sampling_method,
            "parameters": param_names,
            "output_path": saved_file,
            "sample_preview": candidates[:5],
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 6. benchmark_surrogates
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def benchmark_surrogates(
        data: Union[dict, list, str],
        target: str,
        features: Optional[List[str]] = None,
        k_folds: int = 3,
    ) -> dict:
        """Compare and benchmark surrogate architectures on a dataset via K-fold cross validation.

        Runs cross-validation bake-off between Adaptive Neural Ensemble and NVIDIA KumoTabular,
        measuring MAE, RMSE, R² accuracy, training speed, and inference latency.

        Args:
            data: Dataset as list of dicts, dict of columns, or file path.
            target: Outcome column name to predict.
            features: Input parameters list (defaults to all non-target columns).
            k_folds: Number of cross-validation folds (default: 3).
        """
        try:
            df = load_dataset(data)
        except Exception as exc:
            return {"success": False, "error": f"Failed to load dataset: {exc}"}

        if target not in df.columns:
            return {"success": False, "error": f"Target '{target}' not in data."}

        df = df.dropna(subset=[target]).reset_index(drop=True)
        N = len(df)
        if N < 6:
            return {"success": False, "error": f"Need at least 6 samples for cross-validation; got {N}."}

        if features is None:
            features = [c for c in df.columns if c != target]

        has_non_numeric = any(
            not pd.api.types.is_numeric_dtype(df[col]) for col in features
        )

        from sklearn.model_selection import KFold
        kf = KFold(n_splits=k_folds, shuffle=True, random_state=42)

        models_to_test = ["kumo_tabular"] if KUMO_AVAILABLE else []
        if not has_non_numeric:
            models_to_test.append("adaptive_ensemble")
        if not models_to_test:
            return {"success": False, "error": "Categorical features need the KumoTabular foundation model, which is not installed here (package 'sdm')."}

        leaderboard = []

        for m_name in models_to_test:
            maes, rmses, r2s, fit_times, latencies = [], [], [], [], []

            for train_idx, test_idx in kf.split(df):
                df_tr, df_te = df.iloc[train_idx], df.iloc[test_idx]
                y_true = df_te[target].to_numpy(dtype=float)

                t0 = time.time()
                if m_name == "adaptive_ensemble":
                    model = AdaptiveSurrogate()
                    X_tr = df_tr[features].to_numpy(dtype=np.float32)
                    Y_tr = df_tr[[target]].to_numpy(dtype=np.float32)
                    model.fit(X_tr, Y_tr, verbose=False)
                    fit_dur = time.time() - t0

                    t_inf = time.time()
                    X_te = df_te[features].to_numpy(dtype=np.float32)
                    y_pred, _ = model.predict(X_te)
                    y_pred = y_pred.flatten()
                    lat = (time.time() - t_inf) / max(len(df_te), 1) * 1000.0

                elif m_name == "kumo_tabular":
                    model = KumoTabular(size="large")
                    model.fit(df_tr[features], df_tr[target], num_estimators=2)
                    fit_dur = time.time() - t0

                    t_inf = time.time()
                    preds = model.predict(df_te[features], confidence=0.80)
                    y_pred = preds.median.flatten()
                    lat = (time.time() - t_inf) / max(len(df_te), 1) * 1000.0

                res = y_true - y_pred
                mae = float(np.mean(np.abs(res)))
                rmse = float(np.sqrt(np.mean(res**2)))
                y_var = float(np.var(y_true))
                r2 = float(1.0 - (rmse**2) / (y_var + 1e-8)) if y_var > 1e-8 else 1.0

                maes.append(mae)
                rmses.append(rmse)
                r2s.append(r2)
                fit_times.append(fit_dur)
                latencies.append(lat)

            leaderboard.append({
                "backend": m_name,
                "mae": round(float(np.mean(maes)), 4),
                "rmse": round(float(np.mean(rmses)), 4),
                "r2_score": round(float(np.mean(r2s)), 4),
                "avg_fit_time_sec": round(float(np.mean(fit_times)), 3),
                "avg_latency_ms_per_sample": round(float(np.mean(latencies)), 2),
            })

        leaderboard.sort(key=lambda x: x["mae"])
        best = leaderboard[0]
        rec_text = (
            f"Recommended Backend: '{best['backend']}' with lowest test MAE of {best['mae']} "
            f"and R² of {best['r2_score']} across {k_folds}-fold cross validation."
        )

        return {
            "success": True,
            "target": target,
            "k_folds": k_folds,
            "samples": N,
            "leaderboard": leaderboard,
            "recommendation": rec_text,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 7. get_feature_sensitivity
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def get_feature_sensitivity(
        surrogate_id: str,
        num_samples: int = 200,
    ) -> dict:
        """Global sensitivity analysis: Determine which parameters drive the simulation outcome.

        Calculates variance-based sensitivity indices for each input parameter,
        revealing dominant physical drivers and negligible variables.

        Args:
            surrogate_id: ID of the fitted surrogate.
            num_samples: Number of perturbation samples used for sensitivity integration (default: 200).
        """
        managed = surrogate_store.get(surrogate_id)
        if not managed:
            return {"success": False, "error": f"Surrogate '{surrogate_id}' not found."}

        features = managed.features
        if not managed.feature_ranges:
            return {"success": False, "error": "No numerical feature ranges available for sensitivity analysis."}

        # Generate base design points
        base_records = []
        for _ in range(num_samples):
            rec = {}
            for f in features:
                if f in managed.feature_ranges:
                    f_min, f_max = managed.feature_ranges[f]
                    rec[f] = np.random.uniform(f_min, f_max)
                else:
                    rec[f] = 0.0
            base_records.append(rec)

        df_base = pd.DataFrame(base_records)
        base_preds = managed.predict_unified(df_base)
        y_base = np.array([p["median"] for p in base_preds])
        y_span = max(float(np.std(y_base)), 1e-6)

        sensitivities = {}
        for f in features:
            if f not in managed.feature_ranges:
                sensitivities[f] = 0.0
                continue

            f_min, f_max = managed.feature_ranges[f]
            span = f_max - f_min
            delta = 0.10 * span  # 10% perturbation

            df_perturbed = df_base.copy()
            df_perturbed[f] = np.clip(df_perturbed[f] + delta, f_min, f_max)
            pert_preds = managed.predict_unified(df_perturbed)
            y_pert = np.array([p["median"] for p in pert_preds])

            mean_abs_diff = float(np.mean(np.abs(y_pert - y_base)))
            sensitivities[f] = mean_abs_diff

        total = sum(sensitivities.values())
        if total > 1e-8:
            pct_sensitivities = {k: round(v / total * 100.0, 2) for k, v in sensitivities.items()}
        else:
            pct_sensitivities = {k: round(100.0 / len(features), 2) for k in features}

        ranked_params = sorted(pct_sensitivities.items(), key=lambda x: x[1], reverse=True)

        return {
            "success": True,
            "surrogate_id": surrogate_id,
            "target": managed.target,
            "relative_importance_percentage": pct_sensitivities,
            "dominant_parameters": [k for k, _ in ranked_params],
            "top_driver": ranked_params[0][0] if ranked_params else "None",
            "summary": (
                f"Parameter '{ranked_params[0][0]}' is the dominant physical driver, "
                f"accounting for {ranked_params[0][1]}% of response sensitivity."
            ),
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 8. find_pareto_front
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def find_pareto_front(
        surrogate_ids: Dict[str, str],
        candidates: Union[list, str],
        objectives: Dict[str, Literal["minimize", "maximize"]],
        max_results: int = 10,
    ) -> dict:
        """Identify optimal multi-objective trade-off candidates (Pareto Frontier).

        Finds non-dominated solutions where improving one objective (e.g. reducing cost)
        is impossible without worsening another (e.g. reducing structural safety).

        Args:
            surrogate_ids: Mapping of metric names to their surrogate IDs, e.g. {'cost': 'surr_cost', 'peak_g': 'surr_peak_g'}.
            candidates: Candidate designs to evaluate (list of dicts or CSV path).
            objectives: Optimization direction for each metric, e.g. {'cost': 'minimize', 'peak_g': 'minimize'}.
            max_results: Maximum non-dominated Pareto configurations to return (default: 10).
        """
        for metric, s_id in surrogate_ids.items():
            if not surrogate_store.get(s_id):
                return {"success": False, "error": f"Surrogate '{s_id}' for metric '{metric}' not found."}

        try:
            df_cand = load_dataset(candidates)
        except Exception as exc:
            return {"success": False, "error": f"Failed to load candidates: {exc}"}

        N = len(df_cand)
        if N == 0:
            return {"success": False, "error": "Empty candidates dataset."}

        # Predict all objectives
        obj_values = {}
        for metric, s_id in surrogate_ids.items():
            m = surrogate_store.get(s_id)
            preds = m.predict_unified(df_cand)
            obj_values[metric] = np.array([p["median"] for p in preds])

        # Standardize so that all objectives are MINIMIZE
        metrics_list = list(objectives.keys())
        standardized_matrix = np.zeros((N, len(metrics_list)), dtype=float)
        for j, m_name in enumerate(metrics_list):
            vals = obj_values[m_name]
            if objectives[m_name] == "maximize":
                standardized_matrix[:, j] = -vals
            else:
                standardized_matrix[:, j] = vals

        # Non-dominated sorting
        is_pareto = np.ones(N, dtype=bool)
        for i in range(N):
            if not is_pareto[i]:
                continue
            for k in range(N):
                if i != k and is_pareto[k]:
                    # Check if k dominates i
                    if np.all(standardized_matrix[k] <= standardized_matrix[i]) and np.any(
                        standardized_matrix[k] < standardized_matrix[i]
                    ):
                        is_pareto[i] = False
                        break

        pareto_indices = np.where(is_pareto)[0]

        results = []
        for idx in pareto_indices[:max_results]:
            row_dict = df_cand.iloc[idx].to_dict()
            pred_metrics = {m: float(obj_values[m][idx]) for m in metrics_list}
            results.append({
                "parameters": row_dict,
                "predicted_metrics": pred_metrics,
            })

        return {
            "success": True,
            "total_candidates": N,
            "pareto_optimal_count": int(np.sum(is_pareto)),
            "objectives": objectives,
            "pareto_frontier": results,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 9. solve_inverse_target
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def solve_inverse_target(
        surrogate_id: str,
        target_value: float,
        parameter_ranges: Optional[Dict[str, Dict[str, Any]]] = None,
        candidate_pool: Optional[Union[list, str]] = None,
        tolerance: Optional[float] = None,
        top_k: int = 3,
    ) -> dict:
        """Goal seeking: Find parameter configurations that hit an exact simulation target value.

        Inverts the surrogate model to answer: 'What physical dimensions or parameters
        will yield an exact outcome of Y = target_value?'

        Args:
            surrogate_id: ID of the fitted surrogate.
            target_value: Desired scalar outcome to achieve.
            parameter_ranges: Search space bounds to generate candidate pool if not provided.
            candidate_pool: Optional pre-defined candidate list or file path.
            tolerance: Optional maximum acceptable absolute error |predicted - target_value|.
            top_k: Number of best-matching configurations to return (default: 3).
        """
        managed = surrogate_store.get(surrogate_id)
        if not managed:
            return {"success": False, "error": f"Surrogate '{surrogate_id}' not found."}

        if candidate_pool is not None:
            df_pool = load_dataset(candidate_pool)
        elif parameter_ranges is not None:
            # Generate 1000 LHS points
            from scipy.stats.qmc import LatinHypercube

            dim = len(parameter_ranges)
            sampler = LatinHypercube(d=dim, seed=123)
            samples = sampler.random(n=1000)
            records = []
            param_names = list(parameter_ranges.keys())
            for row in samples:
                rec = {}
                for j, p in enumerate(param_names):
                    p_min = parameter_ranges[p].get("min", 0.0)
                    p_max = parameter_ranges[p].get("max", 1.0)
                    val = p_min + row[j] * (p_max - p_min)
                    rec[p] = round(float(val), 5)
                records.append(rec)
            df_pool = pd.DataFrame(records)
        else:
            return {"success": False, "error": "Either parameter_ranges or candidate_pool must be provided."}

        preds = managed.predict_unified(df_pool)

        matched = []
        for p in preds:
            val = p["median"]
            diff = abs(val - target_value)
            if tolerance is not None and diff > tolerance:
                continue
            matched.append({
                "parameters": p["parameters"],
                "predicted_value": val,
                "target_delta": round(diff, 5),
                "uncertainty_spread": p["uncertainty"],
            })

        matched.sort(key=lambda x: (x["target_delta"], x["uncertainty_spread"]))
        best = matched[:top_k]

        return {
            "success": True,
            "surrogate_id": surrogate_id,
            "target": managed.target,
            "desired_target_value": target_value,
            "tolerance": tolerance,
            "matches_found": len(matched),
            "solutions": best,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 10. inspect_surrogate
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def inspect_surrogate(surrogate_id: str) -> dict:
        """Inspect a trained surrogate's architecture, domain ranges, fit quality, and health.

        Args:
            surrogate_id: Identifier of the surrogate model to inspect.
        """
        managed = surrogate_store.get(surrogate_id)
        if not managed:
            return {"success": False, "error": f"Surrogate '{surrogate_id}' not found."}

        return {
            "success": True,
            "surrogate_id": managed.surrogate_id,
            "backend": managed.backend,
            "training_samples": managed.training_samples,
            "features": managed.features,
            "feature_ranges": managed.feature_ranges,
            "target": managed.target,
            "target_statistics": managed.target_stats,
            "fit_metrics": managed.fit_metrics,
            "created_at": managed.created_at,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 11. list_surrogates
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def list_surrogates() -> dict:
        """List all active surrogate models currently loaded in memory."""
        all_models = surrogate_store.list_all()
        return {
            "success": True,
            "count": len(all_models),
            "surrogates": all_models,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 12. delete_surrogate
    # ─────────────────────────────────────────────────────────────────────────
    @tools
    def delete_surrogate(surrogate_id: str) -> dict:
        """Remove a trained surrogate model from memory or delete all models.

        Args:
            surrogate_id: The ID of the surrogate to remove, or 'all' to clear all models.
        """
        if surrogate_id.lower() == "all":
            surrogate_store.clear()
            return {"success": True, "message": "All surrogates deleted from memory."}

        deleted = surrogate_store.delete(surrogate_id)
        if not deleted:
            return {"success": False, "error": f"Surrogate '{surrogate_id}' not found."}

        return {"success": True, "deleted_id": surrogate_id}

    fn_map = {
        "fit_surrogate": fit_surrogate,
        "predict_surrogate": predict_surrogate,
        "screen_candidates": screen_candidates,
        "acquire_next_experiments": acquire_next_experiments,
        "generate_candidate_space": generate_candidate_space,
        "benchmark_surrogates": benchmark_surrogates,
        "get_feature_sensitivity": get_feature_sensitivity,
        "find_pareto_front": find_pareto_front,
        "solve_inverse_target": solve_inverse_target,
        "inspect_surrogate": inspect_surrogate,
        "list_surrogates": list_surrogates,
        "delete_surrogate": delete_surrogate,
    }
    tools.get = lambda name: fn_map.get(name)
    tools.list_names = lambda: list(fn_map.keys())
    tools.functions = fn_map

    return tools


# Default exported collection for direct inclusion: agent.tools.include(surrogate_tools)
surrogate_tools = _build_surrogate_tools(default_store)

# Direct functional exports bound to default_store
fit_surrogate = surrogate_tools.get("fit_surrogate")
predict_surrogate = surrogate_tools.get("predict_surrogate")
screen_candidates = surrogate_tools.get("screen_candidates")
acquire_next_experiments = surrogate_tools.get("acquire_next_experiments")
generate_candidate_space = surrogate_tools.get("generate_candidate_space")
benchmark_surrogates = surrogate_tools.get("benchmark_surrogates")
get_feature_sensitivity = surrogate_tools.get("get_feature_sensitivity")
find_pareto_front = surrogate_tools.get("find_pareto_front")
solve_inverse_target = surrogate_tools.get("solve_inverse_target")
inspect_surrogate = surrogate_tools.get("inspect_surrogate")
list_surrogates = surrogate_tools.get("list_surrogates")
delete_surrogate = surrogate_tools.get("delete_surrogate")
