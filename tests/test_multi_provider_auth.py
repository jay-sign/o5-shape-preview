"""Comprehensive unit & RPC tests for multi-provider auth, config store, and OAuth."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest
import requests

from ai import Agent, clear_provider_cooldowns
from ai.auth._oauth_loopback import OAuthExchangeError, OAuthPortBusyError
from ai.auth.antigravity_auth import start_antigravity_oauth
from ai.auth.codex_auth import start_codex_oauth
from ai.auth.gemini_web_auth import verify_and_save_cookies
from ai.config_store import (
    load_ai_config,
    masked_ai_config,
    remove_provider_account,
    save_ai_config,
    set_active_provider_account,
)
from model_config import resolve_runtime_ai_choice


@pytest.fixture(autouse=True)
def _clean_env_and_cooldowns(monkeypatch, tmp_path):
    monkeypatch.setenv("O5_CREDS_DIR", str(tmp_path / ".credentials"))
    monkeypatch.setenv("O5_ISOLATE_CREDS", "1")
    monkeypatch.delenv("O5_MODEL", raising=False)
    monkeypatch.delenv("O5_CLIENT_TYPE", raising=False)
    monkeypatch.delenv("O5_GEMINI_WEB_FALLBACK", raising=False)
    monkeypatch.delenv("O5_SHAPE_PRIMARY_ACCOUNT", raising=False)
    clear_provider_cooldowns()
    yield
    clear_provider_cooldowns()


def _local_get(url: str) -> tuple[int, str]:
    """Hit local OAuth callback directly, bypassing system proxies and requests monkeypatches."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace")


def _make_fake_jwt(claims: dict) -> str:
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).rstrip(b"=").decode()
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"{hdr}.{body}.sig"


def test_ai_config_store_defaults_and_corruption_recovery(tmp_path):
    cfg = load_ai_config(base_dir=tmp_path)
    assert cfg["client_type"] == "ANTIGRAVITY"
    assert cfg["model"] == "gemini-4-hydrogen-medium"
    assert cfg["fallback_to_web"] is True

    (tmp_path / "ai_config.json").write_text("{corrupt json", encoding="utf-8")
    recovered = load_ai_config(base_dir=tmp_path)
    assert recovered["client_type"] == "ANTIGRAVITY"
    assert recovered["model"] == "gemini-4-hydrogen-medium"


def test_ai_config_preserves_provider_choices_and_strips_secrets(tmp_path):
    creds = tmp_path / ".credentials"
    (creds / "antigravity").mkdir(parents=True)
    (creds / "codex").mkdir(parents=True)
    (creds / "gemini_web").mkdir(parents=True)

    (creds / "antigravity" / "ag@gmail.com.json").write_text(json.dumps({
        "email": "ag@gmail.com",
        "access_token": "SECRET_AG_ACCESS",
        "refresh_token": "SECRET_AG_REFRESH",
    }), encoding="utf-8")
    (creds / "codex" / "cx@openai.com.json").write_text(json.dumps({
        "email": "cx@openai.com",
        "access_token": "SECRET_CX_ACCESS",
        "refresh_token": "SECRET_CX_REFRESH",
        "id_token": "SECRET_CX_ID",
        "account_id": "acct_123",
        "plan_type": "pro",
    }), encoding="utf-8")
    (creds / "gemini_web" / "gw@gmail.com.json").write_text(json.dumps({
        "email": "gw@gmail.com",
        "cookies": {"__Secure-1PSID": "SECRET_COOKIE_PSID"},
        "at_token": "SECRET_SNLM0E",
    }), encoding="utf-8")

    save_ai_config({
        "client_type": "ANTIGRAVITY",
        "model": "gemini-4-hydrogen-low",
        "fallback_to_web": False,
    }, base_dir=tmp_path)
    save_ai_config({
        "client_type": "CODEX",
        "model": "gpt-6.2-sol",
        "codex": {"reasoning_effort": "xhigh", "primary_account": "cx@openai.com"},
    }, base_dir=tmp_path)
    save_ai_config({
        "client_type": "GEMINI-WEB",
        "model": "4-carbon",
    }, base_dir=tmp_path)

    # Switching back preserves earlier per-provider model & fallback flag
    back = save_ai_config({"client_type": "ANTIGRAVITY"}, base_dir=tmp_path)
    assert back["model"] == "gemini-4-hydrogen-low"
    assert back["fallback_to_web"] is False
    assert back["codex"]["reasoning_effort"] == "xhigh"
    assert back["gemini_web"]["model"] == "4-carbon"

    snap = masked_ai_config(base_dir=tmp_path)
    dumped = json.dumps(snap)
    for leak in ("SECRET_AG_ACCESS", "SECRET_AG_REFRESH", "SECRET_CX_ACCESS", "SECRET_CX_REFRESH", "SECRET_CX_ID", "SECRET_COOKIE_PSID", "SECRET_SNLM0E"):
        assert leak not in dumped
    assert snap["accounts"]["ANTIGRAVITY"][0]["email"] == "ag@gmail.com"
    assert snap["accounts"]["CODEX"][0]["plan_type"] == "pro"
    assert snap["accounts"]["GEMINI-WEB"][0]["valid"] is True


