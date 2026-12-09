"""Phase 1 audit tests: prompt-tool schema alignment, ContextManager compaction, and AI runtime behavior."""
from __future__ import annotations

import asyncio
import importlib
import inspect
import os
from pathlib import Path

from ai import Agent, Response, StreamingResponse, ToolCall, ToolResponse, CodexCredential
from ai.context import ContextManager
from tools import (
    api_tools,
    experiment_design_tools,
    qa_tools,
    search_tools,
    vision_tools,
    web_tools,
)
from tools.worker_toolset import (
    agent_artifact_tools,
    agent_command_tools,
    agent_edit_tools,
    agent_file_tools,
    reviewer_extra_tools,
)
from workflows.base import make_ask_user_tool

ROOT = Path(__file__).resolve().parent.parent


def _names(collection) -> set[str]:
    return {fn.__name__ for fn, _ in collection._tools}


def test_prompts_match_runtime_tools_and_signatures():
    worker_md = (ROOT / "prompts" / "worker.md").read_text(encoding="utf-8")
    assert 'read_file("docs/API_CHEATSHEET.md")' not in worker_md
    assert 'read_file_chunk("docs/API_CHEATSHEET.md")' in worker_md
    assert "(set MUJOCO_GL=egl)" not in worker_md
    assert "Windows/macOS" in worker_md

    worker_tools = (
        _names(api_tools)
        | _names(agent_file_tools)
        | _names(agent_edit_tools)
        | _names(search_tools)
        | _names(agent_command_tools)
        | _names(vision_tools)
        | _names(agent_artifact_tools)
    )
    assert "read_file_chunk" in worker_tools
    assert "read_file" not in worker_tools

    reviewer_tools = _names(search_tools) | _names(vision_tools) | _names(qa_tools) | _names(reviewer_extra_tools)
    assert {"inspect_image", "check_numbers", "check_file_numbers", "sample_video_frames"} <= reviewer_tools

    designer_tools = (
        _names(api_tools)
        | _names(agent_file_tools)
        | _names(agent_edit_tools)
        | _names(search_tools)
        | _names(web_tools)
        | _names(vision_tools)
        | _names(experiment_design_tools)
        | {"ask_user"}
    )
    assert "validate_experiment_design" in designer_tools

    coder_txt = (ROOT / "prompts" / "coder.txt").read_text(encoding="utf-8")
    reviewer_txt = (ROOT / "prompts" / "reviewer.txt").read_text(encoding="utf-8")
    designer_txt = (ROOT / "prompts" / "designer.txt").read_text(encoding="utf-8")
    for text in (coder_txt, reviewer_txt):
        assert ".venv\\Scripts\\python.exe" not in text
        assert ", timeout=" not in text
        assert 'run_command(["python", "scene.py"], timeout_s=300)' in text
    for text in (coder_txt, reviewer_txt, designer_txt):
        assert ".agent/scratch/" not in text
    assert 'export `scene.blend`' in coder_txt


def test_make_ask_user_tool_exposes_clean_schema_only():
    called = []

    def fake_ask(question, *, options=None, default="", is_heavy=False, remember=True, msg_type="ask"):
        called.append((question, options, default, is_heavy, remember, msg_type))
        return "Option A"

    tool = make_ask_user_tool(fake_ask)
    sig = inspect.signature(tool)
    assert list(sig.parameters) == ["question", "options", "default"]

    out = tool("Pick one?", ["Option A", "Option B"])
    assert "Option A" in out
    assert called == [("Pick one?", ["Option A", "Option B"], "Option A", False, True, "ask")]

    fallback = tool("Pick?", ["OnlyOne"])
    assert "Pick the most reasonable option yourself" in fallback


