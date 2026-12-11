import json
import queue
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import server
from ai import ToolResponse
from project import Project
from project_store import ProjectStore
from shape.environment import Environment
from shape_tools import design as design_tools
from workflows.base import WorkflowContext
from workflows.experiment_simulation import ExperimentSimulationWorkflow
from workflows.main_agent import MainAgent
import workflows._world_service as world_service
import world as world_mod


class _DummyResponse:
    def __init__(self, *, tool_calls=None, text="", has_tool_calls=None):
        self.tool_calls = list(tool_calls or [])
        self.text = text
        self.has_tool_calls = bool(self.tool_calls) if has_tool_calls is None else bool(has_tool_calls)
        self._trace = []

    def __iter__(self):
        if self.text and not self.has_tool_calls:
            yield SimpleNamespace(thought_topic=None, text=self.text, finish_reason="stop", error=None)
        elif not self.has_tool_calls:
            yield SimpleNamespace(thought_topic=None, text="", finish_reason="stop", error=None)


def test_main_agent_skips_remaining_batch_tools_on_guidance(tmp_path):
    """When guidance arrives during tool #1 of a multi-tool batch, #2/#3 must be skipped immediately."""
    executed: list[str] = []
    finished_events: list[dict] = []
    guidance_events: list[tuple[str, list[str]]] = []
    respond_calls: list[dict] = []
    pending_queue: list[dict] = []

    class FakeReporter:
        def user_turn(self, prompt, files=None):
            pass

        def tool_started(self, cid, name, args):
            pass

        def tool_finished(self, cid, name, elapsed=0.0, result=None, error=None, skipped=False):
            finished_events.append({"cid": cid, "name": name, "skipped": skipped, "error": error})

        def user_guidance(self, msg, files=None):
            guidance_events.append((msg, list(files or [])))

        def thought(self, topic):
            pass

        def text(self, chunk):
            pass

        def text_done(self):
            pass

        def flush_text(self):
            pass

    class FakeTools:
        def run(self, tc):
            executed.append(tc.name)
            if tc.name == "first_tool":
                pending_queue.append({"message": "Stop and switch to metallic ball", "files": []})
            return ToolResponse(output={"ok": tc.name})._with_name(tc.name)

        def respond(self, results, *, context=None, extra_text=None, extra_files=None):
            respond_calls.append({
                "names": [getattr(r, "name", None) for r in results],
                "outputs": [getattr(r, "output", None) for r in results],
                "extra_text": extra_text,
                "extra_files": extra_files,
            })
            return _DummyResponse(text="Steered to metallic ball cleanly.")

    class FakeAgent:
        def __init__(self):
            self.history = []
            self.tools = FakeTools()

        def chat(self, prompt, files=None, stream=True):
            return _DummyResponse(tool_calls=[
                SimpleNamespace(name="first_tool", args={}),
                SimpleNamespace(name="second_tool", args={}),
                SimpleNamespace(name="third_tool", args={}),
            ])

        def repair_history(self):
            pass

    ma = MainAgent.__new__(MainAgent)
    ma.project = Project(tmp_path)
    ma.experiment = None
    ma._conv_dir = tmp_path
    ma.ask_user = None
    ma.reporter = FakeReporter()
    ma.ctx = WorkflowContext(
        project=ma.project,
        reporter=ma.reporter,
        guidance_drainer=lambda: (res := list(pending_queue), pending_queue.clear())[0],
        guidance_peek=lambda: len(pending_queue) > 0,
    )
    ma.agent = FakeAgent()

    reply = ma.chat("Run 3 tools")
    assert "metallic ball" in reply
    assert executed == ["first_tool"]
    assert [(e["name"], e["skipped"]) for e in finished_events] == [
        ("first_tool", False),
        ("second_tool", True),
        ("third_tool", True),
    ]
    assert guidance_events == [("Stop and switch to metallic ball", [])]
    assert len(respond_calls) == 1
    assert respond_calls[0]["names"] == ["first_tool", "second_tool", "third_tool"]
    assert respond_calls[0]["outputs"][1]["skipped"] is True
    assert respond_calls[0]["outputs"][2]["skipped"] is True
    assert "USER STEERING DIRECTIVE" in (respond_calls[0]["extra_text"] or "")

    conv = json.loads((tmp_path / "conversation.json").read_text(encoding="utf-8"))
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["messages"][1]["steering"] == ["Stop and switch to metallic ball"]