def test_model_config_precedence_and_agent_reasoning_effort(monkeypatch, tmp_path):
    save_ai_config({
        "client_type": "CODEX",
        "codex": {"model": "gpt-6.2-sol", "reasoning_effort": "high", "primary_account": "cx@openai.com"},
    }, base_dir=tmp_path)

    resolved = resolve_runtime_ai_choice(base_dir=tmp_path)
    assert resolved["client_type"] == "CODEX"
    assert resolved["model"] == "gpt-6.2-sol"
    assert resolved["codex_reasoning_effort"] == "high"
    assert resolved["primary_account"] == "cx@openai.com"

    # Explicit env var overrides saved config
    monkeypatch.setenv("O5_CLIENT_TYPE", "GEMINI-WEB")
    monkeypatch.setenv("O5_MODEL", "4-hydrogen")
    overridden = resolve_runtime_ai_choice(base_dir=tmp_path)
    assert overridden["client_type"] == "GEMINI-WEB"
    assert overridden["model"] == "4-hydrogen"

    # Agent codex_reasoning_effort validation + clone propagation
    monkeypatch.delenv("O5_CLIENT_TYPE", raising=False)
    monkeypatch.delenv("O5_MODEL", raising=False)
    cx_dir = tmp_path / ".credentials" / "codex"
    cx_dir.mkdir(parents=True)
    (cx_dir / "cx@openai.com.json").write_text(json.dumps({
        "email": "cx@openai.com",
        "access_token": "tok1",
        "refresh_token": "ref1",
        "account_id": "acct_1",
    }), encoding="utf-8")

    monkeypatch.setattr(Agent, "_refresh_codex_token", lambda self, cred: cred)
    agent = Agent(client_type="CODEX", codex_reasoning_effort="xhigh")
    assert agent.codex_reasoning_effort == "xhigh"
    clone = agent.copy()
    assert clone.codex_reasoning_effort == "xhigh"


def test_codex_refresh_persists_without_deadlock(monkeypatch, tmp_path):
    cx_dir = tmp_path / ".credentials" / "codex"
    cx_dir.mkdir(parents=True)
    cred_file = cx_dir / "cx@openai.com.json"
    cred_file.write_text(json.dumps({
        "email": "cx@openai.com",
        "access_token": "old_acc",
        "refresh_token": "old_ref",
        "account_id": "acct_1",
    }), encoding="utf-8")

    class _FakeResp:
        status_code = 200
        def json(self):
            return {"access_token": "new_acc", "refresh_token": "new_ref"}

    monkeypatch.setattr(requests, "post", lambda *a, **kw: _FakeResp())
    agent = Agent(client_type="CODEX")
    assert agent.credentials.access_token == "new_acc"
    on_disk = json.loads(cred_file.read_text(encoding="utf-8"))
    assert on_disk["access_token"] == "new_acc"
    assert on_disk["refresh_token"] == "new_ref"


