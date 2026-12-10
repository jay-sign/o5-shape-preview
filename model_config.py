"""The one place default model, client provider, reasoning effort, and fallback policy resolve.

Precedence: explicit runtime arg > env vars (O5_MODEL / O5_CLIENT_TYPE / ...) > saved AppData
``ai_config.json`` > built-in defaults (ANTIGRAVITY / gemini-4-hydrogen-medium).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

DEFAULT_MODEL = os.environ.get("O5_MODEL", "").strip() or "gemini-4-hydrogen-medium"
DEFAULT_CLIENT_TYPE = os.environ.get("O5_CLIENT_TYPE", "").strip().upper() or "ANTIGRAVITY"

GEMINI_WEB_MODELS = frozenset({
    "auto", "default",
    "hydrogen", "4-hydrogen", "fast", "everyday",
    "neon", "4-neon", "pro", "thinking", "reasoning", "deep",
    "carbon", "4-carbon", "ultra", "code", "complex", "max",
    "3.5-flash-lite", "flash-lite", "lite", "flash",
})


def client_type_for_model(model: str | None = None, default_client_type: str | None = None) -> str:
    """Resolve the matching client provider for an explicit model override."""
    fallback = (default_client_type or DEFAULT_CLIENT_TYPE).strip().upper() or "ANTIGRAVITY"
    raw = str(model).strip().lower() if model else ""
    if not raw:
        return fallback
    if raw in GEMINI_WEB_MODELS:
        return "GEMINI-WEB"
    if raw.startswith(("gpt-", "codex-", "o1-", "o3-", "o4-")):
        return "CODEX"
    if raw.startswith("gemini-"):
        return "ANTIGRAVITY"
    return fallback


def _fallback_default_dict() -> dict[str, Any]:
    return {
        "client_type": DEFAULT_CLIENT_TYPE,
        "model": DEFAULT_MODEL,
        "codex_reasoning_effort": "medium",
        "primary_account": "",
        "fallback_to_web": True,
    }


def get_default_ai_settings(base_dir: str | Path | None = None) -> dict[str, Any]:
    """Load persisted AI settings layered underneath explicit environment overrides."""
    try:
        from ai.config_store import load_ai_config, normalize_provider

        cfg = load_ai_config(base_dir=base_dir)
    except Exception:
        return _fallback_default_dict()

    client_type = str(cfg.get("client_type") or DEFAULT_CLIENT_TYPE).strip().upper() or "ANTIGRAVITY"
    model = str(cfg.get("model") or DEFAULT_MODEL).strip() or "gemini-4-hydrogen-medium"
    codex_sec = cfg.get("codex") if isinstance(cfg.get("codex"), dict) else {}
    codex_effort = str(codex_sec.get("reasoning_effort") or "medium").strip().lower() or "medium"
    fallback_to_web = bool(cfg.get("fallback_to_web", True))

    sec_map = {"ANTIGRAVITY": "antigravity", "CODEX": "codex", "GEMINI-WEB": "gemini_web"}
    active_sec = cfg.get(sec_map.get(client_type, "antigravity")) or {}
    primary_account = str(active_sec.get("primary_account") or "").strip() if isinstance(active_sec, dict) else ""

    env_ct = os.environ.get("O5_CLIENT_TYPE", "").strip().upper()
    env_model = os.environ.get("O5_MODEL", "").strip()
    env_fb = os.environ.get("O5_GEMINI_WEB_FALLBACK", "").strip().lower()
    env_primary = os.environ.get("O5_SHAPE_PRIMARY_ACCOUNT", "").strip()

    if env_ct:
        client_type = normalize_provider(env_ct)
    if env_model:
        model = env_model
        if not env_ct:
            client_type = client_type_for_model(model, client_type)
    if env_fb:
        fallback_to_web = env_fb not in ("0", "false", "no", "off")
    if env_primary:
        primary_account = env_primary

    return {
        "client_type": client_type,
        "model": model,
        "codex_reasoning_effort": codex_effort,
        "primary_account": primary_account,
        "fallback_to_web": fallback_to_web,
        "config": cfg,
    }


def resolve_runtime_ai_choice(
    model_override: str | None = None,
    client_type_override: str | None = None,
    base_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Resolve effective ``client_type``, ``model``, effort, account, and fallback policy."""
    defaults = get_default_ai_settings(base_dir=base_dir)
    cfg = defaults.get("config") or {}
    sec_map = {"ANTIGRAVITY": "antigravity", "CODEX": "codex", "GEMINI-WEB": "gemini_web"}

    req_model = str(model_override or "").strip()
    req_ct = str(client_type_override or "").strip().upper()
    if req_ct in ("GEMINIWEB", "GEMINI"):
        req_ct = "GEMINI-WEB"

    if req_ct and req_ct in sec_map:
        client_type = req_ct
    elif req_model:
        client_type = client_type_for_model(req_model, defaults["client_type"])
    else:
        client_type = defaults["client_type"]

    sec_cfg = cfg.get(sec_map.get(client_type, "antigravity")) if isinstance(cfg, dict) else {}
    sec_cfg = sec_cfg if isinstance(sec_cfg, dict) else {}
    provider_defaults = {
        "ANTIGRAVITY": DEFAULT_MODEL,
        "CODEX": "gpt-6.2-sol",
        "GEMINI-WEB": "auto",
    }

    if req_model:
        model = req_model
    elif req_ct:
        model = str(sec_cfg.get("model") or "").strip() or provider_defaults.get(client_type, DEFAULT_MODEL)
    elif client_type == defaults["client_type"]:
        model = defaults["model"]
    else:
        model = str(sec_cfg.get("model") or "").strip() or provider_defaults.get(client_type, DEFAULT_MODEL)

    primary_account = (
        os.environ.get("O5_SHAPE_PRIMARY_ACCOUNT", "").strip()
        or str(sec_cfg.get("primary_account") or "").strip()
    )
    codex_cfg = cfg.get("codex") if isinstance(cfg, dict) and isinstance(cfg.get("codex"), dict) else {}
    codex_effort = str(codex_cfg.get("reasoning_effort") or defaults["codex_reasoning_effort"]).strip().lower() or "medium"

    return {
        "client_type": client_type,
        "model": model,
        "codex_reasoning_effort": codex_effort,
        "primary_account": primary_account or None,
        "fallback_to_web": bool(defaults["fallback_to_web"]),
    }