def test_experiment_simulation_skips_remaining_batch_tools_on_guidance(tmp_path):
    wf = ExperimentSimulationWorkflow()
    pending: list[dict] = []
    executed: list[str] = []
    finished: list[tuple[str, bool]] = []

    class FakeReporter:
        def bind(self, env):
            pass

        def tool_started(self, cid, name, args):
            pass

        def tool_finished(self, cid, name, elapsed=0.0, result=None, error=None, skipped=False):
            finished.append((name, skipped))

    class FakeTools:
        def run(self, tc):
            executed.append(tc.name)
            if tc.name == "t1":
                pending.append({"message": "Change gravity to 5", "files": []})
            return ToolResponse(output={"done": tc.name})._with_name(tc.name)

    ctx = WorkflowContext(
        project=Project(tmp_path),
        reporter=FakeReporter(),
        guidance_drainer=lambda: (res := list(pending), pending.clear())[0],
        guidance_peek=lambda: len(pending) > 0,
    )
    calls = [
        SimpleNamespace(name="t1", args={"x": 1}),
        SimpleNamespace(name="t2", args={"x": 2}),
    ]
    results = wf._run_tools(FakeTools(), calls, ctx)
    assert executed == ["t1"]
    assert len(results) == 2
    assert results[1].output["skipped"] is True
    assert finished == [("t1", False), ("t2", True)]


def test_environment_and_create_world_wire_steering_and_skip_batch(tmp_path, monkeypatch):
    captured = {}

    class SpyEnvironment(Environment):
        def __init__(self, *args, **kwargs):
            captured["guidance_drainer"] = kwargs.get("guidance_drainer")
            captured["guidance_peek"] = kwargs.get("guidance_peek")
            super().__init__(*args, **kwargs)

        def generate(self, prompt: str, fallback_on_error: bool = True):
            self.project.assets_dir.mkdir(parents=True, exist_ok=True)
            self.project.world_xml.write_text("<mujoco/>", encoding="utf-8")
            return self.project.world_xml

    monkeypatch.setattr("shape.environment.Environment", SpyEnvironment)
    pending = [{"message": "Add ramp", "files": []}]
    proj = Project(tmp_path)
    ctx = WorkflowContext(
        project=proj,
        guidance_drainer=lambda: (res := list(pending), pending.clear())[0],
        guidance_peek=lambda: len(pending) > 0,
    )
    res = world_service.create_world(ctx, prompt="Test world")
    assert res["success"] is True
    assert callable(captured["guidance_drainer"])
    assert callable(captured["guidance_peek"])

    # Also test Environment._drain_tools skipping remaining batch + post-text steering via extra_text
    executed: list[str] = []
    finished: list[tuple[str, bool]] = []
    guided: list[str] = []
    respond_payloads: list[dict] = []

    class FakeReporter:
        def bind(self, env):
            pass

        def tool_started(self, cid, name, args):
            pass

        def tool_finished(self, cid, name, elapsed=0.0, result=None, error=None, skipped=False):
            finished.append((name, skipped))

        def thought(self, t):
            pass

        def text(self, t):
            pass

        def text_done(self):
            pass

        def user_guidance(self, msg, files=None):
            guided.append(msg)

        def flush(self, force=False):
            pass

    ext_pending: list[dict] = []
    env = Environment(
        proj,
        reporter=FakeReporter(),
        guidance_drainer=lambda: (res := list(ext_pending), ext_pending.clear())[0],
        guidance_peek=lambda: len(ext_pending) > 0,
    )

    class FakeTools:
        def run(self, call):
            executed.append(call.name)
            ext_pending.append({"message": "Make walls blue", "files": []})
            return ToolResponse(output={"ok": True})._with_name(call.name)

        def respond(self, results, *, context=None, extra_text=None, extra_files=None):
            respond_payloads.append({
                "results_count": len(results),
                "extra_text": extra_text,
            })
            if len(respond_payloads) == 1:
                ext_pending.append({"message": "Also widen floor", "files": []})
                return _DummyResponse(text="Blue walls added.")
            return _DummyResponse(text="Widened floor too.")

    fake_agent = SimpleNamespace(tools=FakeTools())
    first_resp = _DummyResponse(tool_calls=[
        SimpleNamespace(name="paint", args={"a": 1}),
        SimpleNamespace(name="extra_step", args={"a": 2}),
    ])
    final_resp = env._drain_tools(fake_agent, first_resp, "Generate")
    assert final_resp.text == "Widened floor too."
    assert executed == ["paint"]
    assert finished == [("paint", False), ("extra_step", True)]
    assert guided == ["Make walls blue", "Also widen floor"]
    assert "Make walls blue" in (respond_payloads[0]["extra_text"] or "")
    assert respond_payloads[1]["results_count"] == 0
    assert "Also widen floor" in (respond_payloads[1]["extra_text"] or "")