def test_antigravity_oauth_loopback_csrf_and_save(monkeypatch, tmp_path):
    class _FakeTokenResp:
        status_code = 200
        def json(self):
            return {"access_token": "ag_tok", "refresh_token": "ag_ref", "expires_in": 3600}

    class _FakeUserResp:
        status_code = 200
        def json(self):
            return {"email": "jay.dev@gmail.com"}

    monkeypatch.setattr("ai.auth.antigravity_auth.requests.post", lambda *a, **kw: _FakeTokenResp())
    monkeypatch.setattr("ai.auth.antigravity_auth.requests.get", lambda *a, **kw: _FakeUserResp())

    # 1. Wrong state rejects with HTTP 400 + OAuthExchangeError
    bad_handle = start_antigravity_oauth(base_dir=tmp_path, host="127.0.0.1", port=0, timeout_sec=10)
    status_bad, _ = _local_get(f"http://127.0.0.1:{bad_handle.port}/oauth-callback?code=c1&state=tampered")
    assert status_bad == 400
    with pytest.raises(OAuthExchangeError, match="State mismatch"):
        bad_handle.await_result()

    # 2. Valid state saves credentials atomically into <base_dir>/.credentials/antigravity/
    handle = start_antigravity_oauth(base_dir=tmp_path, host="127.0.0.1", port=0, timeout_sec=10)
    parsed = urllib.parse.urlparse(handle.auth_url)
    state = urllib.parse.parse_qs(parsed.query)["state"][0]
    status_ok, body_ok = _local_get(f"http://127.0.0.1:{handle.port}/oauth-callback?code=c_ok&state={state}")
    assert status_ok == 200
    assert "Antigravity (Google) connected" in body_ok

    res = handle.await_result()
    assert res["email"] == "jay.dev@gmail.com"
    saved = json.loads(Path(res["path"]).read_text(encoding="utf-8"))
    assert saved["refresh_token"] == "ag_ref"


def test_codex_pkce_oauth_loopback_and_jwt_extraction(monkeypatch, tmp_path):
    fake_id_token = _make_fake_jwt({
        "email": "builder@openai.com",
        "https://api.openai.com/auth": {
            "chatgpt_account_id": "acct_999",
            "chatgpt_plan_type": "plus",
        },
    })
    seen_post = {}

    class _FakeResp:
        status_code = 200
        def json(self):
            return {
                "access_token": "cx_acc",
                "refresh_token": "cx_ref",
                "id_token": fake_id_token,
                "expires_in": 3600,
            }

    def _fake_post(url, data=None, **kw):
        seen_post.update(data or {})
        return _FakeResp()

    monkeypatch.setattr("ai.auth.codex_auth.requests.post", _fake_post)

    handle = start_codex_oauth(base_dir=tmp_path, host="127.0.0.1", port=0, timeout_sec=10)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(handle.auth_url).query)
    state = q["state"][0]
    challenge = q["code_challenge"][0]

    status_ok, _ = _local_get(f"http://127.0.0.1:{handle.port}/auth/callback?code=cx_code&state={state}")
    assert status_ok == 200
    res = handle.await_result()
    assert res["email"] == "builder@openai.com"
    assert res["plan_type"] == "plus"

    # Verify S256 PKCE verifier matches URL code_challenge
    verifier = seen_post["code_verifier"]
    computed = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    assert computed == challenge


