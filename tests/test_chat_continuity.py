import json
import queue
import threading
import time
from pathlib import Path

import pytest

import server
import world as world_mod
from project import Project
from project_store import ProjectStore


class _StubProject:
    def __init__(self, project_dir: Path):
        self.dir = project_dir
        self._inner = Project(project_dir)

    def experiment(self, exp_id: str):
        return self._inner.experiment(exp_id)


def _install_world_stub(monkeypatch, *, init_hook=None, chat_fn=None):
    """Replace world.World with a deterministic, fast stub for server._build tests."""

    class FakeWorld:
        def __init__(
            self,
            project_dir,
            reporter=None,
            compute_policy=None,
            compute_config_dir=None,
            model=None,
            client_type=None,
            **_kwargs,
        ):
            self.project_dir = Path(project_dir)
            self.project_slug = self.project_dir.name
            self.project = _StubProject(self.project_dir)
            self.reporter = reporter
            self.compute_policy = compute_policy
            self.compute_config_dir = compute_config_dir
            self.model = model
            self.client_type = client_type
            self.has_world = False
            self.is_resumed = False
            self._base_duration = 0.0
            self._start_time = time.time()
            self._cancelled = False
            self._active_experiment = None
            self.used_fallback = False
            self._pending_guidance = []
            self._guidance_queue = queue.Queue()
            self._guidance_lock = threading.Lock()
            self._pending_question = None
            self._answer_event = threading.Event()
            if init_hook is not None:
                init_hook(self)

        def inject_guidance(self, message: str, files=None):
            item = {
                "id": f"g_{int(time.time() * 1000)}",
                "message": message,
                "files": files or [],
                "time": time.time(),
            }
            with self._guidance_lock:
                self._pending_guidance.append(item)
                self._guidance_queue.put(item)

        def cancel_guidance(self, message: str):
            with self._guidance_lock:
                self._pending_guidance = [
                    g for g in self._pending_guidance
                    if g.get("message") != message and g.get("id") != message
                ]

        def chat(self, prompt: str, files=None, experiment_id: str | None = None, model: str | None = None):
            if chat_fn is not None:
                return chat_fn(self, prompt, files=files, experiment_id=experiment_id)
            return "ok"

    monkeypatch.setattr(world_mod, "World", FakeWorld)
    return FakeWorld


def test_early_and_file_only_guidance_buffered_before_world_binds(tmp_path, monkeypatch):
    srv = server.Server()
    srv.store = ProjectStore(tmp_path)
    srv.store.ensure_dirs()

    ref_file = tmp_path / "reference_notes.txt"
    ref_file.write_text("Important boundary condition", encoding="utf-8")

    emitted = []
    monkeypatch.setattr(server, "emit", lambda payload: emitted.append(dict(payload)))

    init_started = threading.Event()
    allow_world = threading.Event()
    observed = {}

    def on_init(_w):
        init_started.set()
        assert allow_world.wait(timeout=3.0)

    def on_chat(w, prompt, files=None, experiment_id=None):
        with w._guidance_lock:
            observed["pending"] = list(w._pending_guidance)
        return "done"

    _install_world_stub(monkeypatch, init_hook=on_init, chat_fn=on_chat)

    res = srv._build(101, {"prompt": "simulate a bouncing ball"})
    assert res["started"] is True
    assert init_started.wait(timeout=2.0)
    assert srv.current_env is None

    # Early steering during World() init succeeds instead of returning "No active generation running".
    srv._send_guidance(102, {"message": "Make the ball red"})
    srv._send_guidance(103, {"message": "", "files": [str(ref_file)]})
    # Early cancellation removes from the pre-World buffer cleanly.
    srv._cancel_guidance(104, {"message": "Make the ball red"})

    allow_world.set()
    srv.build_thread.join(timeout=3.0)

    rpc_by_id = {m.get("id"): m for m in emitted if "event" not in m}
    assert rpc_by_id[102]["result"] == "ok"
    assert rpc_by_id[103]["result"] == "ok"
    assert rpc_by_id[104]["result"] == "ok"

    pending = observed["pending"]
    assert len(pending) == 1
    assert pending[0]["message"] == "Use the attached files as additional references for the current build."
    assert pending[0]["files"] == [str(ref_file.resolve())]


