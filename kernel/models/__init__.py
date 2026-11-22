"""
Kernel Surrogate & Neural Machine Learning Models.
==================================================

Production-grade surrogate models:
  - AdaptiveSurrogate: Residual MLP deep ensemble with active learning and uncertainty.
  - KumoTabular: NVIDIA foundation model wrapper with 999 output quantiles.
"""

from .surrogate import AdaptiveSurrogate, SurrogateConfig
from .kumo_tabular import KumoTabular, KumoPrediction, AVAILABLE as KUMO_AVAILABLE

__all__ = [
    "AdaptiveSurrogate",
    "SurrogateConfig",
    "KumoTabular",
    "KumoPrediction",
    "KUMO_AVAILABLE",
]
