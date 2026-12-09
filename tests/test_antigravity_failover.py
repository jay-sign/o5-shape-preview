"""Regression tests for Antigravity Hydrogen defaults and GEMINI-WEB failover."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from google.oauth2.credentials import Credentials

from ai import (
    ANTIGRAVITY_DEFAULT_MODEL,
    BACKUP_MODELS,
    Agent,
    Response,
    StreamChunk,
    clear_provider_cooldowns,
)
import ai.gemini_web as _gw


class _FakeResp:
    def __init__(self, status: int, body: bytes | str | dict):
        self.status = status
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        self._body = body.encode("utf-8") if isinstance(body, str) else body

        class _Content:
            def __init__(self, payload: bytes):
                self._payload = payload

            async def iter_any(self):
                if self._payload:
                    yield self._payload

        self.content = _Content(self._body)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def text(self):
        return self._body.decode("utf-8", errors="replace")

    async def json(self):
        return json.loads(self._body.decode("utf-8"))


class _FakeSession:
    def __init__(self, handler):
        self._handler = handler

    def post(self, url, headers=None, json=None):
        return self._handler(url, headers or {}, json or {})


def _write_antigravity_cred(dir_path: Path, name: str, token: str = "tok") -> None:
    dir_path.mkdir(parents=True, exist_ok=True)
    payload = {
        "access_token": token,
        "refresh_token": f"refresh-{name}",
        "project_id": f"proj-{name}",
        "expiry_date": 4102444800000,  # 2100-01-01
    }
    (dir_path / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture(autouse=True)
def _reset_cooldowns():
    clear_provider_cooldowns()
    yield
    clear_provider_cooldowns()


def test_defaults_and_thinking_tiers():
    import model_config

    assert model_config.DEFAULT_CLIENT_TYPE == "ANTIGRAVITY"
    assert model_config.DEFAULT_MODEL == "gemini-4-hydrogen-medium"
    assert model_config.client_type_for_model(None) == "ANTIGRAVITY"
    assert model_config.client_type_for_model("gemini-4-hydrogen-low") == "ANTIGRAVITY"
    assert model_config.client_type_for_model("neon") == "GEMINI-WEB"
    assert model_config.client_type_for_model("hydrogen") == "GEMINI-WEB"
    assert model_config.client_type_for_model("gpt-6.2-sol") == "CODEX"
    assert ANTIGRAVITY_DEFAULT_MODEL == "gemini-4-hydrogen-medium"
    assert BACKUP_MODELS["ANTIGRAVITY"]["gemini-4-hydrogen-medium"] == "gemini-4-hydrogen-low"
    assert "gemini-4-hydrogen-low" not in BACKUP_MODELS["ANTIGRAVITY"]

    dummy = object.__new__(Agent)
    assert dummy._build_thinking_config("gemini-4-hydrogen-low")["thinkingLevel"] == "LOW"
    assert dummy._build_thinking_config("gemini-4-hydrogen-medium")["thinkingLevel"] == "MEDIUM"
    assert dummy._build_thinking_config("gemini-4-hydrogen-high")["thinkingBudget"] == 16000


def test_empty_creds_cold_fallback_vs_strict_error(monkeypatch, tmp_path):
    monkeypatch.setenv("O5_CREDS_DIR", str(tmp_path / "empty_creds"))
    empty_agent_dir = tmp_path / "bundled_missing"
    monkeypatch.setattr("ai._resolve_creds_dirs", lambda folder: [tmp_path / "empty_creds" / folder, empty_agent_dir])

    # Default (fallback_to_web=True) promotes cleanly to GEMINI-WEB without crashing
    warnings: list[str] = []
    agent = Agent(client_type="ANTIGRAVITY", model="gemini-4-hydrogen-medium")
    assert agent.client_type == "GEMINI-WEB"
    assert agent.model == "auto"
    assert agent._fallback_origin_client_type == "ANTIGRAVITY"
    assert agent._fallback_origin_model == "gemini-4-hydrogen-medium"

    # Explicit fallback_to_web=False keeps strict ValueError
    with pytest.raises(ValueError, match="No valid credentials found"):
        Agent(client_type="ANTIGRAVITY", fallback_to_web=False)
    assert warnings == []


def test_google_credentials_quarantine_and_401_rotation(monkeypatch, tmp_path):
    creds_root = tmp_path / "creds"
    _write_antigravity_cred(creds_root / "antigravity", "a_dead", "tok0")
    _write_antigravity_cred(creds_root / "antigravity", "b_good", "tok1")
    monkeypatch.setattr("ai._resolve_creds_dirs", lambda folder: [creds_root / folder])

    agent = Agent(client_type="ANTIGRAVITY", model="gemini-4-hydrogen-medium", fallback_to_web=False)
    assert len(agent.credential_pool) == 2
    assert isinstance(agent.credential_pool[0], Credentials)

    # Refresh attempts fail on dead credential, keeping token empty/invalid
    def fake_ensure(cred):
        return cred

    monkeypatch.setattr(agent, "_ensure_active_token", fake_ensure)

    seen: list[tuple[str, str]] = []

    def handler(url, headers, payload):
        seen.append((headers.get("Authorization", ""), payload.get("model", "")))
        if headers.get("Authorization") == "Bearer tok0":
            return _FakeResp(401, "revoked")
        return _FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "recovered via b_good"}]}}]})

    resp = asyncio.run(agent._generate(_FakeSession(handler), 0, "hello", agent.credential_pool[0]))
    assert resp.ok and resp.text == "recovered via b_good"
    assert ("Bearer tok0", "gemini-4-hydrogen-medium") in seen
    assert ("Bearer tok1", "gemini-4-hydrogen-medium") in seen
    # Dead 401 cred was cleanly quarantined (no Credentials.expired AttributeError)
    assert len(agent.credential_pool) == 1
    assert agent.credential_pool[0].account_name == "b_good"


def test_blocking_failover_and_cooldown_propagation(monkeypatch, tmp_path):
    creds_root = tmp_path / "creds"
    _write_antigravity_cred(creds_root / "antigravity", "acct1", "tok1")
    _write_antigravity_cred(creds_root / "antigravity", "acct2", "tok2")
    monkeypatch.setattr("ai._resolve_creds_dirs", lambda folder: [creds_root / folder])

    tried_models: list[tuple[str, str]] = []

    def always_exhausted(session_self, url, headers=None, json=None):
        tried_models.append((json.get("project", ""), json.get("model", "")))
        return _FakeResp(429, '{"error": {"status": "RESOURCE_EXHAUSTED"}}')

    import aiohttp
    monkeypatch.setattr(aiohttp.ClientSession, "post", lambda self, url, headers=None, json=None: always_exhausted(self, url, headers, json))

    web_calls: list[dict] = []

    def fake_web_blocking(ag, *, prompt, files, state, trace, prior_turns=None, is_tool_followup=False):
        web_calls.append({
            "prompt": prompt,
            "files": files,
            "prior_turns": prior_turns,
            "is_tool_followup": is_tool_followup,
            "state": state,
        })
        state.conv_id = "c_web_1"
        r = Response(text="hello from gemini web")
        r._agent = ag
        r._trace = trace
        r._web_state = state
        return r

    monkeypatch.setattr(_gw, "execute_blocking_core", fake_web_blocking)
    monkeypatch.setattr(_gw, "_notify_runtime_issues", lambda *a, **k: None)

    agent = Agent(client_type="ANTIGRAVITY", model="gemini-4-hydrogen-medium")
    warnings: list[str] = []
    agent.on_warning = warnings.append

    sess = agent.session()
    r1 = sess.chat("First message")
    assert r1.ok and r1.text == "hello from gemini web"
    # Tried both medium and low across Antigravity before falling back
    assert any(m == "gemini-4-hydrogen-medium" for _, m in tried_models)
    assert any(m == "gemini-4-hydrogen-low" for _, m in tried_models)
    assert len(web_calls) == 1
    assert agent.client_type == "GEMINI-WEB"
    assert sess._web_state is not None and sess._web_state.conv_id == "c_web_1"
    # Only ONE model turn appended to session.history (no double-recording)
    assert [m["role"] for m in sess.history] == ["user", "model"]
    assert any("switched this session to Gemini Web" in w for w in warnings)

    # Downstream new Agent for the same creds_dir respects cooldown immediately
    tried_before = len(tried_models)
    downstream = Agent(client_type="ANTIGRAVITY", model="gemini-4-hydrogen-medium")
    assert downstream.client_type == "GEMINI-WEB"
    assert len(tried_models) == tried_before


def test_streaming_tool_loop_failover_preserves_trace_and_inline_data(monkeypatch, tmp_path):
    creds_root = tmp_path / "creds"
    _write_antigravity_cred(creds_root / "antigravity", "acct1", "tok1")
    monkeypatch.setattr("ai._resolve_creds_dirs", lambda folder: [creds_root / folder])

    import aiohttp
    monkeypatch.setattr(
        aiohttp.ClientSession,
        "post",
        lambda self, url, headers=None, json=None: _FakeResp(503, "service unavailable"),
    )

    sample_img = tmp_path / "img.png"
    sample_img.write_bytes(b"\x89PNG\r\n\x1a\n")

    captured_web_turns: list[dict] = []

    def fake_stream_chunks(ag, *, prompt, files, state, trace, prior_turns=None, is_tool_followup=False, on_meta=None):
        captured_web_turns.append({
            "prompt": prompt,
            "files": files,
            "prior_turns": prior_turns,
            "is_tool_followup": is_tool_followup,
        })
        state.conv_id = "c_stream_1"
        if on_meta:
            on_meta({"conv": "c_stream_1", "badge": "4 Hydrogen"})
        if not is_tool_followup:
            from ai import ToolCall
            yield StreamChunk(tool_call=ToolCall(name="ping_tool", args={"v": 7}))
            yield StreamChunk(finish_reason="STOP")
        else:
            yield StreamChunk(text="Final answer using image & ping output")
            yield StreamChunk(finish_reason="STOP")

    monkeypatch.setattr(_gw, "stream_web_chunks", fake_stream_chunks)
    monkeypatch.setattr(_gw, "_notify_runtime_issues", lambda *a, **k: None)

    agent = Agent(client_type="ANTIGRAVITY", model="gemini-4-hydrogen-medium")

    def ping_tool(v: int) -> dict:
        """Echo v."""
        return {"pong": v}

    agent.tools.add(ping_tool)

    sr1 = agent.ask("Inspect image and ping", files=[str(sample_img)], stream=True)
    list(sr1)
    assert sr1.has_tool_calls and sr1.tool_calls[0].name == "ping_tool"
    assert sr1._web_state is not None and sr1._web_state.conv_id == "c_stream_1"
    assert agent.client_type == "GEMINI-WEB"
    # Inline data from original Antigravity trace was extracted and passed to Gemini Web
    assert len(captured_web_turns) == 1
    assert any(isinstance(f, dict) and "inlineData" in f for f in (captured_web_turns[0]["files"] or []))
    assert [m["role"] for m in sr1._trace] == ["user", "model"]

    results = agent.tools.run_all(sr1.tool_calls)
    sr2 = agent.tools.respond(results, context=sr1)
    list(sr2)
    assert sr2.ok and sr2.text == "Final answer using image & ping output"
    assert [m["role"] for m in sr2._trace] == ["user", "model", "user", "model"]