def test_world_cancel_guidance_clears_both_list_and_queue():
    w = world_mod.World.__new__(world_mod.World)
    w._pending_question = None
    w._answer_event = threading.Event()
    w._guidance_lock = threading.Lock()
    w._pending_guidance = []
    w._guidance_queue = queue.Queue()

    w.inject_guidance("First steer")
    w.inject_guidance("Second steer")
    w.cancel_guidance("First steer")

    with w._guidance_lock:
        assert [g["message"] for g in w._pending_guidance] == ["Second steer"]
        queued = []
        while not w._guidance_queue.empty():
            queued.append(w._guidance_queue.get_nowait()["message"])
        assert queued == ["Second steer"]


def test_second_turn_in_world_setup_preserves_chat_and_log(tmp_path, monkeypatch):
    srv = server.Server()
    srv.store = ProjectStore(tmp_path)
    srv.store.ensure_dirs()

    proj = srv.store.create_project("Create a simple pedestal", prompt="Create a simple pedestal")
    slug = proj["slug"]
    proj_dir = srv.store.dir_for(slug)
    turn1_log = [
        {"type": "user_turn", "text": "Create a simple pedestal", "turn": 1},
        {"type": "assistant_text", "text": "Built the pedestal.", "turn": 1},
    ]
    srv.store.update(proj_dir, status="complete", completed=100.0, duration=3.5, log=turn1_log)
    (proj_dir / "conversation.json").write_text(
        json.dumps({"messages": [{"role": "user", "content": "Create a simple pedestal"}], "memory": ""}),
        encoding="utf-8",
    )

    emitted = []
    monkeypatch.setattr(server, "emit", lambda payload: emitted.append(dict(payload)))

    observed = {}

    def on_chat(w, prompt, files=None, experiment_id=None):
        observed["is_resumed"] = w.is_resumed
        observed["experiment_id"] = experiment_id
        w.reporter.user_turn(prompt, files=files)
        w.reporter.text("Updated the simulation parameters.")
        w.reporter.text_done()
        return "Updated the simulation parameters."

    _install_world_stub(monkeypatch, chat_fn=on_chat)

    res = srv._build(
        201,
        {
            "prompt": "Now run a rigid body physics simulation on it",
            "project": slug,
            "experiment_id": "world_setup",
            "from_experiment_chat": True,
        },
    )
    assert res["started"] is True
    srv.build_thread.join(timeout=3.0)

    assert observed["is_resumed"] is True
    assert observed["experiment_id"] is None
    exp_entries = list((proj_dir / "experiments").iterdir()) if (proj_dir / "experiments").is_dir() else []
    assert exp_entries == []

    events = [m for m in emitted if m.get("id") == 201 and "event" in m]
    started = next(e for e in events if e["event"] == "build_started")
    completed = next(e for e in events if e["event"] == "complete")
    assert started["data"]["experiment_id"] == "world_setup"
    assert started["data"].get("resumed") is True
    assert completed["data"]["experiment_id"] == "world_setup"

    saved_proj = srv.store.read(proj_dir, filename="project.json")
    turns = [(e.get("type"), e.get("text"), e.get("turn")) for e in saved_proj["log"]]
    assert turns == [
        ("user_turn", "Create a simple pedestal", 1),
        ("assistant_text", "Built the pedestal.", 1),
        ("user_turn", "Now run a rigid body physics simulation on it", 2),
        ("assistant_text", "Updated the simulation parameters.", 2),
    ]


