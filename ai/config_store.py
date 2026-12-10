"""Persistent AppData AI provider/model configuration and account discovery.

Settings live exclusively inside Electron's ``userData`` / ``default_app_data_dir``
(``ai_config.json``), while provider credentials stay isolated inside
``<creds_dir>/<provider>/<email>.json``. Never place secrets inside user project
directories or return tokens/cookies to the renderer.
"""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path
import threading
from typing import Any

from atomic_io import write_text_atomic

AI_PROVIDERS = ("ANTIGRAVITY", "CODEX", "GEMINI-WEB")
CODEX_REASONING_EFFORTS = ("low", "medium", "high", "xhigh")

ANTIGRAVITY_MODELS = (
    "gemini-4-hydrogen-low",
    "gemini-4-hydrogen-medium",
    "gemini-4-hydrogen-high",
    "gemini-4-hydrogen-xhigh",
    "gemini-3.8-flash-tiered",
    "gemini-3-flash",
    "gemini-3.1-pro-high",
)
CODEX_MODELS = ("gpt-6.2-sol",)
GEMINI_WEB_MODELS = ("auto", "4-hydrogen", "4-neon", "4-carbon")
GEMINI_WEB_AUTH_MODELS = frozenset({"4-neon", "neon", "4-carbon", "carbon"})

_PROVIDER_FOLDERS = {
    "ANTIGRAVITY": "antigravity",
    "CODEX": "codex",
    "GEMINI-WEB": "gemini_web",
}

_PROVIDER_LABELS = {
    "ANTIGRAVITY": "Antigravity",
    "CODEX": "Codex",
    "GEMINI-WEB": "Gemini Web",
}

_LOCK = threading.RLock()

_DEFAULT_CONFIG: dict[str, Any] = {
    "client_type": "ANTIGRAVITY",
    "model": "gemini-4-hydrogen-medium",
    "fallback_to_web": True,
    "antigravity": {
        "model": "gemini-4-hydrogen-medium",
        "primary_account": "",
    },
    "codex": {
        "model": "gpt-6.2-sol",
        "reasoning_effort": "medium",
        "primary_account": "",
    },
    "gemini_web": {
        "model": "auto",
        "primary_account": "",
    },
}

_EMAIL_SANITIZE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def normalize_provider(provider: str | None) -> str:
    raw = str(provider or "").strip().upper().replace("_", "-")
    if raw in ("GEMINIWEB", "GEMINI"):
        raw = "GEMINI-WEB"
    return raw if raw in AI_PROVIDERS else "ANTIGRAVITY"


def sanitize_account_stem(name: str | None) -> str:
    clean = _EMAIL_SANITIZE_RE.sub("_", str(name or "").strip()).strip(". ")
    return clean or "account"