def test_shape_tools_design_breaks_on_live_guidance(tmp_path):
    """_run_subagent_loop exits immediately once external guidance is pending."""
    rounds_run = {"count": 0}
    has_g = {"flag": False}

    class FakeTools:
        def run_all(self, calls):
            rounds_run["count"] += 1
            has_g["flag"] = True
            return [ToolResponse(output={"ok": True})._with_name(c.name) for c in calls]

        def respond(self, results, context=None):
            return _DummyResponse(tool_calls=[SimpleNamespace(name="step", args={})])

    fake_agent = SimpleNamespace(
        ask=lambda *a, **k: _DummyResponse(tool_calls=[SimpleNamespace(name="step", args={})]),
        tools=FakeTools(),
    )
    design_tools.bind(Project(tmp_path), verbose=False, has_guidance=lambda: has_g["flag"])
    try:
        design_tools._run_subagent_loop(fake_agent, "build scene", max_rounds=5)
    finally:
        design_tools.bind(Project(tmp_path), verbose=False, has_guidance=None)
    assert rounds_run["count"] == 1


def test_turn1_promotion_eager_conversation_migration_and_abort(tmp_path, monkeypatch):
    """Turn 1 promoted to exp_* mid-run migrates root/conversation.json before any crash."""
    srv = server.Server()
    srv.store = ProjectStore(tmp_path)
    srv.store.ensure_dirs()
    emitted: list[dict] = []
    monkeypatch.setattr(server, "emit", lambda p: emitted.append(dict(p)))

    def fake_chat_turn(self_ma, contextual_prompt, files, _render_stream, _run_tools, tools_used, reporter):
        exp = self_ma.project.experiment(prompt="Simulate a jumping robot")
        self_ma.ctx.experiment = exp
        self_ma.reporter.bind_experiment(exp)
        raise RuntimeError("Simulated crash right after binding experiment")

    monkeypatch.setattr(MainAgent, "_init_tools", lambda self_ma: None)
    monkeypatch.setattr(MainAgent, "chat", lambda self_ma, prompt, files=None: (
        self_ma.reporter.user_turn(prompt, files=files),
        self_ma.record_turn("user", prompt),
        fake_chat_turn(self_ma, prompt, files, None, None, [], self_ma.reporter),
    ))

    res = srv._build(701, {"prompt": "Simulate a jumping robot"})
    assert res["started"] is True
    srv.build_thread.join(timeout=4.0)

    slug = srv.store.list_summaries()[0]["slug"]
    proj_dir = srv.store.dir_for(slug)
    exp_dir = next((proj_dir / "experiments").iterdir())
    assert not (proj_dir / "conversation.json").is_file()
    exp_conv = json.loads((exp_dir / "conversation.json").read_text(encoding="utf-8"))
    assert len(exp_conv["messages"]) == 1
    assert exp_conv["messages"][0]["role"] == "user"
    assert exp_conv["messages"][0]["content"] == "Simulate a jumping robot"

    proj_json = srv.store.read(proj_dir, filename="project.json")
    assert proj_json["status"] == "ready"
    loaded = srv.store.load_experiment(slug, exp_dir.name)
    assert loaded["prompt"] == "Simulate a jumping robot"