def test_context_manager_alternation_fallback_budget_and_in_place_compaction():
    cm = ContextManager()
    cm.history.max_tokens = 200
    cm.history.keep_recent = 2

    history = [
        {"role": "user", "parts": [{"text": "step 1 " + "a" * 300}]},
        {"role": "model", "parts": [{"text": "reply 1 " + "b" * 300}]},
        {"role": "user", "parts": [{"text": "step 2 " + "c" * 300}]},
        {"role": "model", "parts": [{"text": "reply 2 " + "d" * 300}]},
        {"role": "user", "parts": [{"text": "recent user question"}]},
        {"role": "model", "parts": [{"text": "recent model answer"}]},
    ]
    compacted = cm.compress_history(history, agent=None, keep_recent=2)
    # Never emits two consecutive user turns when recent starts with user
    roles = [m["role"] for m in compacted]
    assert all(r1 != r2 for r1, r2 in zip(roles, roles[1:]))

    huge_older = [{"role": "user", "parts": [{"text": f"msg {i} " + "x" * 200}]} for i in range(20)]
    fb = cm._fallback_history(huge_older)
    assert len(fb) <= max(4_000, cm.history.max_tokens * 2) + 200

    # ToolKit.respond compacts long trace in place & resets GEMINI-WEB state cleanly
    agent = Agent(client_type="GEMINI-WEB")
    agent.context.history.max_tokens = 100
    agent.context.history.keep_recent = 2

    class _DummyState:
        def __init__(self):
            self.conv_id = "conv-123"
            self.reset_calls = 0

        def reset_conversation(self):
            self.conv_id = None
            self.reset_calls += 1

    state = _DummyState()
    trace = [
        {"role": "user", "parts": [{"text": "initial " + "y" * 500}]},
        {"role": "model", "parts": [{"text": "thinking " + "z" * 500}]},
        {"role": "user", "parts": [{"text": "next step"}]},
        {"role": "model", "parts": [{"functionCall": {"name": "ping", "args": {}}}]},
    ]
    ctx_resp = Response(tool_calls=[ToolCall(name="ping", args={})])
    ctx_resp._agent = agent
    ctx_resp._trace = trace
    ctx_resp._web_state = state

    import ai as ai_mod
    captured = {}

    def fake_dispatch(ag, prompt, files, trace, state, stream, is_tool_followup=True, on_done=None):
        captured["trace_len"] = len(trace)
        captured["reset_calls"] = state.reset_calls
        return Response(text="ok")

    orig_dispatch = ai_mod._gw.dispatch_continuation
    ai_mod._gw.dispatch_continuation = fake_dispatch
    try:
        out = agent.tools.respond([ToolResponse(output={"ok": True})._with_name("ping")], context=ctx_resp)
        assert out.text == "ok"
        assert captured["reset_calls"] == 1
        assert captured["trace_len"] < 5
    finally:
        ai_mod._gw.dispatch_continuation = orig_dispatch


class _FakeResp:
    def __init__(self, status: int, body: bytes | str | dict):
        import json as _json
        self.status = status
        if isinstance(body, (dict, list)):
            body = _json.dumps(body)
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
        import json
        return json.loads(self._body.decode("utf-8"))


class _FakeSession:
    def __init__(self, handler):
        self._handler = handler

    def post(self, url, headers=None, json=None):
        return self._handler(url, headers or {}, json or {})


def test_codex_single_cred_401_retry_and_stream_errors(monkeypatch, tmp_path):
    agent = object.__new__(Agent)
    agent.client_type = "CODEX"
    agent.model = "gpt-6.2-sol"
    agent.backup_model = None
    agent.system_prompt = "sys"
    agent.response_format = None
    agent.codex_reasoning_effort = "medium"
    agent._active_session_id = "sess-1"
    agent._current_cred_index = 0
    agent._using_backup_model = False
    agent._cred_lock = __import__("threading").Lock()
    agent.tools = Agent().tools

    cred = CodexCredential("old-tok", "ref-tok", email="one@example.com")
    agent.credential_pool = [cred]
    agent.credentials = cred

    seen_auth = []

    def fake_refresh(c):
        c.access_token = "new-tok"
        c.token = "new-tok"
        c.expired = False
        return c

    agent._refresh_codex_token = fake_refresh

    def handler(url, headers, payload):
        seen_auth.append(headers.get("Authorization"))
        if len(seen_auth) == 1:
            return _FakeResp(401, "expired")
        sse = (
            'data: {"type": "response.output_text.delta", "delta": "hello"}\n'
            'data: {"type": "response.completed", "response": {"usage": {}, "output": []}}\n'
        )
        return _FakeResp(200, sse)

    resp = asyncio.run(agent._generate_codex(_FakeSession(handler), 0, "hi", cred))
    assert seen_auth == ["Bearer old-tok", "Bearer new-tok"]
    assert resp.ok and resp.text == "hello"

    # Stream HTTP 400 and response.failed must produce ok=False
    async def collect_stream(h):
        chunks = []
        async for ch in agent._generate_stream_codex(_FakeSession(h), "hi", cred):
            chunks.append(ch)
        return chunks

    err_chunks = asyncio.run(collect_stream(lambda u, h, p: _FakeResp(400, "bad req")))
    assert any(isinstance(c, dict) and c.get("type") == "error" for c in err_chunks)

    # Verify full _iterate_generator -> StreamingResponse path sets ok=False on Codex error
    from ai import StreamChunk

    async def run_iter():
        async def _mock_gen(sess, prompt, creds, files=None):
            for ch in err_chunks:
                yield ch
        agent._generate_stream = _mock_gen
        return [c async for c in agent._iterate_generator("hi")]

    stream_chunks = asyncio.run(run_iter())
    sr_fail = StreamingResponse(iter(stream_chunks))
    list(sr_fail)
    assert sr_fail.ok is False and "bad req" in (sr_fail.error or "")

    failed_sse = 'data: {"type": "response.failed", "response": {"error": {"message": "boom"}}}\n'
    fail_chunks = asyncio.run(collect_stream(lambda u, h, p: _FakeResp(200, failed_sse)))
    assert fail_chunks == [{"type": "error", "content": "boom"}]

    # CODEX generate_image must return clear ImageResponse error instead of calling Antigravity
    img_res = agent.generate_image("a cat")
    assert not img_res.ok and "CODEX" in (img_res.error or "")