def test_oauth_port_conflict_and_cancel_releases_socket(tmp_path):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    busy_port = sock.getsockname()[1]
    try:
        with pytest.raises(OAuthPortBusyError):
            start_codex_oauth(base_dir=tmp_path, host="127.0.0.1", port=busy_port, timeout_sec=5)
    finally:
        sock.close()

    handle = start_codex_oauth(base_dir=tmp_path, host="127.0.0.1", port=busy_port, timeout_sec=30)
    handle.cancel()

    # Port must be immediately rebindable after cancel
    rebind = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        rebind.bind(("127.0.0.1", busy_port))
    finally:
        rebind.close()


def test_gemini_web_cookie_validation_and_removal_resets_paid_tier(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="Missing required"):
        verify_and_save_cookies("foo=bar", base_dir=tmp_path, verify=True)

    def _fake_bootstrap(sess, cred=None, timeout=None):
        cred.at_token = "verified_snlm0e"
        cred.build_label = "boq_test"
        return {"SNlM0e": "verified_snlm0e", "oPEP7c": "webuser@gmail.com"}

    monkeypatch.setattr("ai.auth.gemini_web_auth.bootstrap_session", _fake_bootstrap)
    cred = verify_and_save_cookies(
        "__Secure-1PSID=abc; __Secure-3PSID=def",
        base_dir=tmp_path,
        verify=True,
    )
    assert cred.email == "webuser@gmail.com"
    save_ai_config({"client_type": "GEMINI-WEB", "model": "4-carbon"}, base_dir=tmp_path)

    removed, snap = remove_provider_account("GEMINI-WEB", "webuser@gmail.com", base_dir=tmp_path)
    assert removed is True
    assert snap["accounts"]["GEMINI-WEB"] == []
    # Without cookie accounts, paid 4-carbon falls back to anonymous auto
    assert snap["gemini_web"]["model"] == "auto"
    assert snap["model"] == "auto"


def test_server_bridge_ai_rpc_lifecycle(monkeypatch, tmp_path):
    import server as srv

    emitted: list[dict] = []
    monkeypatch.setattr(srv, "emit", lambda payload: emitted.append(payload))

    bridge = srv.Server()
    bridge.handle({"id": 1, "method": "set_data_dir", "params": {"path": str(tmp_path)}})
    assert any(m.get("event") == "ai_config_updated" for m in emitted)

    bridge.handle({"id": 10, "method": "get_app_info", "params": {}})
    info_reply = next(m for m in emitted if m.get("id") == 10)["result"]
    assert Path(info_reply["data_dir"]) == tmp_path
    assert Path(info_reply["projects_dir"]) == tmp_path / "projects"

    # 1. Start Antigravity OAuth on port 0, hit callback, verify provider_auth_result
    class _FakeTokenResp:
        status_code = 200
        def json(self):
            return {"access_token": "srv_tok", "refresh_token": "srv_ref", "expires_in": 3600}

    class _FakeUserResp:
        status_code = 200
        def json(self):
            return {"email": "desktop@gmail.com"}

    monkeypatch.setattr("ai.auth.antigravity_auth.requests.post", lambda *a, **kw: _FakeTokenResp())
    monkeypatch.setattr("ai.auth.antigravity_auth.requests.get", lambda *a, **kw: _FakeUserResp())

    emitted.clear()
    bridge.handle({"id": 2, "method": "start_provider_auth", "params": {"provider": "ANTIGRAVITY", "port": 0}})
    start_reply = next(m for m in emitted if m.get("id") == 2)["result"]
    port = start_reply["port"]
    state = urllib.parse.parse_qs(urllib.parse.urlparse(start_reply["auth_url"]).query)["state"][0]

    status_srv, _ = _local_get(f"http://localhost:{port}/oauth-callback?code=srv_code&state={state}")
    assert status_srv == 200

    deadline = time.monotonic() + 5.0
    auth_evt = None
    while time.monotonic() < deadline:
        auth_evt = next((m for m in emitted if m.get("event") == "provider_auth_result"), None)
        if auth_evt:
            break
        time.sleep(0.05)

    assert auth_evt is not None
    assert auth_evt["data"]["ok"] is True
    assert auth_evt["data"]["email"] == "desktop@gmail.com"
    assert auth_evt["data"]["config"]["accounts"]["ANTIGRAVITY"][0]["email"] == "desktop@gmail.com"

    # 2. Switch settings & remove account
    emitted.clear()
    bridge.handle({
        "id": 3,
        "method": "set_ai_config",
        "params": {"client_type": "ANTIGRAVITY", "model": "gemini-4-hydrogen-high", "fallback_to_web": False},
    })
    res3 = next(m for m in emitted if m.get("id") == 3)["result"]
    assert res3["model"] == "gemini-4-hydrogen-high"
    assert res3["fallback_to_web"] is False

    emitted.clear()
    bridge.handle({
        "id": 4,
        "method": "remove_provider_account",
        "params": {"provider": "ANTIGRAVITY", "email": "desktop@gmail.com"},
    })
    res4 = next(m for m in emitted if m.get("id") == 4)["result"]
    assert res4["removed"] is True
    assert res4["config"]["accounts"]["ANTIGRAVITY"] == []

    # 3. Cancel in-flight auth releases port cleanly
    emitted.clear()
    bridge.handle({"id": 5, "method": "start_provider_auth", "params": {"provider": "CODEX", "port": 0}})
    fid = next(m for m in emitted if m.get("id") == 5)["result"]["flow_id"]
    bridge.handle({"id": 6, "method": "cancel_provider_auth", "params": {"flow_id": fid}})
    res6 = next(m for m in emitted if m.get("id") == 6)["result"]
    assert res6["cancelled"] is True


