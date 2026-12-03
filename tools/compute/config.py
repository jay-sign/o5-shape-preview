"""Persistent AppData compute configuration and pairing utilities.

Credentials live exclusively inside Electron's ``userData`` / ``default_app_data_dir``
(``compute_config.json``), never inside user project directories or git.
"""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path
import threading
from typing import Any
from urllib.parse import urlparse

from atomic_io import write_text_atomic

POLICIES = ("device", "ask", "cloud")
PROVIDERS = ("none", "remote", "kaggle")
ACCELERATORS = ("NvidiaTeslaT4", "NvidiaTeslaP100")

_LOCK = threading.RLock()

_DEFAULT_CONFIG: dict[str, Any] = {
    "policy": "device",
    "active_provider": "none",
    "remote": {
        "url": "",
        "token": "",
        "label": "",
        "capabilities": {},
    },
    "kaggle": {
        "username": "",
        "key": "",
        "accelerator": "NvidiaTeslaT4",
        "user_info": {},
    },
}


def config_path(base_dir: str | Path | None = None) -> Path:
    """Resolve ``compute_config.json`` inside AppData (userData)."""
    if base_dir is not None:
        root = Path(base_dir).expanduser().resolve()
    else:
        from project import default_app_data_dir
        root = default_app_data_dir()
    return root / "compute_config.json"


def _normalize_url(url: str) -> str:
    clean = str(url or "").strip().rstrip("/")
    if not clean:
        return ""
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Server URL must start with http:// or https://")
    return clean


def parse_pairing_string(raw: str) -> tuple[str, str, str]:
    """Parse an ``o5w://<b64>`` pairing string or a direct server URL.

    Returns ``(url, token, label)``.
    """
    text = str(raw or "").strip()
    if not text:
        raise ValueError("Enter a pairing code or server URL.")
    if text.lower().startswith("o5w://"):
        payload_b64 = text[6:].strip()
        pad = "=" * ((4 - len(payload_b64) % 4) % 4)
        try:
            decoded = base64.urlsafe_b64decode(payload_b64 + pad).decode("utf-8")
            data = json.loads(decoded)
        except Exception as exc:
            raise ValueError("Invalid pairing code format.") from exc
        if not isinstance(data, dict) or not data.get("url"):
            raise ValueError("Pairing code is missing the server URL.")
        return (
            _normalize_url(str(data["url"])),
            str(data.get("token") or "").strip(),
            str(data.get("label") or "").strip(),
        )
    return _normalize_url(text), "", ""


def encode_pairing_string(url: str, token: str, label: str = "") -> str:
    """Encode worker connection details as a single pasteable ``o5w://`` code."""
    payload = {"url": _normalize_url(url), "token": str(token or "")}
    if label:
        payload["label"] = label
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"o5w://{b64}"


def _merge_defaults(raw: dict[str, Any] | None) -> dict[str, Any]:
    cfg = copy.deepcopy(_DEFAULT_CONFIG)
    if not isinstance(raw, dict):
        return cfg
    if raw.get("policy") in POLICIES:
        cfg["policy"] = raw["policy"]
    if raw.get("active_provider") in PROVIDERS:
        cfg["active_provider"] = raw["active_provider"]
    rem = raw.get("remote")
    if isinstance(rem, dict):
        for k in ("url", "token", "label"):
            if isinstance(rem.get(k), str):
                cfg["remote"][k] = rem[k].strip()
        if isinstance(rem.get("capabilities"), dict):
            cfg["remote"]["capabilities"] = dict(rem["capabilities"])
    kag = raw.get("kaggle")
    if isinstance(kag, dict):
        for k in ("username", "key", "accelerator"):
            if isinstance(kag.get(k), str) and kag[k].strip():
                cfg["kaggle"][k] = kag[k].strip()
        if cfg["kaggle"]["accelerator"] not in ACCELERATORS:
            cfg["kaggle"]["accelerator"] = ACCELERATORS[0]
        if isinstance(kag.get("user_info"), dict):
            cfg["kaggle"]["user_info"] = dict(kag["user_info"])
    return cfg


def is_configured(cfg: dict[str, Any]) -> bool:
    """True only when the active provider has complete credentials."""
    prov = cfg.get("active_provider")
    if prov == "remote":
        rem = cfg.get("remote") or {}
        return bool(str(rem.get("url") or "").strip())
    if prov == "kaggle":
        kag = cfg.get("kaggle") or {}
        return bool(str(kag.get("username") or "").strip() and str(kag.get("key") or "").strip())
    return False