def test_bind_experiment_emits_chat_rebound_and_world_chat_migrates_root_conv(tmp_path, monkeypatch):
    store = ProjectStore(tmp_path)
    store.ensure_dirs()
    proj_info = store.create_project("Drop test")
    proj_dir = store.dir_for(proj_info["slug"])
    proj = Project(proj_dir)

    emitted = []
    monkeypatch.setattr(server, "emit", lambda payload: emitted.append(dict(payload)))

    exp = proj.experiment("exp_ball_1", prompt="Run bouncing ball")
    reporter = server.JsonReporter(301, store)
    reporter.project_dir = proj_dir
    reporter.project_slug = proj_info["slug"]
    reporter.experiment_id = "world_setup"
    reporter.run_id = "run_test_rebound"
    reporter._entries = [{"type": "user_turn", "text": "Run bouncing ball", "turn": 1}]

    reporter.bind_experiment(exp)

    rebound_events = [e for e in emitted if e.get("event") == "chat_rebound"]
    assert len(rebound_events) == 1
    assert rebound_events[0]["data"]["slug"] == proj_info["slug"]
    assert rebound_events[0]["data"]["old_experiment_id"] == "world_setup"
    assert rebound_events[0]["data"]["experiment_id"] == "exp_ball_1"
    assert rebound_events[0]["data"]["chat_id"] == "exp_ball_1"

    # Now test World.chat migrating Turn-1 root conversation cleanly without leaving a duplicate root file.
    import workflows.main_agent as main_agent_mod

    class FakeMainAgent:
        def __init__(self, project, experiment=None, **_kwargs):
            self.project = project
            self.experiment = experiment

        def chat(self, prompt: str, files=None):
            created = self.project.experiment("exp_migrated_1", prompt=prompt)
            (self.project.dir / "conversation.json").write_text(
                json.dumps({"messages": [{"role": "user", "content": prompt}], "memory": "mem"}),
                encoding="utf-8",
            )
            self.experiment = created
            return "migrated"

    monkeypatch.setattr(main_agent_mod, "MainAgent", FakeMainAgent)

    proj2 = Project(tmp_path / "proj_migrate")
    w = world_mod.World.__new__(world_mod.World)
    w.project = proj2
    w.reporter = None
    w._active_experiment = None
    w._active_main_agent = None
    w._cancelled = False
    w._guidance_lock = threading.Lock()
    w._pending_guidance = []
    w._guidance_queue = queue.Queue()
    w._pending_question = None
    w._answer_event = threading.Event()
    w.compute_policy = "device"
    w.compute_config_dir = tmp_path
    w.model = None

    reply = w.chat("Run migrated simulation")
    assert reply == "migrated"
    assert not (proj2.dir / "conversation.json").exists()
    exp_conv = json.loads((proj2.dir / "experiments" / "exp_migrated_1" / "conversation.json").read_text(encoding="utf-8"))
    assert exp_conv["messages"] == [{"role": "user", "content": "Run migrated simulation"}]
    assert exp_conv["memory"] == "mem"


def test_world_summary_avoids_world_prefix_when_no_scene(tmp_path):
    store = ProjectStore(tmp_path)
    store.ensure_dirs()

    p_chat = store.create_project("simulate a double pendulum", prompt="simulate a double pendulum")
    w_chat = store.world_summary(p_chat["slug"])
    assert w_chat is not None
    assert w_chat["title"] == "simulate a double pendulum"

    p_world = store.create_project("build a wooden workshop", prompt="build a wooden workshop")
    (store.dir_for(p_world["slug"]) / "world.xml").write_text("<mujoco/>", encoding="utf-8")
    w_world = store.world_summary(p_world["slug"])
    assert w_world is not None
    assert w_world["title"].startswith("World: ")