_TINY_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def test_fetch_avatar_data_uri_validation_and_google_resize(monkeypatch):
    from ai.auth._oauth_loopback import fetch_avatar_data_uri

    # Non-HTTPS or malformed values must be rejected immediately without HTTP requests
    assert fetch_avatar_data_uri("http://example.com/a.png") == ""
    assert fetch_avatar_data_uri("javascript:alert(1)") == ""
    assert fetch_avatar_data_uri("data:image/svg+xml;base64,PHN2Zz4=") == ""

    seen_urls: list[str] = []

    class _MockImgResp:
        def __init__(self, status_code=200, ct="image/png", body=_TINY_PNG_BYTES):
            self.status_code = status_code
            self.headers = {"Content-Type": ct, "Content-Length": str(len(body))}
            self._body = body

        def iter_content(self, chunk_size=16384):
            yield self._body

        def close(self):
            pass

    def _fake_get(url, timeout=8.0, stream=True):
        seen_urls.append(url)
        if "bad-mime" in url:
            return _MockImgResp(ct="text/html", body=b"<html>no</html>")
        if "too-big" in url:
            return _MockImgResp(ct="image/png", body=b"x" * (140 * 1024))
        return _MockImgResp()

    monkeypatch.setattr("ai.auth._oauth_loopback.requests.get", _fake_get)

    uri = fetch_avatar_data_uri("https://lh3.googleusercontent.com/a/ACgTestUser")
    assert uri.startswith("data:image/png;base64,")
    assert seen_urls[-1].endswith("=s96-c")

    # Already-sized URL should preserve its explicit size parameter
    fetch_avatar_data_uri("https://lh3.googleusercontent.com/a/ACgTestUser=s64-c")
    assert seen_urls[-1].endswith("=s64-c")

    assert fetch_avatar_data_uri("https://example.com/bad-mime") == ""
    assert fetch_avatar_data_uri("https://example.com/too-big") == ""


