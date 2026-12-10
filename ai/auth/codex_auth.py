"""
Codex Authentication Setup
==========================
Desktop and CLI OpenAI OAuth PKCE flow for generating Codex credentials
inside ``<creds_dir>/codex/<email>.json``.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import urllib.parse
import webbrowser

import requests

from ..config_store import writable_provider_creds_dir
from ._oauth_loopback import (
    OAuthExchangeError,
    OAuthFlowHandle,
    fetch_avatar_data_uri,
    save_credential_json,
)

CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
AUTH_URL = "https://auth.openai.com/oauth/authorize"
TOKEN_URL = "https://auth.openai.com/oauth/token"
REDIRECT_URI = "http://localhost:1455/auth/callback"
REDIRECT_PORT = 1455

SCOPES = "openid email profile offline_access"


def generate_pkce_codes() -> tuple[str, str]:
    """Generate PKCE code verifier and code challenge (S256)."""
    verifier_bytes = secrets.token_bytes(96)
    code_verifier = base64.urlsafe_b64encode(verifier_bytes).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return code_verifier, code_challenge


def generate_state() -> str:
    """Generate a random state parameter for CSRF protection."""
    return secrets.token_urlsafe(32)


def parse_jwt_claims(token: str) -> dict:
    """Parse JWT claims without verifying signature."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return {}
        payload = parts[1]
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += "=" * padding
        decoded = base64.urlsafe_b64decode(payload)
        return json.loads(decoded)
    except Exception:
        return {}


def _resolve_creds_dir(creds_dir: str | Path | None = None, base_dir: str | Path | None = None) -> Path:
    if creds_dir is not None:
        return Path(creds_dir).expanduser().resolve()
    return writable_provider_creds_dir("CODEX", base_dir=base_dir)


def exchange_code(
    code: str,
    code_verifier: str,
    *,
    creds_dir: str | Path | None = None,
    base_dir: str | Path | None = None,
) -> dict:
    """Exchange authorization code + PKCE verifier for OpenAI tokens and save atomically."""
    try:
        response = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "client_id": CLIENT_ID,
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "code_verifier": code_verifier,
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
            timeout=30,
        )
    except Exception as exc:
        raise OAuthExchangeError(f"Token request failed: {exc}") from exc

    if response.status_code != 200:
        raise OAuthExchangeError(f"Token exchange failed ({response.status_code}): {response.text[:300]}")

    data = response.json()
    id_token = data.get("id_token", "")
    claims = parse_jwt_claims(id_token)
    email = str(claims.get("email") or "").strip() or (
        "codex_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    )
    name = str(claims.get("name") or "").strip()
    picture = str(claims.get("picture") or "").strip()
    avatar_url = fetch_avatar_data_uri(picture) if picture else ""
    auth_info = claims.get("https://api.openai.com/auth") or {}
    if not isinstance(auth_info, dict):
        auth_info = {}
    account_id = str(auth_info.get("chatgpt_account_id") or "")
    plan_type = str(auth_info.get("chatgpt_plan_type") or "")

    token_data = {
        "type": "codex",
        "email": email,
        "name": name,
        "avatar_url": avatar_url,
        "access_token": data.get("access_token", ""),
        "refresh_token": data.get("refresh_token", ""),
        "id_token": id_token,
        "account_id": account_id,
        "plan_type": plan_type,
        "expires_in": data.get("expires_in", 3600),
        "last_refresh": datetime.now(timezone.utc).isoformat(),
    }

    target_dir = _resolve_creds_dir(creds_dir=creds_dir, base_dir=base_dir)
    save_path = save_credential_json(target_dir, email, token_data)
    return {
        "ok": True,
        "provider": "CODEX",
        "email": email,
        "account_id": account_id,
        "plan_type": plan_type,
        "path": str(save_path),
    }


def start_codex_oauth(
    *,
    creds_dir: str | Path | None = None,
    base_dir: str | Path | None = None,
    timeout_sec: float = 180.0,
    host: str = "127.0.0.1",
    port: int = REDIRECT_PORT,
) -> OAuthFlowHandle:
    """Start local PKCE callback listener and return an active ``OAuthFlowHandle``."""
    code_verifier, code_challenge = generate_pkce_codes()
    state = generate_state()
    auth_params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "login",
        "id_token_add_organizations": "true",
        "codex_cli_simplified_flow": "true",
    }
    auth_url = f"{AUTH_URL}?{urllib.parse.urlencode(auth_params)}"

    return OAuthFlowHandle(
        provider="CODEX",
        provider_label="Codex (OpenAI)",
        auth_url=auth_url,
        expected_state=state,
        host=host,
        port=port,
        callback_path="/auth/callback",
        exchange_fn=lambda code: exchange_code(
            code,
            code_verifier,
            creds_dir=creds_dir,
            base_dir=base_dir,
        ),
        timeout_sec=timeout_sec,
    )


def login() -> None:
    """CLI entrypoint: open system browser and save PKCE credentials on callback."""
    print("\nOpening browser for OpenAI login...")
    print("Please check your browser window.")
    handle = start_codex_oauth(timeout_sec=300.0)
    try:
        webbrowser.open(handle.auth_url)
    except Exception:
        print(f"\nCould not open browser. Please visit this URL:\n{handle.auth_url}\n")

    print("Waiting for authentication callback...")
    try:
        result = handle.await_result()
        print("\nSUCCESS! Credentials saved to:")
        print(f"  {result['path']}")
        print(f"  (Account: {result['email']}, Plan: {result.get('plan_type') or 'N/A'})")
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
