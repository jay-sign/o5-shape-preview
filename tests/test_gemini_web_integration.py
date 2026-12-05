"""Regression tests for GEMINI-WEB transport, workflow continuations, tool JSON suppression, and model wiring."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from pydantic import BaseModel

import ai
from ai import Agent, StreamChunk
import ai.gemini_web as gw
from ai.auth.gemini_web_auth import GeminiWebCredential
from project import Project
from server import _user_message
from shape.environment import Environment
from workflows._kit_agent import kit_agent_tool
from workflows.base import WorkflowContext
from workflows.experiment_simulation import ExperimentSimulationWorkflow
from workflows.main_agent import MainAgent
from world import World


def _wrb_frame(payload: list) -> bytes:
    encoded = json.dumps(payload, separators=(",", ":"))
    line = json.dumps([["wrb.fr", None, encoded]], separators=(",", ":"))
    return (line + "\n").encode("utf-8")


def _make_fake_http_resp(status_code: int = 200, frames: list[bytes] | None = None, body: str = ""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = body
    chunks = list(frames or [])

    def _iter_content(chunk_size=8192):
        for c in chunks:
            yield c

    resp.iter_content = _iter_content
    resp.close = MagicMock()
    return resp


def test_extract_tool_calls_prefers_explicit_envelope_and_strips_fenced():
    prose_with_example_and_call = (
        'For reference, a single call looks like {"name": "read_file", "args": {"path": "ex.txt"}}.\n\n'
        '```json\n'
        '{"tool_calls": [{"name": "write_file", "args": {"path": "out.txt", "content": "ok"}}]}\n'
        '```'
    )
    calls, span = gw._extract_tool_calls_with_span(
        prose_with_example_and_call,
        allowed_names={"read_file", "write_file"},
    )
    assert len(calls) == 1
    assert calls[0].name == "write_file"
    assert calls[0].args == {"path": "out.txt", "content": "ok"}
    stripped = gw._strip_tool_call_span(prose_with_example_and_call, span)
    assert '"tool_calls"' not in stripped
    assert "For reference" in stripped


def test_stream_raw_sync_suppresses_tool_json_and_preserves_prose(monkeypatch):
    def ping(x: int):
        return {"ok": x}

    agent = Agent(model="auto", client_type="GEMINI-WEB")
    agent.tools.add(ping)
    state = gw.WebSessionState(GeminiWebCredential(at_token="tok0", f_sid="123"))
    state.bootstrapped = True

    c1 = [None, ["c_1", "r_1"], None, None, [["rc_1", ["Let me ping first.\n\n"]]]]
    c2 = [None, ["c_1", "r_1"], None, None, [["rc_1", ['Let me ping first.\n\n{"tool_calls": [{"name": "ping", "args": {"x": 7}}]}']]]]
    fake_resp = _make_fake_http_resp(200, [_wrb_frame(c1), _wrb_frame(c2)])
    monkeypatch.setattr(state.http, "post", lambda *a, **k: fake_resp)

    chunks = [chunk for chunk, _ in gw._stream_raw_sync(agent, "hello", state)]
    streamed_text = "".join(c.text or "" for c in chunks)
    tool_calls = [c.tool_call for c in chunks if c.tool_call]

    assert "Let me ping first." in streamed_text
    assert '"tool_calls"' not in streamed_text
    assert len(tool_calls) == 1
    assert tool_calls[0].name == "ping"
    assert tool_calls[0].args == {"x": 7}


def test_stream_raw_sync_flushes_non_tool_json_and_rebootstraps_on_403(monkeypatch):
    def noop():
        return "ok"

    agent = Agent(model="auto", client_type="GEMINI-WEB")
    agent.tools.add(noop)
    state = gw.WebSessionState(GeminiWebCredential(at_token="stale", f_sid="1"))
    state.bootstrapped = True

    boot_calls = []

    def fake_bootstrap(http, cred, timeout=(10.0, 20.0)):
        boot_calls.append(True)
        cred.at_token = "fresh_tok"
        return {"SNlM0e": "fresh_tok"}

    monkeypatch.setattr(gw, "bootstrap_session", fake_bootstrap)

    post_calls = {"n": 0}

    def fake_post(*args, **kwargs):
        post_calls["n"] += 1
        if post_calls["n"] == 1:
            return _make_fake_http_resp(403, body="Forbidden")
        final_json = '{"approved": true, "summary": "Everything checks out."}'
        return _make_fake_http_resp(200, [_wrb_frame([None, None, None, None, [["rc_1", [final_json]]]])])

    monkeypatch.setattr(state.http, "post", fake_post)

    chunks = [chunk for chunk, _ in gw._stream_raw_sync(agent, "review", state)]
    assert len(boot_calls) == 1
    assert state.cred.at_token == "fresh_tok"
    assert "".join(c.text or "" for c in chunks) == '{"approved": true, "summary": "Everything checks out."}'
    assert not [c for c in chunks if c.tool_call]


def test_execute_stream_retries_transient_error_after_thought(monkeypatch):
    agent = Agent(model="auto", client_type="GEMINI-WEB")
    state = gw.WebSessionState()
    calls = {"n": 0}

    def fake_stream_raw(_agent, eff, _state, files=None):
        calls["n"] += 1
        if calls["n"] == 1:
            yield StreamChunk(thought="Checking...", thought_topic="Plan"), {}
            yield StreamChunk(text=gw._TRANSIENT_ERROR_MESSAGES[0]), {}
            yield StreamChunk(finish_reason="STOP"), {}
        else:
            yield StreamChunk(text="Recovered answer"), {}
            yield StreamChunk(finish_reason="STOP"), {}

    monkeypatch.setattr(gw, "_stream_raw", fake_stream_raw)
    sr = gw.execute_stream(agent, prompt="hi", files=None, state=state, trace=[{"role": "user", "parts": [{"text": "hi"}]}])
    collected = list(sr)
    assert calls["n"] == 2
    assert any(c.thought_topic == "Plan" for c in collected)
    assert sr.text == "Recovered answer"


def test_generate_image_clears_parent_response_format(monkeypatch):
    class Out(BaseModel):
        value: int

    agent = Agent(model="auto", client_type="GEMINI-WEB", response_format=Out)
    seen = {}

    class DummyResp:
        ok = True
        image_urls = []
        banner = "Sign in to generate images"
        text = ""

    def fake_ask(self, prompt, files=None):
        seen["response_format"] = self.response_format
        seen["prompt"] = gw.format_effective_prompt(self, prompt, is_new_conv=True)
        return DummyResp()

    monkeypatch.setattr(Agent, "ask", fake_ask)
    res = gw.generate_image(agent, "draw a rocket")
    assert seen["response_format"] is None
    assert "OUTPUT FORMAT REQUIREMENT" not in seen["prompt"]
    assert res.error


def test_execute_blocking_single_turn_refusal_retry_no_duplicate(monkeypatch):
    def read_file(p: str):
        return "ok"

    agent = Agent(model="auto", client_type="GEMINI-WEB")
    agent.tools.add(read_file)
    state = gw.WebSessionState()
    prompts_seen = []

    def fake_consume(_agent, eff, files, _state, trace):
        prompts_seen.append(eff)
        if len(prompts_seen) == 1:
            return ai.Response(text="I don't have access to local files.")
        return ai.Response(text='{"tool_calls": [{"name": "read_file", "args": {"p": "x"}}]}')

    monkeypatch.setattr(gw, "consume_to_response", fake_consume)
    trace = [{"role": "user", "parts": [{"text": "read x"}]}]
    gw.execute_blocking(agent, prompt="read x", files=None, state=state, trace=trace)
    assert len(prompts_seen) == 2
    assert "[CONVERSATION HISTORY SO FAR]" not in prompts_seen[1]


def test_main_agent_and_simulation_use_toolkit_respond_under_gemini_web(tmp_path, monkeypatch):
    project = Project(tmp_path)
    (project.dir / "design.md").write_text("# Design\n", encoding="utf-8")

    # 1. MainAgent tool call + steering follow-up
    ma = MainAgent(project=project, model="hydrogen")
    assert ma.agent.model == "hydrogen"
    assert ma.ctx.model == "hydrogen"

    dispatch_calls = []

    def fake_execute_stream(_agent, prompt, files, state, trace, prior_turns=None, is_tool_followup=False, on_done=None):
        def _gen():
            yield StreamChunk(text="Working on it.")
            yield StreamChunk(tool_call=ai.ToolCall(name="calc", args={"expression": "6 * 7"}, id="c1"))
            yield StreamChunk(finish_reason="STOP")
        return ai.StreamingResponse(_gen(), agent=_agent, trace=trace, web_state=state)

    def fake_dispatch_continuation(agent, prompt, files, trace, state, stream, is_tool_followup=True, on_done=None):
        dispatch_calls.append({"prompt": prompt, "files": files, "is_tool_followup": is_tool_followup})
        def _gen():
            yield StreamChunk(text="The answer is 42.")
            yield StreamChunk(finish_reason="STOP")
        return ai.StreamingResponse(_gen(), agent=agent, trace=trace, web_state=state)

    monkeypatch.setattr(gw, "execute_stream", fake_execute_stream)
    monkeypatch.setattr(gw, "dispatch_continuation", fake_dispatch_continuation)

    steer_file = tmp_path / "note.txt"
    steer_file.write_text("steer", encoding="utf-8")
    drained = {"n": 0}
    def drain():
        drained["n"] += 1
        if drained["n"] == 1:
            return [{"message": "Double check units", "files": [str(steer_file)]}]
        return []
    ma.ctx.guidance_drainer = drain

    rep_text = []
    class Rep:
        def thought(self, t): pass
        def text(self, t): rep_text.append(t)
        def text_done(self): pass
        def stream_error(self, e): raise AssertionError(e)
        def tool_started(self, *a, **k): pass
        def tool_finished(self, *a, **k): pass
        def user_guidance(self, *a, **k): pass
        def warning(self, w): pass
    ma.reporter = Rep()

    reply = ma.chat("compute 6 * 7")
    assert reply == "The answer is 42."
    assert len(dispatch_calls) == 1
    assert "42" in dispatch_calls[0]["prompt"]
    assert "Double check units" in dispatch_calls[0]["prompt"]
    assert dispatch_calls[0]["files"] == [str(steer_file)]
    assert ma.agent.history[-1]["parts"][-1] == {"inlineFilePath": str(steer_file)} or any(
        {"inlineFilePath": str(steer_file)} in turn.get("parts", []) for turn in ma.agent.history
    )

    # 2. ExperimentSimulationWorkflow steering-only continuation uses respond()
    sim = ExperimentSimulationWorkflow()
    sim_agent = Agent(model="auto", client_type="GEMINI-WEB")
    sim_dispatch = []

    def fake_ask(prompt, files=None, stream=True):
        trace = [{"role": "user", "parts": [{"text": prompt}]}]
        ws = gw.new_web_state(sim_agent)
        def _gen():
            yield StreamChunk(text="Draft done.")
            yield StreamChunk(finish_reason="STOP")
        return ai.StreamingResponse(_gen(), agent=sim_agent, trace=trace, web_state=ws)

    def fake_sim_dispatch(agent, prompt, files, trace, state, stream, is_tool_followup=True, on_done=None):
        sim_dispatch.append({"prompt": prompt, "files": files, "is_tool_followup": is_tool_followup})
        def _gen():
            yield StreamChunk(text="Revised per guidance.")
            yield StreamChunk(finish_reason="STOP")
        return ai.StreamingResponse(_gen(), agent=agent, trace=trace, web_state=state)

    monkeypatch.setattr(sim_agent, "ask", fake_ask)
    monkeypatch.setattr(gw, "dispatch_continuation", fake_sim_dispatch)

    sim_steer = {"n": 0}
    def sim_drain():
        sim_steer["n"] += 1
        return [{"message": "Make it shorter", "files": [str(steer_file)]}] if sim_steer["n"] == 1 else []

    ctx = WorkflowContext(project=project, reporter=Rep(), guidance_drainer=sim_drain, model="neon")
    out = sim._execute_agent_loop(sim_agent, "run", ctx=ctx)
    assert out.text == "Revised per guidance."
    assert len(sim_dispatch) == 1
    assert sim_dispatch[0]["is_tool_followup"] is False
    assert "Make it shorter" in sim_dispatch[0]["prompt"]
    assert sim_dispatch[0]["files"] == [str(steer_file)]


def test_agent_session_multi_round_sync_and_model_forwarding(tmp_path, monkeypatch):
    def echo(v: int):
        return {"echo": v}

    # AgentSession._session_sync fires across respond() continuations
    agent = Agent(model="carbon", client_type="GEMINI-WEB")
    agent.tools.add(echo)
    session = agent.session()

    monkeypatch.setattr(gw, "execute_stream", lambda a, prompt, files, state, trace, prior_turns=None, is_tool_followup=False, on_done=None: (
        state.__setattr__("conv_id", "c_99") or ai.StreamingResponse(
            iter([StreamChunk(tool_call=ai.ToolCall(name="echo", args={"v": 1}, id="c1")), StreamChunk(finish_reason="STOP")]),
            on_complete=lambda sr: (gw.record_model_turn(trace, sr), on_done(sr) if on_done else None),
            agent=a,
            trace=trace,
            web_state=state,
        )
    ))

    def fake_stream_cont(_agent, eff, _state, files=None):
        yield StreamChunk(text="final ok"), {}
        yield StreamChunk(finish_reason="STOP"), {}

    monkeypatch.setattr(gw, "_stream_raw", fake_stream_cont)

    s1 = session.chat("start", stream=True)
    list(s1)
    assert session._web_state.synced_history_len == len(session.history)

    res = agent.tools.run_all(s1.tool_calls)
    s2 = agent.tools.respond(res, context=s1)
    list(s2)
    assert session._web_state.synced_history_len == len(session.history)
    assert not session._history_needs_replay()

    # World -> MainAgent / Environment / _kit_agent model forwarding + on_warning propagation
    world = World(tmp_path, model="neon", reporter=SimpleNamespace(warning=lambda m: None))
    assert world.model == "neon"
    assert world.agent.model == "neon"
    assert world._workflow_context().model == "neon"

    env = Environment(tmp_path, model="carbon", reporter=SimpleNamespace(warning=lambda m: None, bind=lambda e: None))
    assert env.agent.model == "carbon"

    seen_warnings = []
    warn_agent = Agent(model="auto", client_type="GEMINI-WEB")
    warn_agent.on_warning = seen_warnings.append
    gw._notify_runtime_issues(
        warn_agent,
        gw.WebSessionState(),
        badge="3.5 Flash-Lite",
        banner=None,
        ok=True,
        has_tool_calls=False,
        text="ok",
    )
    assert len(seen_warnings) == 1
    assert "3.5 Flash-Lite" in seen_warnings[0]

    # _kit_agent propagates ctx.model onto custom _make_agent()
    class DummyWf:
        id = "dummy"
        tool_name = "dummy_tool"
        title = "Dummy"
        description = "Desc"
        kit = "robot"
        def as_tool(self, ctx):
            def dummy_tool():
                return json.dumps({"success": True, "summary": "ok"})
            return dummy_tool

    captured_agent = {}
    class FakeCallableAgent:
        model = "auto"
        on_warning = None
        def __call__(self, prompt_name):
            a = Agent(model=self.model, client_type="GEMINI-WEB")
            a.on_warning = self.on_warning
            captured_agent["agent"] = a
            return a

    import workflows._kit_agent as ka
    monkeypatch.setattr(ka, "_make_agent", lambda: FakeCallableAgent())

    def _run_dummy_sim(self, ag, msg, ctx=None):
        ag.tools.run(ai.ToolCall(name="dummy_tool", args={}, id="d1"))
        return SimpleNamespace(text="ok")

    monkeypatch.setattr(ExperimentSimulationWorkflow, "_execute_agent_loop", _run_dummy_sim)
    wctx = WorkflowContext(project=tmp_path, reporter=SimpleNamespace(warning=lambda m: None), model="carbon")
    out_json = kit_agent_tool(DummyWf(), wctx)("brief")
    assert json.loads(out_json)["success"] is True
    assert captured_agent["agent"].model == "carbon"

    # _user_message preserves plain sign-in text and omits non-existent UI settings
    msg = _user_message("No valid credentials found in /opt/app/creds")
    assert "not signed in" in msg and "/opt" not in msg
    assert "sign-in (account) settings" not in msg
    assert "gemini_web_auth" in _user_message("signed-out sessions cannot run Imagen")