def test_backfill_antigravity_avatar_and_metadata_safety(monkeypatch, tmp_path):
    from ai.auth.antigravity_auth import backfill_antigravity_avatar
    from ai.config_store import list_provider_accounts, writable_provider_creds_dir

    ag_dir = writable_provider_creds_dir("ANTIGRAVITY", base_dir=tmp_path)
    ag_dir.mkdir(parents=True, exist_ok=True)
    cred_path = ag_dir / "jay@example.com.json"
    cred_path.write_text(
        json.dumps({
            "email": "jay@example.com",
            "access_token": "old_tok",
            "refresh_token": "ref_tok",
            "expiry_date": 1000,
        }),
        encoding="utf-8",
    )

    class _FakeTokResp:
        status_code = 200
        def json(self):
            return {"access_token": "fresh_tok", "expires_in": 3600}

    class _FakeGetResp:
        def __init__(self, is_img=False):
            self.status_code = 200
            self.headers = {"Content-Type": "image/png" if is_img else "application/json"}
            self._is_img = is_img

        def json(self):
            return {
                "email": "jay@example.com",
                "name": "Jay",
                "picture": "https://lh3.googleusercontent.com/a/JayAvatar",
            }

        def iter_content(self, chunk_size=16384):
            yield _TINY_PNG_BYTES

        def close(self):
            pass

    monkeypatch.setattr("ai.auth.antigravity_auth.requests.post", lambda *a, **kw: _FakeTokResp())
    monkeypatch.setattr("ai.auth.antigravity_auth.requests.get", lambda *a, **kw: _FakeGetResp(False))
    monkeypatch.setattr("ai.auth._oauth_loopback.requests.get", lambda *a, **kw: _FakeGetResp(True))

    assert backfill_antigravity_avatar(cred_path) is True
    saved = json.loads(cred_path.read_text(encoding="utf-8"))
    assert saved["name"] == "Jay"
    assert saved["avatar_url"].startswith("data:image/png;base64,")

    # Idempotent once populated
    assert backfill_antigravity_avatar(cred_path) is False

    accounts = list_provider_accounts("ANTIGRAVITY", base_dir=tmp_path)
    assert len(accounts) == 1
    assert accounts[0]["avatar_url"].startswith("data:image/png;base64,")
    assert accounts[0]["name"] == "Jay"

    # Untrusted remote URL inside JSON metadata must be stripped by CSP guard
    unsafe_path = ag_dir / "other@example.com.json"
    unsafe_path.write_text(
        json.dumps({
            "email": "other@example.com",
            "refresh_token": "ref_2",
            "avatar_url": "https://evil.example.com/tracker.png",
        }),
        encoding="utf-8",
    )
    accts2 = list_provider_accounts("ANTIGRAVITY", base_dir=tmp_path)
    other = next(a for a in accts2 if a["email"] == "other@example.com")
    assert other["avatar_url"] == ""


def test_provider_override_defaults_and_delete_project_guard(monkeypatch, tmp_path):
    from types import SimpleNamespace
    import server as srv
    from model_config import resolve_runtime_ai_choice

    # Overriding provider without an explicit model should use that provider's own default model
    codex_choice = resolve_runtime_ai_choice(client_type_override="CODEX", base_dir=tmp_path)
    assert codex_choice["client_type"] == "CODEX"
    assert codex_choice["model"] == "gpt-6.2-sol"

    web_choice = resolve_runtime_ai_choice(client_type_override="GEMINI-WEB", base_dir=tmp_path)
    assert web_choice["client_type"] == "GEMINI-WEB"
    assert web_choice["model"] == "auto"

    # Server refuses deleting a project while a build is active on it
    emitted: list[dict] = []
    monkeypatch.setattr(srv, "emit", lambda payload: emitted.append(payload))
    bridge = srv.Server()
    bridge.store.base_dir = tmp_path
    proj = bridge.store.create_project("Active sim", prompt="Active sim")
    slug = proj["slug"]
    bridge._bind_active_env("run_active", SimpleNamespace(project_slug=slug))
    try:
        bridge._delete_project(77, {"slug": slug})
        reply = next(m for m in emitted if m.get("id") == 77)
        assert "active" in reply.get("error", "").lower()
        assert bridge.store.dir_for(slug).is_dir()
    finally:
        bridge._clear_active_env("run_active")