def test_experiment_followup_preserves_resumed_duration_and_prompt(tmp_path, monkeypatch):
    """Follow-up in existing exp_* sets resumed=True, accumulates duration, and preserves chat.json prompt."""
    srv = server.Server()
    srv.store = ProjectStore(tmp_path)
    srv.store.ensure_dirs()
    proj = srv.store.create_project("Test Proj", prompt="Build ramp")
    slug = proj["slug"]
    pdir = Path(proj["path"])
    exp = Project(pdir).experiment("exp_01_ramp", prompt="Drop box down ramp")
    (exp.dir / "experiment.json").write_text(
        json.dumps({"id": "exp_01_ramp", "experiment_id": "exp_01_ramp", "prompt": "Drop box down ramp", "status": "complete", "duration": 100.0}),
        encoding="utf-8",
    )
    (exp.dir / "chat.json").write_text(
        json.dumps({"id": "exp_01_ramp", "experiment_id": "exp_01_ramp", "chat_id": "exp_01_ramp", "prompt": "Drop box down ramp", "status": "complete", "duration": 100.0}),
        encoding="utf-8",
    )

    emitted: list[dict] = []
    monkeypatch.setattr(server, "emit", lambda p: emitted.append(dict(p)))

    from tests.test_chat_continuity import _install_world_stub

    observed = {}

    def on_chat(w, prompt, files=None, experiment_id=None):
        observed["is_resumed"] = w.is_resumed
        observed["base_duration"] = w._base_duration
        w.reporter.user_turn(prompt)
        w.reporter.text("Follow-up answer.")
        w.reporter.text_done()
        w._active_experiment = w.project.experiment(experiment_id)
        return "Follow-up answer."

    _install_world_stub(monkeypatch, chat_fn=on_chat)

    res = srv._build(702, {
        "project": slug,
        "experiment_id": "exp_01_ramp",
        "prompt": "Why did it bounce?",
    })
    assert res["started"] is True
    srv.build_thread.join(timeout=4.0)

    assert observed["is_resumed"] is True
    assert observed["base_duration"] == pytest.approx(100.0)
    started_evt = next(e["data"] for e in emitted if e.get("event") == "build_started")
    assert started_evt["resumed"] is True
    assert started_evt["experiment_prompt"] == "Drop box down ramp"

    chat_meta = json.loads((exp.dir / "chat.json").read_text(encoding="utf-8"))
    assert chat_meta["prompt"] == "Drop box down ramp"
    assert chat_meta["id"] == "exp_01_ramp"
    assert chat_meta["duration"] >= 100.0


def test_server_emits_guidance_unconsumed_on_exit(tmp_path, monkeypatch):
    """If guidance arrives and run ends before draining, guidance_unconsumed fires."""
    srv = server.Server()
    srv.store = ProjectStore(tmp_path)
    srv.store.ensure_dirs()
    emitted: list[dict] = []
    monkeypatch.setattr(server, "emit", lambda p: emitted.append(dict(p)))

    from tests.test_chat_continuity import _install_world_stub

    def attach_drain(w):
        def _drain():
            with w._guidance_lock:
                items = list(w._pending_guidance)
                w._pending_guidance.clear()
            return items
        w._drain_pending_guidance = _drain

    def on_chat(w, prompt, files=None, experiment_id=None):
        w.inject_guidance("Missed at end")
        return "Done"

    _install_world_stub(monkeypatch, init_hook=attach_drain, chat_fn=on_chat)
    res = srv._build(703, {"prompt": "Quick test"})
    assert res["started"] is True
    srv.build_thread.join(timeout=4.0)

    unconsumed = [e["data"] for e in emitted if e.get("event") == "guidance_unconsumed"]
    assert len(unconsumed) == 1
    assert unconsumed[0]["items"][0]["message"] == "Missed at end"


