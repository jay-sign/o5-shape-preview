"""
Adaptive Neural Surrogate v3 — Residual MLP Deep Ensemble
==========================================================

Combines:
  - ResBlock backbone with skip connections (capacity & gradient flow)
  - AdamW optimizer + Cosine Annealing with Warm Restarts
  - Bootstrap bagging for ensemble diversity & calibrated epistemic uncertainty
  - Early stopping with validation split (prevents overfitting on small/high-dim data)
  - Min-Max input normalization preserving bounded parameter ranges
  - Input noise injection & gradient clipping for training stability
  - Adaptive architecture auto-sizing based on sample count / dimension ratio
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
except ImportError:
    torch = None  # type: ignore[assignment]

    class _NnStub:
        Module = object

    nn = _NnStub()  # type: ignore[assignment]
    optim = None  # type: ignore[assignment]


# ─────────────────────────────────────────────────────────────
# 1. Architecture
# ─────────────────────────────────────────────────────────────

class ResBlock(nn.Module):
    """Residual block with LayerNorm and SiLU. Skip connection ensures
    gradient flow even in deeper networks."""
    def __init__(self, dim: int, dropout: float = 0.05):
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(dim),
            nn.Linear(dim, dim * 2),
            nn.SiLU(),
            nn.Dropout(dropout),
            nn.Linear(dim * 2, dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.net(x)


class SurrogateNet(nn.Module):
    """Residual MLP surrogate."""
    def __init__(self, input_dim: int, output_dim: int, hidden_dim: int = 64,
                 num_layers: int = 3, dropout: float = 0.05):
        super().__init__()
        self.proj_in = nn.Sequential(nn.Linear(input_dim, hidden_dim), nn.SiLU())
        self.blocks = nn.ModuleList([ResBlock(hidden_dim, dropout) for _ in range(num_layers)])
        self.head = nn.Sequential(nn.LayerNorm(hidden_dim), nn.Linear(hidden_dim, output_dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.proj_in(x)
        for block in self.blocks:
            h = block(h)
        return self.head(h)


# ─────────────────────────────────────────────────────────────
# 2. Configuration
# ─────────────────────────────────────────────────────────────

@dataclass
class SurrogateConfig:
    # Architecture
    hidden_dim: int = 64
    num_layers: int = 3
    num_ensemble: int = 5
    dropout: float = 0.05

    # Training
    max_epochs: int = 600
    patience: int = 40               # Early stopping patience
    learning_rate: float = 3e-3
    weight_decay: float = 1e-4
    batch_size: int = 32
    grad_clip: float = 1.0           # Gradient clipping norm

    # Regularization
    noise_std: float = 0.01          # Low input noise
    val_fraction: float = 0.15       # Held-out fraction for early stopping

    # Auto-adaptation
    auto_size: bool = True           # Auto-scale hidden_dim and depth


# ─────────────────────────────────────────────────────────────
# 3. The Surrogate System
# ─────────────────────────────────────────────────────────────

class AdaptiveSurrogate:
    """
    Production-grade on-demand neural surrogate with uncertainty.
    
    Usage:
        surrogate = AdaptiveSurrogate()
        surrogate.fit(X_train, Y_train)           # auto-configures and trains
        mean, std = surrogate.predict(X_test)      # predictions with uncertainty
        idx, params = surrogate.suggest_next(pool)  # active learning
    """

    def __init__(self, config: Optional[SurrogateConfig] = None):
        if torch is None:
            raise ImportError("AdaptiveSurrogate requires PyTorch (torch), which is not installed.")
        self.config = config or SurrogateConfig()
        self.models: List[SurrogateNet] = []
        self.input_dim: Optional[int] = None
        self.output_dim: Optional[int] = None

        # Normalization
        self.x_min: Optional[torch.Tensor] = None
        self.x_range: Optional[torch.Tensor] = None
        self.y_mean: Optional[torch.Tensor] = None
        self.y_std: Optional[torch.Tensor] = None

        self.is_fitted = False
        self.fit_info: Dict[str, Any] = {}

    # ── Normalization ──

    def _norm_x(self, x: torch.Tensor) -> torch.Tensor:
        """Min-Max to [-1, 1]."""
        return 2.0 * (x - self.x_min) / (self.x_range + 1e-8) - 1.0

    def _norm_y(self, y: torch.Tensor) -> torch.Tensor:
        return (y - self.y_mean) / (self.y_std + 1e-7)

    def _denorm_y(self, y: torch.Tensor) -> torch.Tensor:
        return y * (self.y_std + 1e-7) + self.y_mean

    # ── Auto-sizing ──

    def _auto_configure(self, n_samples: int, in_dim: int, out_dim: int):
        """Adapt architecture complexity to the data/dimension ratio."""
        cfg = self.config
        if not cfg.auto_size:
            return cfg.hidden_dim, cfg.num_layers

        ratio = n_samples / max(in_dim, 1)

        if ratio < 10:
            hidden = min(32, cfg.hidden_dim)
            layers = 2
        elif ratio < 30:
            hidden = min(64, cfg.hidden_dim)
            layers = 2
        elif ratio < 80:
            hidden = 64
            layers = 3
        else:
            hidden = max(64, cfg.hidden_dim)
            layers = max(3, cfg.num_layers)

        if in_dim > 8:
            hidden = max(hidden, 96)
            layers = max(layers, 3)

        return hidden, layers

    # ── Training ──

    def _train_one(self, model: SurrogateNet, X_tr: torch.Tensor, Y_tr: torch.Tensor,
                   X_va: torch.Tensor, Y_va: torch.Tensor) -> Tuple[int, float]:
        """Train a single ensemble member with early stopping."""
        cfg = self.config
        optimizer = optim.AdamW(model.parameters(), lr=cfg.learning_rate,
                                weight_decay=cfg.weight_decay)
        scheduler = optim.lr_scheduler.CosineAnnealingWarmRestarts(optimizer, T_0=50, T_mult=2)
        criterion = nn.MSELoss()

        best_val = float("inf")
        best_state = None
        wait = 0
        N = len(X_tr)
        bs = min(cfg.batch_size, N)

        model.train()
        for epoch in range(cfg.max_epochs):
            perm = torch.randperm(N)
            epoch_loss = 0.0
            n_batches = 0

            for b in range(0, N, bs):
                idx = perm[b:b + bs]
                xb = X_tr[idx]
                yb = Y_tr[idx]

                # Input noise injection
                if cfg.noise_std > 0:
                    xb = xb + torch.randn_like(xb) * cfg.noise_std

                optimizer.zero_grad()
                loss = criterion(model(xb), yb)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
                optimizer.step()
                epoch_loss += loss.item()
                n_batches += 1

            scheduler.step()

            # Validation
            model.eval()
            with torch.no_grad():
                val_loss = criterion(model(X_va), Y_va).item()
            model.train()

            if val_loss < best_val - 1e-6:
                best_val = val_loss
                best_state = {k: v.clone() for k, v in model.state_dict().items()}
                wait = 0
            else:
                wait += 1
                if wait >= cfg.patience:
                    break

        if best_state is not None:
            model.load_state_dict(best_state)
        return epoch + 1, best_val

    def fit(self, X: Union[np.ndarray, list, torch.Tensor],
            Y: Union[np.ndarray, list, torch.Tensor], verbose: bool = False):
        """Train the ensemble on-demand."""
        if not isinstance(X, torch.Tensor):
            X = torch.tensor(np.array(X, dtype=np.float64), dtype=torch.float32)
        if not isinstance(Y, torch.Tensor):
            Y = torch.tensor(np.array(Y, dtype=np.float64), dtype=torch.float32)
        if X.ndim == 1: X = X.unsqueeze(1)
        if Y.ndim == 1: Y = Y.unsqueeze(1)

        N, in_dim = X.shape
        _, out_dim = Y.shape

        # Normalization stats
        self.x_min = X.min(dim=0, keepdim=True).values
        x_max = X.max(dim=0, keepdim=True).values
        self.x_range = x_max - self.x_min
        self.x_range[self.x_range < 1e-8] = 1.0
        self.y_mean = Y.mean(dim=0, keepdim=True)
        self.y_std = Y.std(dim=0, keepdim=True)
        self.y_std[self.y_std < 1e-5] = 1.0

        X_n = self._norm_x(X)
        Y_n = self._norm_y(Y)

        # Auto-configure architecture
        hidden, layers = self._auto_configure(N, in_dim, out_dim)
        self.input_dim, self.output_dim = in_dim, out_dim
        self.models = [
            SurrogateNet(in_dim, out_dim, hidden, layers, self.config.dropout)
            for _ in range(self.config.num_ensemble)
        ]

        if verbose:
            print(f"  Auto-config: hidden={hidden}, layers={layers}, "
                  f"data_ratio={N/in_dim:.1f} samples/dim")

        # Train ensemble
        total_epochs = 0
        for i, model in enumerate(self.models):
            # Bootstrap (bagging)
            bag = torch.randint(0, N, (N,))
            Xb, Yb = X_n[bag], Y_n[bag]

            # Train/val split
            vs = max(3, int(len(Xb) * self.config.val_fraction))
            p = torch.randperm(len(Xb))
            Xt, Yt = Xb[p[vs:]], Yb[p[vs:]]
            Xv, Yv = Xb[p[:vs]], Yb[p[:vs]]

            ep, vl = self._train_one(model, Xt, Yt, Xv, Yv)
            total_epochs += ep
            if verbose:
                print(f"  [Model {i+1}] epoch={ep}, val_loss={vl:.6f}")

        self.is_fitted = True
        self.fit_info = {"n": N, "in_dim": in_dim, "out_dim": out_dim,
                         "hidden": hidden, "layers": layers,
                         "avg_epochs": total_epochs / self.config.num_ensemble}

    def predict(self, X: Union[np.ndarray, list, torch.Tensor]) -> Tuple[np.ndarray, np.ndarray]:
        """Predict with ensemble uncertainty. Returns (mean, std)."""
        assert self.is_fitted, "Not fitted yet."
        if not isinstance(X, torch.Tensor):
            X = torch.tensor(np.array(X, dtype=np.float64), dtype=torch.float32)
        if X.ndim == 1: X = X.unsqueeze(0)

        X_n = self._norm_x(X)
        preds = []
        for m in self.models:
            m.eval()
            with torch.no_grad():
                preds.append(self._denorm_y(m(X_n)))

        stacked = torch.stack(preds, dim=0)
        return stacked.mean(0).cpu().numpy(), stacked.std(0).cpu().numpy()

    def suggest_next(self, pool: np.ndarray, objective_idx: int = 0,
                     goal: str = "minimize", beta: float = 2.0) -> Tuple[int, np.ndarray]:
        """Bayesian acquisition (UCB/LCB) for active learning."""
        mu, sigma = self.predict(pool)
        m, s = mu[:, objective_idx], sigma[:, objective_idx]
        if goal == "minimize":
            acq = m - beta * s
            idx = int(np.argmin(acq))
        else:
            acq = m + beta * s
            idx = int(np.argmax(acq))
        return idx, pool[idx]


__all__ = ["AdaptiveSurrogate", "SurrogateConfig", "ResBlock", "SurrogateNet"]
