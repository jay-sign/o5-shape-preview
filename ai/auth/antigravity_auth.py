"""
Antigravity Authentication Setup
================================
Desktop and CLI Google OAuth flow for generating Antigravity credentials
inside ``<creds_dir>/antigravity/<email>.json``.
"""
from __future__ import annotations

import datetime
from pathlib import Path
import json
import secrets
import urllib.parse
import webbrowser

import requests

from atomic_io import write_text_atomic
from ..config_store import writable_provider_creds_dir
from ._oauth_loopback import (
    OAuthExchangeError,
    OAuthFlowHandle,
    fetch_avatar_data_uri,
    save_credential_json,
)

CLIENT_ID = "1071006060591-tmhssin2h21lcre235vtolojh4g403ep.apps.googleusercontent.com"
CLIENT_SECRET = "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"
REDIRECT_URI = "http://localhost:65200/oauth-callback"
REDIRECT_PORT = 65200

AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/cclog",
    "https://www.googleapis.com/auth/experimentsandconfigs",
]


def _resolve_creds_dir(creds_dir: str | Path | None = None, base_dir: str | Path | None = None) -> Path:
    if creds_dir is not None:
        return Path(creds_dir).expanduser().resolve()
    return writable_provider_creds_dir("ANTIGRAVITY", base_dir=base_dir)


def exchange_code(
    code: str,
    *,
    creds_dir: str | Path | None = None,
    base_dir: str | Path | None = None,
) -> dict:
    """Exchange authorization code for Google OAuth tokens and save atomically."""
    try:
        response = requests.post(
            TOKEN_URL,
            data={
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "grant_type": "authorization_code",
            },
            timeout=30,
        )
    except Exception as exc:
        raise OAuthExchangeError(f"Token request failed: {exc}") from exc

    if response.status_code != 200:
        raise OAuthExchangeError(f"Token exchange failed ({response.status_code}): {response.text[:300]}")

    data = response.json()
    access_token = data.get("access_token")
    if not access_token:
        raise OAuthExchangeError("Token response did not include an access token.")

    email = ""
    name = ""
    picture = ""
    try:
        user_info = requests.get(
            USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15,
        )
        if user_info.status_code == 200:
            ujson = user_info.json()
            email = str(ujson.get("email") or "").strip()
            name = str(ujson.get("name") or "").strip()
            picture = str(ujson.get("picture") or "").strip()
    except Exception:
        pass

    if not email:
        email = "user_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    avatar_url = fetch_avatar_data_uri(picture) if picture else ""

    expires_in = int(data.get("expires_in", 3600) or 3600)
    expiry_timestamp = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=expires_in)

    token_data = {
        "email": email,
        "name": name,
        "avatar_url": avatar_url,
        "access_token": access_token,
        "refresh_token": data.get("refresh_token"),
        "expiry_date": int(expiry_timestamp.timestamp() * 1000),
    }

    target_dir = _resolve_creds_dir(creds_dir=creds_dir, base_dir=base_dir)
    save_path = save_credential_json(target_dir, email, token_data)
    return {
        "ok": True,
        "provider": "ANTIGRAVITY",
        "email": email,
        "path": str(save_path),
    }


def start_antigravity_oauth(
    *,
    creds_dir: str | Path | None = None,
    base_dir: str | Path | None = None,
    timeout_sec: float = 180.0,
    host: str = "localhost",
    port: int = REDIRECT_PORT,
) -> OAuthFlowHandle:
    """Start local callback listener and return an active ``OAuthFlowHandle``."""
    state = secrets.token_urlsafe(32)
    auth_params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
    }
    auth_url = f"{AUTH_URL}?{urllib.parse.urlencode(auth_params)}"

    return OAuthFlowHandle(
        provider="ANTIGRAVITY",
        provider_label="Antigravity (Google)",
        auth_url=auth_url,
        expected_state=state,
        host=host,
        port=port,
        callback_path="/oauth-callback",
        exchange_fn=lambda code: exchange_code(code, creds_dir=creds_dir, base_dir=base_dir),
        timeout_sec=timeout_sec,
    )


def backfill_antigravity_avatar(cred_path: Path, *, timeout: float = 8.0) -> bool:
    """Populate missing ``avatar_url`` / ``name`` on an existing Antigravity credential JSON.

    Returns ``True`` only when the credential file was updated on disk. Network, token, or
    parse failures are swallowed so startup never blocks or breaks offline runs.
    """
    path = Path(cred_path)
    if not path.is_file():
        return False
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if not isinstance(raw, dict):
        return False
    existing = str(raw.get("avatar_url") or "").strip()
    if existing.startswith("data:image/"):
        return False
    if "avatar_url" in raw and isinstance(raw.get("avatar_url"), str) and raw.get("avatar_url") == "":
        # Previously checked and user had no Google profile photo.
        return False

    access_token = str(raw.get("access_token") or "").strip()
    refresh_token = str(raw.get("refresh_token") or "").strip()

    def _fetch_userinfo(tok: str) -> tuple[int, dict | None]:
        if not tok:
            return 401, None
        resp = requests.get(
            USERINFO_URL,
            headers={"Authorization": f"Bearer {tok}"},
            timeout=timeout,
        )
        if resp.status_code == 200:
            try:
                return 200, resp.json()
            except Exception:
                return 200, None
        return resp.status_code, None

    try:
        expiry_ms = int(raw.get("expiry_date") or 0)
        now_ms = int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)
        status, ujson = (401, None) if (not access_token or expiry_ms <= now_ms + 60_000) else _fetch_userinfo(access_token)
        if status != 200 and refresh_token:
            tok_resp = requests.post(
                TOKEN_URL,
                data={
                    "client_id": CLIENT_ID,
                    "client_secret": CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=timeout,
            )
            if tok_resp.status_code == 200:
                tdata = tok_resp.json()
                new_access = str(tdata.get("access_token") or "").strip()
                if new_access:
                    access_token = new_access
                    raw["access_token"] = new_access
                    expires_in = int(tdata.get("expires_in", 3600) or 3600)
                    raw["expiry_date"] = now_ms + expires_in * 1000
                    status, ujson = _fetch_userinfo(access_token)

        if status != 200 or not isinstance(ujson, dict):
            return False

        picture = str(ujson.get("picture") or "").strip()
        name = str(ujson.get("name") or "").strip()
        data_uri = fetch_avatar_data_uri(picture, timeout=timeout) if picture else ""
        if picture and not data_uri:
            # Picture download transiently failed; allow retry on a future launch.
            return False

        updated = dict(raw)
        if name and not str(updated.get("name") or "").strip():
            updated["name"] = name
        updated["avatar_url"] = data_uri
        write_text_atomic(path, json.dumps(updated, indent=2) + "\n")
        return True
    except Exception:
        return False


def login() -> None:
    """CLI entrypoint: open system browser and save credentials on callback."""
    print("\nOpening browser for Google login...")
    print("Please check your browser window.")
    handle = start_antigravity_oauth(timeout_sec=300.0)
    try:
        webbrowser.open(handle.auth_url)
    except Exception:
        print(f"\nCould not open browser. Please visit:\n{handle.auth_url}\n")

    print("Waiting for authentication callback...")
    try:
        result = handle.await_result()
        print("\nSUCCESS! Credentials saved to:")
        print(f"  {result['path']}")
        print(f"  (Account: {result['email']})")
    except KeyboardInterrupt:
        handle.cancel()
        print("\nFlow interrupted by user.")
    except Exception as exc:
        print(f"\nAuthentication failed: {exc}")


if __name__ == "__main__":
    try:
        login()
    except KeyboardInterrupt:
        print("\nExiting...")