def test_antigravity_batch_respects_assigned_creds_and_reset_restores_cred0():
    agent = object.__new__(Agent)
    agent.client_type = "ANTIGRAVITY"
    agent.model = "gemini-3-pro"
    agent.backup_model = None
    agent.system_prompt = "sys"
    agent.response_format = None
    agent.safety_settings = []
    agent._active_session_id = "sess-2"
    agent._current_cred_index = 1
    agent._using_backup_model = True
    agent._cred_lock = __import__("threading").Lock()
    agent._active_http_lock = __import__("threading").Lock()
    agent._active_http_responses = set()
    agent.CODE_ASSIST_API_VERSION = "v1internal"
    agent.BASE_URL = "https://example.invalid/v1internal"
    agent.tools = Agent().tools

    class _Cred:
        def __init__(self, name, tok, pid):
            self.account_name = name
            self.token = tok
            self.project_id = pid
            self.expired = False
            self.valid = True

    c0 = _Cred("acct0", "tok0", "proj0")
    c1 = _Cred("acct1", "tok1", "proj1")
    agent.credential_pool = [c0, c1]
    agent.credentials = c1
    agent._ensure_active_token = lambda c: c

    agent._reset_retry_state()
    assert agent._current_cred_index == 0
    assert agent._using_backup_model is False
    assert agent.credentials is c0

    seen_tokens = []

    def handler(url, headers, payload):
        seen_tokens.append((headers.get("Authorization"), payload.get("project")))
        return _FakeResp(200, {"candidates": [{"content": {"parts": [{"text": headers["Authorization"]}]}}]})

    async def run_two():
        return await asyncio.gather(
            agent._generate(_FakeSession(handler), 0, "p0", c0),
            agent._generate(_FakeSession(handler), 1, "p1", c1),
        )

    r0, r1 = asyncio.run(run_two())
    assert ("Bearer tok0", "proj0") in seen_tokens
    assert ("Bearer tok1", "proj1") in seen_tokens
    assert r0.text == "Bearer tok0"
    assert r1.text == "Bearer tok1"


def test_model_config_and_server_auth_message(monkeypatch):
    monkeypatch.setenv("O5_CLIENT_TYPE", "codex")
    import model_config
    importlib.reload(model_config)
    try:
        assert model_config.DEFAULT_CLIENT_TYPE == "CODEX"
    finally:
        monkeypatch.delenv("O5_CLIENT_TYPE", raising=False)
        importlib.reload(model_config)

    assert model_config.DEFAULT_CLIENT_TYPE == "ANTIGRAVITY"
    assert model_config.DEFAULT_MODEL == "gemini-4-hydrogen-medium"

    import server
    msg = server._user_message("No valid credentials found in ...")
    assert "Antigravity" in msg and "Gemini Web" in msg and ".credentials" not in msg
    assert not hasattr(server.Server, "_list_models")
    assert not hasattr(server.Server, "_local_ask")