def _enforce_policy(cfg: dict[str, Any]) -> dict[str, Any]:
    if not is_configured(cfg):
        cfg["active_provider"] = "none"
        cfg["policy"] = "device"
    elif cfg.get("policy") not in POLICIES:
        cfg["policy"] = "device"
    return cfg


def load_config(base_dir: str | Path | None = None) -> dict[str, Any]:
    path = config_path(base_dir)
    with _LOCK:
        if not path.is_file():
            return _enforce_policy(_merge_defaults(None))
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            raw = None
        return _enforce_policy(_merge_defaults(raw))


def save_config(updates: dict[str, Any], base_dir: str | Path | None = None) -> dict[str, Any]:
    path = config_path(base_dir)
    with _LOCK:
        cur = load_config(base_dir)
        if updates.get("policy") in POLICIES:
            cur["policy"] = updates["policy"]
        if updates.get("active_provider") in PROVIDERS:
            cur["active_provider"] = updates["active_provider"]

        rem_up = updates.get("remote")
        if isinstance(rem_up, dict):
            if "pairing" in rem_up and str(rem_up["pairing"] or "").strip():
                url, tok, lbl = parse_pairing_string(str(rem_up["pairing"]))
                cur["remote"]["url"] = url
                if tok:
                    cur["remote"]["token"] = tok
                if lbl:
                    cur["remote"]["label"] = lbl
            if "url" in rem_up:
                u = str(rem_up["url"] or "").strip()
                cur["remote"]["url"] = _normalize_url(u) if u else ""
            if "token" in rem_up and rem_up["token"] is not None:
                tok_val = str(rem_up["token"]).strip()
                # Preserve existing secret when UI sends sentinel or blank on edit unless explicitly cleared
                if tok_val:
                    cur["remote"]["token"] = tok_val
            if "label" in rem_up and isinstance(rem_up["label"], str):
                cur["remote"]["label"] = rem_up["label"].strip()
            if isinstance(rem_up.get("capabilities"), dict):
                cur["remote"]["capabilities"] = dict(rem_up["capabilities"])

        kag_up = updates.get("kaggle")
        if isinstance(kag_up, dict):
            if "username" in kag_up and isinstance(kag_up["username"], str):
                cur["kaggle"]["username"] = kag_up["username"].strip()
            if "key" in kag_up and kag_up["key"] is not None:
                k_val = str(kag_up["key"]).strip()
                if k_val:
                    cur["kaggle"]["key"] = k_val
            if kag_up.get("accelerator") in ACCELERATORS:
                cur["kaggle"]["accelerator"] = kag_up["accelerator"]
            if isinstance(kag_up.get("user_info"), dict):
                cur["kaggle"]["user_info"] = dict(kag_up["user_info"])

        _enforce_policy(cur)
        write_text_atomic(path, json.dumps(cur, indent=2) + "\n", encoding="utf-8")
        return cur


def clear_provider(provider: str | None = None, base_dir: str | Path | None = None) -> dict[str, Any]:
    """Remove stored credentials for a provider (or all) and fall back cleanly."""
    with _LOCK:
        cur = load_config(base_dir)
        target = provider or cur.get("active_provider") or "all"
        if target in ("remote", "all"):
            cur["remote"] = copy.deepcopy(_DEFAULT_CONFIG["remote"])
        if target in ("kaggle", "all"):
            cur["kaggle"] = copy.deepcopy(_DEFAULT_CONFIG["kaggle"])
        if cur.get("active_provider") == target or target == "all":
            if target != "all" and cur["remote"].get("url"):
                cur["active_provider"] = "remote"
            elif target != "all" and cur["kaggle"].get("username") and cur["kaggle"].get("key"):
                cur["active_provider"] = "kaggle"
            else:
                cur["active_provider"] = "none"
        _enforce_policy(cur)
        write_text_atomic(config_path(base_dir), json.dumps(cur, indent=2) + "\n", encoding="utf-8")
        return cur


def _mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 6:
        return "••••"
    return f"{secret[:2]}••••{secret[-4:]}"


