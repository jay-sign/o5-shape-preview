"""
Surrogate Intelligence Tools and In-Memory Registry.
====================================================

12 production-grade surrogate modeling, candidate screening, active learning,
sensitivity analysis, and multi-objective optimization tools.
"""

from .tools import surrogate_tools
from .store import (
    AdaptiveSurrogate,
    KumoTabular,
    ManagedSurrogate,
    SurrogateStore,
    default_store,
    load_dataset,
)

__all__ = [
    "surrogate_tools",
    "AdaptiveSurrogate",
    "KumoTabular",
    "ManagedSurrogate",
    "SurrogateStore",
    "default_store",
    "load_dataset",
]
