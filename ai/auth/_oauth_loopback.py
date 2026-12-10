"""Shared local OAuth loopback server & atomic credential persistence for desktop auth."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import threading
import time
import urllib.parse
from typing import Callable

import requests

from atomic_io import write_text_atomic
from ..config_store import sanitize_account_stem

_MAX_AVATAR_BYTES = 128 * 1024
_ALLOWED_AVATAR_MIMES = frozenset(
    {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}
)


class OAuthFlowError(RuntimeError):
    """Base error raised for OAuth sign-in failures."""


class OAuthCancelledError(OAuthFlowError):
    """Raised when the user or desktop modal cancels an in-flight sign-in."""


class OAuthPortBusyError(OAuthFlowError):
    """Raised when the local OAuth callback port is already in use."""


class OAuthTimeoutError(OAuthFlowError):
    """Raised when no browser callback arrives before the timeout expires."""


class OAuthExchangeError(OAuthFlowError):
    """Raised when callback validation or token exchange fails."""


def _success_html(provider_label: str) -> str:
    safe_label = html.escape(provider_label)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Signed in — o5 Shape</title>
  <style>
    *, *::before, *::after {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      display: flex; justify-content: center; align-items: center; min-height: 100vh;
      background: #121212; color: #eceae6;
    }}
    .card {{
      width: min(440px, 92vw); padding: 36px 32px; border-radius: 18px;
      background: #181817; border: 1px solid #292826; text-align: center;
      box-shadow: 0 24px 64px rgba(0,0,0,.55);
    }}
    .dot {{
      width: 54px; height: 54px; margin: 0 auto 20px; border-radius: 50%;
      display: grid; place-items: center;
      background: rgba(157, 184, 159, .12); border: 1px solid rgba(157, 184, 159, .32);
      color: #9db89f;
    }}
    h1 {{ font-size: 18px; font-weight: 500; letter-spacing: -0.01em; margin-bottom: 8px; }}
    p {{ color: #98948b; font-size: 13.5px; line-height: 1.5; }}
    .hint {{ margin-top: 20px; padding-top: 16px; border-top: 1px solid #1f1e1c; color: #848076; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="dot">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="4 12 9 17 20 6"></polyline>
      </svg>
    </div>
    <h1>{safe_label} connected</h1>
    <p>Authentication succeeded. You can close this browser tab.</p>
    <div class="hint">Return to o5 Shape to continue</div>
  </div>
</body>
</html>"""