def _app_data_root(base_dir: str | Path | None = None) -> Path:
    if base_dir is not None:
        return Path(base_dir).expanduser().resolve()
    env_dir = os.environ.get("O5_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    try:
        from project import default_app_data_dir
        return default_app_data_dir()
    except Exception:
        return Path(__file__).resolve().parent.parent


def config_path(base_dir: str | Path | None = None) -> Path:
    """Resolve ``ai_config.json`` inside AppData (userData)."""
    return _app_data_root(base_dir) / "ai_config.json"


def writable_provider_creds_dir(provider: str, base_dir: str | Path | None = None) -> Path:
    """Return the writable credential directory for ``provider``."""
    norm = normalize_provider(provider)
    folder = _PROVIDER_FOLDERS[norm]
    if base_dir is not None:
        return Path(base_dir).expanduser().resolve() / ".credentials" / folder
    override = os.environ.get("O5_CREDS_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve() / folder
    return Path(__file__).resolve().parent / ".credentials" / folder


def resolve_provider_creds_dirs(provider: str, base_dir: str | Path | None = None) -> list[Path]:
    """Return deduplicated ordered search directories for ``provider`` credentials."""
    norm = normalize_provider(provider)
    folder = _PROVIDER_FOLDERS[norm]
    candidates: list[Path] = []
    if base_dir is not None:
        candidates.append(Path(base_dir).expanduser().resolve() / ".credentials" / folder)
    override = os.environ.get("O5_CREDS_DIR", "").strip()
    if override:
        candidates.append(Path(override).expanduser().resolve() / folder)
    if os.environ.get("O5_ISOLATE_CREDS", "").strip().lower() not in ("1", "true", "yes"):
        candidates.append(Path(__file__).resolve().parent / ".credentials" / folder)

    seen: set[Path] = set()
    ordered: list[Path] = []
    for c in candidates:
        try:
            key = c.resolve()
        except OSError:
            key = c
        if key not in seen:
            seen.add(key)
            ordered.append(c)
    return ordered


def _provider_section_key(provider: str) -> str:
    return {
        "ANTIGRAVITY": "antigravity",
        "CODEX": "codex",
        "GEMINI-WEB": "gemini_web",
    }[normalize_provider(provider)]


def _normalize_model_for_provider(provider: str, model: Any) -> str:
    norm = normalize_provider(provider)
    val = str(model or "").strip()
    if norm == "ANTIGRAVITY":
        return val if val in ANTIGRAVITY_MODELS else _DEFAULT_CONFIG["antigravity"]["model"]
    if norm == "CODEX":
        if val and (val in CODEX_MODELS or val.lower().startswith(("gpt-", "codex-", "o1-", "o3-", "o4-"))):
            return val
        return _DEFAULT_CONFIG["codex"]["model"]
    low = val.lower()
    if low in GEMINI_WEB_MODELS:
        return low
    alias_map = {
        "default": "auto",
        "hydrogen": "4-hydrogen",
        "fast": "4-hydrogen",
        "everyday": "4-hydrogen",
        "neon": "4-neon",
        "pro": "4-neon",
        "thinking": "4-neon",
        "reasoning": "4-neon",
        "deep": "4-neon",
        "carbon": "4-carbon",
        "ultra": "4-carbon",
        "code": "4-carbon",
        "complex": "4-carbon",
        "max": "4-carbon",
    }
    return alias_map.get(low, _DEFAULT_CONFIG["gemini_web"]["model"])


def _merge_defaults(raw: dict[str, Any] | None) -> dict[str, Any]:
    cfg = copy.deepcopy(_DEFAULT_CONFIG)
    if not isinstance(raw, dict):
        return cfg

    if raw.get("client_type"):
        cfg["client_type"] = normalize_provider(str(raw["client_type"]))
    if isinstance(raw.get("fallback_to_web"), bool):
        cfg["fallback_to_web"] = raw["fallback_to_web"]

    for sec_key, prov in (("antigravity", "ANTIGRAVITY"), ("codex", "CODEX"), ("gemini_web", "GEMINI-WEB")):
        sec = raw.get(sec_key)
        if not isinstance(sec, dict):
            continue
        if sec.get("model"):
            cfg[sec_key]["model"] = _normalize_model_for_provider(prov, sec.get("model"))
        if isinstance(sec.get("primary_account"), str):
            cfg[sec_key]["primary_account"] = sec["primary_account"].strip()
        if sec_key == "codex":
            eff = str(sec.get("reasoning_effort") or "").strip().lower()
            if eff in CODEX_REASONING_EFFORTS:
                cfg["codex"]["reasoning_effort"] = eff

    active_sec = _provider_section_key(cfg["client_type"])
    if raw.get("model"):
        normalized = _normalize_model_for_provider(cfg["client_type"], raw.get("model"))
        cfg[active_sec]["model"] = normalized
    cfg["model"] = cfg[active_sec]["model"]
    return cfg


def load_ai_config(base_dir: str | Path | None = None) -> dict[str, Any]:
    """Load persisted ``ai_config.json`` or return safe defaults."""
    path = config_path(base_dir)
    with _LOCK:
        if not path.is_file():
            return _merge_defaults(None)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            raw = None
        return _merge_defaults(raw)


def _atomic_save_dict(cfg: dict[str, Any], base_dir: str | Path | None = None) -> dict[str, Any]:
    path = config_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(cfg, indent=2) + "\n")
    return copy.deepcopy(cfg)


def save_ai_config(updates: dict[str, Any] | None, base_dir: str | Path | None = None) -> dict[str, Any]:
    """Merge partial updates into ``ai_config.json`` atomically under ``_LOCK``."""
    upd = updates if isinstance(updates, dict) else {}
    with _LOCK:
        cur = load_ai_config(base_dir)

        if "fallback_to_web" in upd and isinstance(upd["fallback_to_web"], bool):
            cur["fallback_to_web"] = upd["fallback_to_web"]

        for sec_key, prov in (("antigravity", "ANTIGRAVITY"), ("codex", "CODEX"), ("gemini_web", "GEMINI-WEB")):
            sec_up = upd.get(sec_key)
            if not isinstance(sec_up, dict):
                continue
            if "model" in sec_up and sec_up.get("model"):
                cur[sec_key]["model"] = _normalize_model_for_provider(prov, sec_up["model"])
            if "primary_account" in sec_up and isinstance(sec_up["primary_account"], str):
                cur[sec_key]["primary_account"] = sec_up["primary_account"].strip()
            if sec_key == "codex" and "reasoning_effort" in sec_up:
                eff = str(sec_up.get("reasoning_effort") or "").strip().lower()
                if eff in CODEX_REASONING_EFFORTS:
                    cur["codex"]["reasoning_effort"] = eff

        if "client_type" in upd and upd.get("client_type"):
            cur["client_type"] = normalize_provider(str(upd["client_type"]))

        active_sec = _provider_section_key(cur["client_type"])
        if "model" in upd and upd.get("model"):
            cur[active_sec]["model"] = _normalize_model_for_provider(cur["client_type"], upd["model"])

        if "reasoning_effort" in upd and cur["client_type"] == "CODEX":
            eff = str(upd.get("reasoning_effort") or "").strip().lower()
            if eff in CODEX_REASONING_EFFORTS:
                cur["codex"]["reasoning_effort"] = eff

        if "primary_account" in upd and isinstance(upd["primary_account"], str):
            cur[active_sec]["primary_account"] = upd["primary_account"].strip()

        cur["model"] = cur[active_sec]["model"]
        return _atomic_save_dict(cur, base_dir=base_dir)


def _read_account_metadata(provider: str, filepath: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(filepath.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None

    email = str(raw.get("email") or filepath.stem).strip() or filepath.stem
    name = str(raw.get("name") or "").strip()
    raw_avatar = str(raw.get("avatar_url") or "").strip()
    avatar_url = raw_avatar if raw_avatar.startswith("data:image/") else ""
    norm = normalize_provider(provider)
    if norm == "ANTIGRAVITY":
        valid = bool(str(raw.get("refresh_token") or "").strip())
        return {
            "email": email,
            "name": name,
            "avatar_url": avatar_url,
            "filename": filepath.name,
            "valid": valid,
            "plan_type": "",
        }
    if norm == "CODEX":
        valid = bool(str(raw.get("refresh_token") or "").strip())
        return {
            "email": email,
            "name": name,
            "avatar_url": avatar_url,
            "filename": filepath.name,
            "valid": valid,
            "plan_type": str(raw.get("plan_type") or "").strip(),
            "account_id": str(raw.get("account_id") or "").strip(),
        }

    # GEMINI-WEB cookie credential
    cookies = raw.get("cookies") if isinstance(raw.get("cookies"), dict) else {}
    auth_keys = ("__Secure-1PSID", "__Secure-3PSID", "SID", "SAPISID")
    valid = any(bool(cookies.get(k)) for k in auth_keys)
    return {
        "email": email,
        "name": name,
        "avatar_url": avatar_url,
        "filename": filepath.name,
        "valid": valid,
        "plan_type": "",
    }


def list_provider_accounts(
    provider: str,
    *,
    primary_account: str = "",
    base_dir: str | Path | None = None,
) -> list[dict[str, Any]]:
    """List saved accounts for ``provider`` without ever returning secret tokens."""
    norm = normalize_provider(provider)
    primary_low = str(primary_account or "").strip().lower()
    seen_names: set[str] = set()
    accounts: list[dict[str, Any]] = []

    for cdir in resolve_provider_creds_dirs(norm, base_dir=base_dir):
        if not cdir.is_dir():
            continue
        for fp in sorted(cdir.glob("*.json")):
            if fp.name.lower() in seen_names:
                continue
            meta = _read_account_metadata(norm, fp)
            if not meta:
                continue
            seen_names.add(fp.name.lower())
            is_prim = False
            if primary_low:
                is_prim = primary_low in (
                    meta["email"].lower(),
                    fp.stem.lower(),
                    fp.name.lower(),
                )
            meta["primary"] = is_prim
            accounts.append(meta)

    if accounts and not any(a["primary"] for a in accounts):
        accounts[0]["primary"] = True
    return accounts


def set_active_provider_account(
    provider: str,
    email_or_filename: str,
    *,
    base_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Set primary account for ``provider`` and persist atomically."""
    norm = normalize_provider(provider)
    sec_key = _provider_section_key(norm)
    target = str(email_or_filename or "").strip()
    with _LOCK:
        cur = save_ai_config({sec_key: {"primary_account": target}}, base_dir=base_dir)
    return masked_ai_config(cur, base_dir=base_dir)


def remove_provider_account(
    provider: str,
    email_or_filename: str,
    *,
    base_dir: str | Path | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Delete matching credential file(s) for ``email_or_filename`` inside provider creds dirs."""
    norm = normalize_provider(provider)
    raw_target = str(email_or_filename or "").strip()
    if not raw_target:
        return False, masked_ai_config(base_dir=base_dir)

    target_stem = raw_target[:-5] if raw_target.lower().endswith(".json") else raw_target
    target_san = sanitize_account_stem(target_stem).lower()
    removed = False

    with _LOCK:
        for cdir in resolve_provider_creds_dirs(norm, base_dir=base_dir):
            if not cdir.is_dir():
                continue
            for fp in list(cdir.glob("*.json")):
                stem_low = fp.stem.lower()
                email_match = False
                meta = _read_account_metadata(norm, fp)
                if meta and meta.get("email", "").lower() == target_stem.lower():
                    email_match = True
                if stem_low in (target_stem.lower(), target_san) or email_match:
                    try:
                        fp.unlink()
                        removed = True
                    except OSError:
                        pass

        cur = load_ai_config(base_dir=base_dir)
        sec_key = _provider_section_key(norm)
        remaining = list_provider_accounts(norm, base_dir=base_dir)
        cur_primary = cur.get(sec_key, {}).get("primary_account", "")
        if cur_primary:
            still_present = any(
                cur_primary.lower() in (a["email"].lower(), a["filename"].lower(), Path(a["filename"]).stem.lower())
                for a in remaining
            )
            if not still_present:
                next_primary = remaining[0]["email"] if remaining else ""
                cur = save_ai_config({sec_key: {"primary_account": next_primary}}, base_dir=base_dir)

        if norm == "GEMINI-WEB" and not remaining:
            web_model = cur.get("gemini_web", {}).get("model", "auto")
            if web_model in GEMINI_WEB_AUTH_MODELS:
                updates: dict[str, Any] = {"gemini_web": {"model": "auto"}}
                if cur.get("client_type") == "GEMINI-WEB":
                    updates["model"] = "auto"
                cur = save_ai_config(updates, base_dir=base_dir)

    return removed, masked_ai_config(cur, base_dir=base_dir)


def format_ai_summary(cfg: dict[str, Any], accounts: dict[str, list[dict[str, Any]]] | None = None) -> tuple[str, str]:
    """Return ``(title_summary, account_subtitle)`` for UI triggers and popovers."""
    ct = normalize_provider(cfg.get("client_type"))
    model = str(cfg.get("model") or "")
    label = _PROVIDER_LABELS.get(ct, ct)

    if ct == "ANTIGRAVITY":
        tier_short = {
            "gemini-4-hydrogen-low": "4 Hydrogen · Low",
            "gemini-4-hydrogen-medium": "4 Hydrogen · Med",
            "gemini-4-hydrogen-high": "4 Hydrogen · High",
            "gemini-4-hydrogen-xhigh": "4 Hydrogen · XHigh",
            "gemini-3.8-flash-tiered": "3.8 Flash",
            "gemini-3-flash": "3 Flash",
            "gemini-3.1-pro-high": "3.1 Pro",
        }.get(model, model or "4 Hydrogen · Med")
        title = f"{label} · {tier_short}"
    elif ct == "CODEX":
        effort = str((cfg.get("codex") or {}).get("reasoning_effort") or "medium").capitalize()
        title = f"{label} · {effort}"
    else:
        web_short = {
            "auto": "Auto",
            "4-hydrogen": "4 Hydrogen",
            "4-neon": "4 Neon",
            "4-carbon": "4 Carbon",
        }.get(model.lower(), model or "Auto")
        title = f"{label} · {web_short}"

    acct_list = (accounts or {}).get(ct) or []
    valid_accts = [a for a in acct_list if a.get("valid", True)]
    if ct == "GEMINI-WEB" and not valid_accts:
        subtitle = "Anonymous mode"
    elif valid_accts:
        prim = next((a for a in valid_accts if a.get("primary")), valid_accts[0])
        subtitle = prim["email"]
    else:
        subtitle = "Auto-backup to Gemini Web" if cfg.get("fallback_to_web") and ct == "ANTIGRAVITY" else "Sign in required"
    return title, subtitle


def masked_ai_config(cfg: dict[str, Any] | None = None, base_dir: str | Path | None = None) -> dict[str, Any]:
    """Build UI-safe snapshot containing preferences + non-secret account summaries."""
    cur = copy.deepcopy(cfg) if cfg is not None else load_ai_config(base_dir=base_dir)
    accounts = {
        "ANTIGRAVITY": list_provider_accounts(
            "ANTIGRAVITY",
            primary_account=cur["antigravity"].get("primary_account", ""),
            base_dir=base_dir,
        ),
        "CODEX": list_provider_accounts(
            "CODEX",
            primary_account=cur["codex"].get("primary_account", ""),
            base_dir=base_dir,
        ),
        "GEMINI-WEB": list_provider_accounts(
            "GEMINI-WEB",
            primary_account=cur["gemini_web"].get("primary_account", ""),
            base_dir=base_dir,
        ),
    }

    ct = cur["client_type"]
    valid_active = [a for a in accounts[ct] if a.get("valid", True)]
    active_ready = True if ct == "GEMINI-WEB" else len(valid_active) > 0
    summary, subtitle = format_ai_summary(cur, accounts)

    return {
        **cur,
        "accounts": accounts,
        "active_ready": active_ready,
        "summary": summary,
        "account_subtitle": subtitle,
        "catalog": {
            "antigravity_models": list(ANTIGRAVITY_MODELS),
            "codex_models": list(CODEX_MODELS),
            "codex_efforts": list(CODEX_REASONING_EFFORTS),
            "gemini_web_models": list(GEMINI_WEB_MODELS),
        },
    }