def test_project_store_recovers_orphaned_turn1_from_root_and_activity(tmp_path):
    """Matches robot_jump_10m_4 layout: Turn 1 in root/conversation.json + activity.json, Turn 2+ in exp/conversation.json."""
    store = ProjectStore(tmp_path)
    store.ensure_dirs()
    proj = store.create_project("Robot Jump 4", prompt="")
    slug = proj["slug"]
    pdir = Path(proj["path"])
    exp_dir = pdir / "experiments" / "exp_01_action"
    exp_dir.mkdir(parents=True, exist_ok=True)
    (pdir / "project.json").write_text(json.dumps({"slug": slug, "status": "interrupted"}), encoding="utf-8")
    (pdir / "conversation.json").write_text(json.dumps({
        "messages": [{"role": "user", "content": "simulate robot jumping 10m"}],
        "memory": "",
    }), encoding="utf-8")
    (exp_dir / "experiment.json").write_text(json.dumps({"id": "exp_01_action", "status": "complete"}), encoding="utf-8")
    (exp_dir / "chat.json").write_text(json.dumps({"status": "complete", "duration": 40.0}), encoding="utf-8")
    (exp_dir / "conversation.json").write_text(json.dumps({
        "messages": [
            {"role": "user", "content": "continue please"},
            {"role": "assistant", "content": "Turn 2 reply"},
            {"role": "user", "content": "check issue?"},
            {"role": "assistant", "content": "Turn 3 reply"},
        ],
        "memory": "",
    }), encoding="utf-8")
    (exp_dir / "activity.json").write_text(json.dumps([
        {"type": "user_turn", "text": "simulate robot jumping 10m", "time": 100.0, "turn": 1},
        {"type": "tool", "name": "create_experiment_design", "status": "done", "time": 101.0, "turn": 1},
        {"type": "user_turn", "text": "continue please", "time": 200.0, "turn": 2},
        {"type": "tool", "name": "run_script", "status": "done", "time": 201.0, "turn": 2},
        {"type": "user_turn", "text": "check issue?", "time": 300.0, "turn": 3},
    ]), encoding="utf-8")

    summaries = store.list_chat_summaries(slug)
    exp_sum = next(c for c in summaries if c["chat_id"] == "exp_01_action")
    assert exp_sum["prompt"] == "simulate robot jumping 10m"

    loaded = store.load_experiment(slug, "exp_01_action")
    assert loaded["prompt"] == "simulate robot jumping 10m"
    assert [(m["role"], m["content"]) for m in loaded["conversation_messages"]] == [
        ("user", "simulate robot jumping 10m"),
        ("user", "continue please"),
        ("assistant", "Turn 2 reply"),
        ("user", "check issue?"),
        ("assistant", "Turn 3 reply"),
    ]


def test_project_store_load_experiment_does_not_fallback_to_world_setup_and_uses_prompt_title(tmp_path):
    """Missing exp_* must return None instead of world_setup, and summary title must not mask user prompt."""
    store = ProjectStore(tmp_path)
    store.ensure_dirs()
    proj = store.create_project("Truss Study", prompt="Build 3D truss")
    slug = proj["slug"]
    pdir = Path(proj["path"])
    (pdir / "project.json").write_text(json.dumps({
        "slug": slug,
        "name": slug,
        "prompt": "Build 3D truss",
        "status": "complete",
        "log": [{"type": "user_turn", "text": "Build 3D truss", "time": 10.0}],
    }), encoding="utf-8")

    exp = Project(pdir).experiment("exp_01_stress", prompt="Run 10g drop stress test")
    (exp.dir / "experiment.json").write_text(json.dumps({
        "id": "exp_01_stress",
        "experiment_id": "exp_01_stress",
        "prompt": "Run 10g drop stress test",
        "status": "complete",
    }), encoding="utf-8")

    summaries = store.list_chat_summaries(slug)
    exp_sum = next(c for c in summaries if c["chat_id"] == "exp_01_stress")
    assert exp_sum["title"] == "Run 10g drop stress test"

    # Missing experiment must NOT silently return world_setup
    assert store.load_experiment(slug, "exp_99_missing") is None
    assert store.load_experiment(slug, "world_setup") is not None