def _error_html(error_text: str) -> str:
    safe_err = html.escape(error_text or "Authentication failed.")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Sign-in issue — o5 Shape</title>
  <style>
    *, *::before, *::after {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      display: flex; justify-content: center; align-items: center; min-height: 100vh;
      background: #121212; color: #eceae6;
    }}
    .card {{
      width: min(460px, 92vw); padding: 36px 32px; border-radius: 18px;
      background: #181817; border: 1px solid #292826; text-align: center;
      box-shadow: 0 24px 64px rgba(0,0,0,.55);
    }}
    .dot {{
      width: 54px; height: 54px; margin: 0 auto 20px; border-radius: 50%;
      display: grid; place-items: center;
      background: rgba(196, 137, 106, .12); border: 1px solid rgba(196, 137, 106, .32);
      color: #c4896a;
    }}
    h1 {{ font-size: 18px; font-weight: 500; margin-bottom: 8px; }}
    p {{ color: #98948b; font-size: 13.5px; line-height: 1.5; }}
    .msg {{
      margin-top: 14px; padding: 10px 12px; border-radius: 10px;
      background: #121212; border: 1px solid #292826; color: #c4896a;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; word-break: break-word;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="dot">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">
        <line x1="18" y1="6" x2="6" y2="18"></line>
        <line x1="6" y1="6" x2="18" y2="18"></line>
      </svg>
    </div>
    <h1>Sign-in could not complete</h1>
    <p>Return to o5 Shape and try again.</p>
    <div class="msg">{safe_err}</div>
  </div>
</body>
</html>"""


class _ReusableHTTPServer(HTTPServer):
    allow_reuse_address = True


@dataclass
class _FlowState:
    expected_path: str
    expected_state: str
    provider_label: str
    done_event: threading.Event = field(default_factory=threading.Event)
    auth_code: str | None = None
    auth_state: str | None = None
    error: str | None = None


def _make_handler(flow_state: _FlowState):
    class CallbackHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _write_html(self, status: int, body: str) -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != flow_state.expected_path:
                self.send_response(404)
                self.end_headers()
                return

            params = urllib.parse.parse_qs(parsed.query)
            if "error" in params:
                err = params.get("error_description", params["error"])[0]
                flow_state.error = err
                self._write_html(400, _error_html(err))
                flow_state.done_event.set()
                return

            code = params.get("code", [None])[0]
            state = params.get("state", [None])[0]
            if not code:
                err = "Missing authorization code in callback."
                flow_state.error = err
                self._write_html(400, _error_html(err))
                flow_state.done_event.set()
                return

            if state != flow_state.expected_state:
                err = "State mismatch — please retry sign-in from o5 Shape."
                flow_state.error = err
                self._write_html(400, _error_html(err))
                flow_state.done_event.set()
                return

            flow_state.auth_code = code
            flow_state.auth_state = state
            self._write_html(200, _success_html(flow_state.provider_label))
            flow_state.done_event.set()

    return CallbackHandler


class OAuthFlowHandle:
    """Thread-safe controller for one active localhost OAuth callback flow."""

    def __init__(
        self,
        *,
        provider: str,
        provider_label: str,
        auth_url: str,
        expected_state: str,
        host: str,
        port: int,
        callback_path: str,
        exchange_fn: Callable[[str], dict],
        timeout_sec: float = 180.0,
    ) -> None:
        self.provider = provider
        self.provider_label = provider_label
        self.auth_url = auth_url
        self.expected_state = expected_state
        self.timeout_sec = float(timeout_sec)
        self._exchange_fn = exchange_fn
        self._cancel_event = threading.Event()
        self._closed = False
        self._lock = threading.Lock()
        self._state = _FlowState(
            expected_path=callback_path,
            expected_state=expected_state,
            provider_label=provider_label,
        )

        handler_cls = _make_handler(self._state)
        try:
            self._server = _ReusableHTTPServer((host, port), handler_cls)
        except OSError as exc:
            raise OAuthPortBusyError(
                f"Local sign-in port {port} is already in use by another process. "
                f"Close any open terminal/browser login on port {port} and try again."
            ) from exc

        self._server.timeout = 0.25
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    def _serve_loop(self) -> None:
        try:
            while not self._cancel_event.is_set() and not self._state.done_event.is_set():
                try:
                    self._server.handle_request()
                except OSError:
                    break
        finally:
            self.close()

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                try:
                    self._server.server_close()
                except Exception:
                    pass
        if threading.current_thread() is not self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def cancel(self) -> None:
        self._cancel_event.set()
        self._state.done_event.set()
        self.close()

    def await_result(self) -> dict:
        """Wait for callback, validate, exchange code for tokens, and return metadata."""
        deadline = time.monotonic() + self.timeout_sec
        try:
            while not self._state.done_event.wait(timeout=0.15):
                if self._cancel_event.is_set():
                    raise OAuthCancelledError("Sign-in cancelled.")
                if time.monotonic() >= deadline:
                    raise OAuthTimeoutError("Sign-in timed out before the browser returned.")

            if self._cancel_event.is_set():
                raise OAuthCancelledError("Sign-in cancelled.")
            if self._state.error:
                raise OAuthExchangeError(self._state.error)
            if not self._state.auth_code:
                raise OAuthTimeoutError("No authorization code received.")
            return self._exchange_fn(self._state.auth_code)
        finally:
            self.cancel()


def _size_google_avatar_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()
    if "googleusercontent.com" not in host:
        return url
    last_seg = parsed.path.rsplit("/", 1)[-1]
    if "=" in last_seg:
        return url
    new_path = parsed.path.rstrip("/") + "=s96-c"
    return urllib.parse.urlunparse(parsed._replace(path=new_path))


def fetch_avatar_data_uri(url: str, *, timeout: float = 8.0) -> str:
    """Download a small profile image over HTTPS and encode it as a bounded ``data:image/...`` URI.

    Returns ``""`` on invalid URLs, unsupported MIME types, oversized payloads, or network errors
    so avatar resolution never blocks authentication or violates Electron's ``img-src`` CSP.
    """
    clean = str(url or "").strip()
    if not clean:
        return ""
    if clean.startswith("data:image/"):
        header, _, b64_part = clean.partition(",")
        mime = header[len("data:") :].split(";", 1)[0].strip().lower()
        if ";base64" not in header.lower() or mime not in _ALLOWED_AVATAR_MIMES or not b64_part:
            return ""
        # Base64 expands 3 bytes -> 4 chars.
        if len(clean) > (_MAX_AVATAR_BYTES * 4 // 3) + 64:
            return ""
        return clean

    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        return ""

    target_url = _size_google_avatar_url(clean)
    try:
        resp = requests.get(target_url, timeout=timeout, stream=True)
    except Exception:
        return ""

    try:
        if resp.status_code != 200:
            return ""
        raw_ct = str(resp.headers.get("Content-Type") or "")
        mime = raw_ct.split(";", 1)[0].strip().lower()
        if mime == "image/jpg":
            mime = "image/jpeg"
        if mime not in _ALLOWED_AVATAR_MIMES:
            return ""

        content_len = resp.headers.get("Content-Length")
        if content_len:
            try:
                if int(content_len) > _MAX_AVATAR_BYTES:
                    return ""
            except (TypeError, ValueError):
                pass

        chunks: list[bytes] = []
        total = 0
        for chunk in resp.iter_content(chunk_size=16384):
            if not chunk:
                continue
            total += len(chunk)
            if total > _MAX_AVATAR_BYTES:
                return ""
            chunks.append(chunk)
        raw_bytes = b"".join(chunks)
        if not raw_bytes:
            return ""
        encoded = base64.b64encode(raw_bytes).decode("ascii")
        return f"data:{mime};base64,{encoded}"
    except Exception:
        return ""
    finally:
        try:
            resp.close()
        except Exception:
            pass


def save_credential_json(creds_dir: Path, email: str, token_data: dict) -> Path:
    """Atomically write ``<email>.json`` into ``creds_dir``."""
    target_dir = Path(creds_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = sanitize_account_stem(email)
    save_path = target_dir / f"{stem}.json"
    write_text_atomic(save_path, json.dumps(token_data, indent=2) + "\n")
    return save_path