def test_new_experiment_preserves_initial_world_chat_and_log(tmp_path, monkeypatch):
    srv = server.Server()
    srv.store = ProjectStore(tmp_path)
    srv.store.ensure_dirs()

    emitted = []
    monkeypatch.setattr(server, "emit", lambda payload: emitted.append(dict(payload)))

    def on_chat(w, prompt, files=None, experiment_id=None):
        if experiment_id is None:
            # Turn 1 stays in world_setup without producing a scene file on disk.
            (w.project.dir / "conversation.json").write_text(
                json.dumps({"messages": [{"role": "user", "content": prompt}], "memory": ""}),
                encoding="utf-8",
            )
            w.reporter.user_turn(prompt, files=files)
            w.reporter.text("Here is the initial plan.")
            w.reporter.text_done()
            return "Here is the initial plan."
        # Turn 2 runs inside an isolated experiment directory.
        w.reporter.user_turn(prompt, files=files)
        w.reporter.text("Experiment finished.")
        w.reporter.text_done()
        return "Experiment finished."

    _install_world_stub(monkeypatch, chat_fn=on_chat)

    res1 = srv._build(401, {"prompt": "Help me plan a drop test"})
    assert res1["started"] is True
    srv.build_thread.join(timeout=3.0)

    projects_after_t1 = srv.store.list_summaries()
    assert len(projects_after_t1) == 1
    slug = projects_after_t1[0]["slug"]
    assert [c["chat_id"] for c in projects_after_t1[0]["experiments"]] == ["world_setup"]

    # Send a new experiment in the same project (+ New experiment flow).
    res2 = srv._build(402, {"prompt": "Run bouncing ball simulation", "project": slug})
    assert res2["started"] is True
    srv.build_thread.join(timeout=3.0)

    chats = srv.store.list_chat_summaries(slug)
    chat_ids = [c["chat_id"] for c in chats]
    assert "world_setup" in chat_ids
    exp_ids = [cid for cid in chat_ids if cid != "world_setup"]
    assert len(exp_ids) == 1

    # Initial world_setup log and status remain intact on disk and in load_world.
    world_chat = srv.store.load_world(slug)
    assert world_chat["status"] == "complete"
    assert [(e.get("type"), e.get("text")) for e in world_chat["log"]] == [
        ("user_turn", "Help me plan a drop test"),
        ("assistant_text", "Here is the initial plan."),
    ]

    # New experiment has its own isolated log in activity.json.
    exp_chat = srv.store.load_experiment(slug, exp_ids[0])
    assert [(e.get("type"), e.get("text")) for e in exp_chat["log"]] == [
        ("user_turn", "Run bouncing ball simulation"),
        ("assistant_text", "Experiment finished."),
    ]


def test_promoted_turn1_experiment_clears_early_root_log_for_no_duplicate_row(tmp_path, monkeypatch):
    srv = server.Server()
    srv.store = ProjectStore(tmp_path)
    srv.store.ensure_dirs()

    emitted = []
    monkeypatch.setattr(server, "emit", lambda payload: emitted.append(dict(payload)))

    def on_chat(w, prompt, files=None, experiment_id=None):
        w.reporter.user_turn(prompt, files=files)
        exp = w.project._inner.experiment("exp_promoted_1", prompt=prompt)
        w.reporter.bind_experiment(exp)
        w.reporter.text("Simulated.")
        w.reporter.text_done()
        w._active_experiment = exp
        return "Simulated."

    _install_world_stub(monkeypatch, chat_fn=on_chat)

    res = srv._build(501, {"prompt": "Simulate a pendulum"})
    assert res["started"] is True
    srv.build_thread.join(timeout=3.0)

    projects = srv.store.list_summaries()
    assert len(projects) == 1
    slug = projects[0]["slug"]
    chat_ids = [c["chat_id"] for c in srv.store.list_chat_summaries(slug)]
    assert chat_ids == ["exp_promoted_1"]
    assert srv.store.read(srv.store.dir_for(slug), filename="project.json")["status"] != "generating"