def provider_summary(cfg: dict[str, Any]) -> str:
    prov = cfg.get("active_provider")
    if prov == "remote":
        rem = cfg.get("remote") or {}
        caps = rem.get("capabilities") or {}
        gpu = caps.get("gpu") or rem.get("label")
        if gpu:
            return f"Server · {gpu}"
        parsed = urlparse(rem.get("url") or "")
        return f"Server · {parsed.netloc or 'Connected'}"
    if prov == "kaggle":
        kag = cfg.get("kaggle") or {}
        acc = "P100 GPU" if kag.get("accelerator") == "NvidiaTeslaP100" else "T4 x2 GPU"
        uname = kag.get("username") or "Kaggle"
        return f"Kaggle (@{uname}) · {acc}"
    return "Not configured"


def masked_config(cfg: dict[str, Any]) -> dict[str, Any]:
    cfg = _enforce_policy(copy.deepcopy(cfg))
    rem = cfg["remote"]
    kag = cfg["kaggle"]
    return {
        "policy": cfg["policy"],
        "configured": is_configured(cfg),
        "active_provider": cfg["active_provider"],
        "summary": provider_summary(cfg),
        "remote": {
            "url": rem.get("url", ""),
            "has_token": bool(rem.get("token")),
            "token_hint": _mask_secret(rem.get("token", "")),
            "label": rem.get("label", ""),
            "capabilities": rem.get("capabilities") or {},
        },
        "kaggle": {
            "username": kag.get("username", ""),
            "has_key": bool(kag.get("key")),
            "key_hint": _mask_secret(kag.get("key", "")),
            "accelerator": kag.get("accelerator", ACCELERATORS[0]),
            "user_info": kag.get("user_info") or {},
        },
    }


def make_backend(cfg: dict[str, Any]):
    prov = cfg.get("active_provider")
    if prov == "remote":
        from .remote_backend import RemoteWorkerBackend
        rem = cfg.get("remote") or {}
        url = str(rem.get("url") or "").strip()
        if not url:
            return None
        return RemoteWorkerBackend(url=url, token=str(rem.get("token") or ""), label=str(rem.get("label") or ""))
    if prov == "kaggle":
        from .kaggle_backend import KaggleBackend
        kag = cfg.get("kaggle") or {}
        user = str(kag.get("username") or "").strip()
        key = str(kag.get("key") or "").strip()
        if not (user and key):
            return None
        return KaggleBackend(username=user, key=key, accelerator=str(kag.get("accelerator") or ACCELERATORS[0]))
    return None


def test_connection(candidate: dict[str, Any] | None = None, base_dir: str | Path | None = None) -> dict[str, Any]:
    """Validate candidate or saved compute config without mutating invalid settings."""
    try:
        cur = load_config(base_dir)
        if candidate:
            probe_cfg = _merge_defaults(cur)
            if candidate.get("active_provider") in PROVIDERS:
                probe_cfg["active_provider"] = candidate["active_provider"]
            rem = candidate.get("remote")
            if isinstance(rem, dict):
                if str(rem.get("pairing") or "").strip():
                    url, tok, lbl = parse_pairing_string(str(rem["pairing"]))
                    probe_cfg["remote"]["url"] = url
                    if tok:
                        probe_cfg["remote"]["token"] = tok
                    if lbl:
                        probe_cfg["remote"]["label"] = lbl
                if str(rem.get("url") or "").strip():
                    probe_cfg["remote"]["url"] = _normalize_url(str(rem["url"]))
                if str(rem.get("token") or "").strip():
                    probe_cfg["remote"]["token"] = str(rem["token"]).strip()
            kag = candidate.get("kaggle")
            if isinstance(kag, dict):
                if str(kag.get("username") or "").strip():
                    probe_cfg["kaggle"]["username"] = str(kag["username"]).strip()
                if str(kag.get("key") or "").strip():
                    probe_cfg["kaggle"]["key"] = str(kag["key"]).strip()
                if kag.get("accelerator") in ACCELERATORS:
                    probe_cfg["kaggle"]["accelerator"] = kag["accelerator"]
        else:
            probe_cfg = cur

        backend = make_backend(probe_cfg)
        if backend is None:
            return {"ok": False, "error": "No compute server or Kaggle credentials provided."}
        return backend.health()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


__all__ = [
    "ACCELERATORS",
    "POLICIES",
    "PROVIDERS",
    "clear_provider",
    "config_path",
    "encode_pairing_string",
    "is_configured",
    "load_config",
    "make_backend",
    "masked_config",
    "parse_pairing_string",
    "provider_summary",
    "save_config",
    "test_connection",
]
