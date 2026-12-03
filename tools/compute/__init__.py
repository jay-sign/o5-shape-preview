"""BYOC Cloud Compute package for o5 Shape.

Provides AppData compute configuration storage, unified remote job dispatch
(Remote Worker HTTP/Tunnel and Kaggle Headless Batch), and safe zip transport.
"""
from __future__ import annotations

from .config import (
    ACCELERATORS,
    POLICIES,
    clear_provider,
    config_path,
    encode_pairing_string,
    is_configured,
    load_config,
    make_backend,
    masked_config,
    parse_pairing_string,
    save_config,
    test_connection,
)
from .gate import decide_compute, get_effective_policy, run_cloud_job

__all__ = [
    "ACCELERATORS",
    "POLICIES",
    "clear_provider",
    "config_path",
    "decide_compute",
    "encode_pairing_string",
    "get_effective_policy",
    "is_configured",
    "load_config",
    "make_backend",
    "masked_config",
    "parse_pairing_string",
    "run_cloud_job",
    "save_config",
    "test_connection",
]
