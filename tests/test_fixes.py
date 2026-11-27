"""Regression tests for reliability, cancellation, turn tracking, routing, and unified path fixes."""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace


def test_sync_iterator_cancels_blocked_async_gen_promptly():
    from ai import Agent, AgentCancelled

    agent = Agent.__new__(Agent)
    agent._cancel_event = threading.Event()
    agent._children = []

    async def hanging_stream():
        yield {"type": "thought", "content": "starting"}
        await asyncio.sleep(30)
        yield {"type": "text", "content": "never"}

    it = agent._sync_iterator(hanging_stream())
    first = next(it)
    assert first["type"] == "thought"

    timer = threading.Timer(0.15, agent.cancel)
    timer.start()
    t0 = time.monotonic()
    raised = False
    try:
        next(it)
    except AgentCancelled:
        raised = True
    elapsed = time.monotonic() - t0
    timer.cancel()
    assert raised, "expected AgentCancelled when cancelling blocked async stream"
    assert elapsed < 2.0, f"cancel took too long: {elapsed:.2f}s"


def test_kill_active_scripts_terminates_sleeping_script(tmp_path):
    from project import Project
    from tools.fs_policy import FsPolicy, write_text
    from tools.script_runner import kill_active_scripts, run_script

    pr = Project(tmp_path / "p")
    exp = pr.experiment(prompt="sleep test")
    pol = FsPolicy.for_experiment(exp, pr)
    write_text(pol, "temp/wait.py", "import time\ntime.sleep(30)\n")

    result_box: list[str] = []
    th = threading.Thread(target=lambda: result_box.append(run_script(pol, "temp/wait.py", timeout_s=30)))
    th.start()
    # Wait briefly for subprocess to register in _ACTIVE_SCRIPTS
    t0 = time.monotonic()
    killed = 0
    while time.monotonic() - t0 < 5.0 and killed == 0:
        time.sleep(0.1)
        killed = kill_active_scripts()
    th.join(timeout=5.0)
    assert not th.is_alive()
    assert killed >= 1
    assert result_box and result_box[0].startswith("[cancelled,")


def test_reporter_fresh_turn_tracking_and_emission(tmp_path, monkeypatch):
    import server
    from project import Project
    from project_store import ProjectStore
    from world import World

    events: list[dict] = []
    monkeypatch.setattr(server, "emit", lambda payload: events.append(payload))

    store = ProjectStore(tmp_path)
    proj = store.create_project("test proj", prompt="RL maze")
    pdir = tmp_path / proj["slug"]
    world = World(pdir)
    rep = server.JsonReporter(1, store)
    rep.project_slug = proj["slug"]
    rep.bind(world)

    # Simulate Turn 1 starting at project root before experiment is created
    rep.user_turn("Train a maze agent")
    exp = world.project.experiment(prompt="Train a maze agent")
    rep.bind_experiment(exp)

    # Fresh run MUST preserve Turn 1 user_turn (getattr(world, "is_resumed", False) is False)
    rep.tool_started("c1", "run_rl_training", {"task": "maze"})
    rep.tool_finished("c1", "run_rl_training", elapsed=0.5, result="ok")
    rep.user_turn("Continue")
    rep.tool_started("c2", "run_script", {"path": "temp/x.py"})
    rep.tool_finished("c2", "run_script", elapsed=0.2, result="done")

    log_data = json.loads((exp.dir / "activity.json").read_text(encoding="utf-8"))
    turns_by_call = {e.get("call_id"): e.get("turn") for e in log_data if e.get("call_id")}
    assert turns_by_call == {"c1": 1, "c2": 2}
    user_turns = [e for e in log_data if e.get("type") == "user_turn"]
    assert [u.get("turn") for u in user_turns] == [1, 2]

    tool_events = [e for e in events if e.get("event") == "tool_call"]
    assert [e["data"].get("turn") for e in tool_events] == [1, 2]


def test_continuation_detection_and_no_phantom_world_setup(tmp_path):
    import server
    from project import Project
    from project_store import ProjectStore

    assert server._is_continuation_request("continue")
    assert server._is_continuation_request("Keep going please.")
    assert not server._is_continuation_request("Train an RL agent to solve a 10x10 maze")

    store = ProjectStore(tmp_path)
    proj = store.create_project("rl test", prompt="Train an RL agent")
    slug = proj["slug"]
    pdir = store.dir_for(slug)
    pr = Project(pdir)
    exp = pr.experiment(prompt="Train an RL agent")
    (exp.dir / "experiment.json").write_text(json.dumps({"id": exp.id, "status": "interrupted", "created": 100.0}), encoding="utf-8")

    # Project without a 3D/2D world should NOT emit a phantom world_setup chat card once an experiment exists
    summaries = store.list_chat_summaries(slug)
    ids = [s.get("experiment_id") for s in summaries]
    assert exp.id in ids
    assert "world_setup" not in ids

    srv = server.Server.__new__(server.Server)
    srv.store = store
    assert srv._pick_continuation_experiment([exp.dir]) == exp.id


def test_workspace_temp_mapping_and_ffmpeg_in_script_runner(tmp_path):
    from project import Project
    from tools.artifacts._core import Workspace
    from tools.fs_policy import FsPolicy, write_text
    from tools.script_runner import run_script
    from tools.tool_scope import tool_scope

    pr = Project(tmp_path / "p")
    exp = pr.experiment(prompt="video test")
    pol = FsPolicy.for_experiment(exp, pr)

    tool_scope.set_context(project=pr, experiment=exp)
    try:
        ws = Workspace()
        mapped = ws.safe("temp/frames/f_001.png")
        assert pol.temp_dir.resolve() in mapped.parents
    finally:
        tool_scope.set_context(root=Path.cwd())

    # imageio_ffmpeg must be resolvable and executable via subprocess inside run_script
    code = (
        "import imageio_ffmpeg, subprocess\n"
        "exe = imageio_ffmpeg.get_ffmpeg_exe()\n"
        "res = subprocess.run([exe, '-version'], capture_output=True, text=True)\n"
        "assert res.returncode == 0, res.stderr\n"
        "print('ffmpeg_ok')\n"
    )
    write_text(pol, "temp/check_ffmpeg.py", code)
    out = run_script(pol, "temp/check_ffmpeg.py", timeout_s=30)
    assert out.startswith("[succeeded,"), out
    assert "ffmpeg_ok" in out


def test_rl_maze_produces_layout_map_and_rollout(tmp_path):
    from project import Project
    from workflows.base import WorkflowContext
    from workflows.rl_training import RLTrainingWorkflow

    pr = Project(tmp_path / "p")
    exp = pr.experiment(prompt="maze artifacts")
    ctx = WorkflowContext(project=pr, experiment=exp)
    r = RLTrainingWorkflow().run(ctx, task="maze", size=5, episodes=200)
    assert r["success"], r
    assert "rl_maze.json" in r["artifacts"]
    assert "rl_policy_map.png" in r["artifacts"]
    assert "rl_maze_rollout.mp4" in r["artifacts"]
    assert "rl_maze_replay.html" in r["artifacts"]
    maze_data = json.loads((exp.artifacts_dir / "rl_maze.json").read_text(encoding="utf-8"))
    assert maze_data["size"] == 5 and len(maze_data["trajectory"]) >= 2


def test_main_agent_has_visuals_and_table_tools(tmp_path):
    from project import Project
    from workflows.main_agent import MainAgent

    pr = Project(tmp_path / "p")
    ma = MainAgent(project=pr)
    for expected in ("make_diagram", "make_interactive_chart", "make_interactive_diagram", "make_markdown_table", "make_table_image", "make_video_from_frames"):
        assert expected in ma.agent.tools, f"missing {expected} in {ma.agent.tools.names}"


def test_agent_evolution_maze_runner_and_rl_extensions(tmp_path):
    from project import Project
    from workflows.agent_evolution import AgentEvolutionWorkflow
    from workflows.base import WorkflowContext
    from workflows.rl_training import RLTrainingWorkflow

    pr = Project(tmp_path / "p")

    # 1. evolab maze_runner scenario produces full-horizon multi-gen MP4 + interactive HTML replay
    exp1 = pr.experiment(prompt="evolab maze")
    r1 = AgentEvolutionWorkflow().run(WorkflowContext(project=pr, experiment=exp1), scenario="maze_runner", generations=2, agents=20, seed=0)
    assert r1["success"], r1
    assert "evolution_progress.png" in r1["artifacts"]
    assert "evolution_final.mp4" in r1["artifacts"] and r1.get("video") == "evolution_final.mp4"
    assert "evolution_replay.html" in r1["artifacts"]
    assert (exp1.artifacts_dir / "evolution_final.mp4").stat().st_size > 1000

    # 2. rl_training biped + SAC point_navigation both emit visual rollouts
    exp2 = pr.experiment(prompt="rl biped")
    r2 = RLTrainingWorkflow().run(WorkflowContext(project=pr, experiment=exp2), task="biped", episodes=80, seed=0)
    assert r2["success"], r2
    assert "rl_biped_rollout.png" in r2["artifacts"] and "rl_biped_rollout.mp4" in r2["artifacts"]

    exp3 = pr.experiment(prompt="rl sac point")
    r3 = RLTrainingWorkflow().run(WorkflowContext(project=pr, experiment=exp3), task="point_navigation", timesteps=2048, algorithm="sac", seed=0)
    assert r3["success"], r3
    assert "rl_point_rollout.png" in r3["artifacts"] and "rl_point_rollout.mp4" in r3["artifacts"]

    # 3. project_world gracefully refuses when no world.xml exists
    exp4 = pr.experiment(prompt="rl missing world")
    r4 = RLTrainingWorkflow().run(WorkflowContext(project=pr, experiment=exp4), task="project_world", timesteps=2048, seed=0)
    assert not r4["success"] and "world.xml" in r4["summary"]


def test_evolab_study_runs_on_windows():
    import libs_path  # noqa: F401
    import evolab as pt

    def build(seed=0):
        w = pt.World(16, 12, energy=True, seed=seed)
        food = w.add("Food", edible=True, energy=30, regrow=30)
        w.scatter(food, 15)
        w.species("Cell", count=10)
        return pt.Experiment(w, pt.Brain(energy=True), mode="open", open=pt.OpenConfig(60, 30, 80, 5), seed=seed)

    st = pt.Study(build, conditions={"base": {}}, seeds=[0], steps=80)
    st.run(workers=1, verbose=False)
    assert ("base", 0) in st.runs


def test_make_video_from_frames_and_cadence_check(tmp_path):
    import json
    from PIL import Image, ImageDraw
    from tools.artifacts import media

    ws_root = tmp_path / "ws"
    ws_root.mkdir()
    mc = media.build(ws_root)

    frames = []
    for i in range(24):
        im = Image.new("RGB", (128, 96), (25, 28, 32))
        d = ImageDraw.Draw(im)
        d.ellipse([10 + i * 3, 30, 30 + i * 3, 50], fill=(80, 200, 140))
        rel = f"f_{i:03d}.png"
        im.save(ws_root / rel)
        frames.append(rel)

    res = mc.get("make_video_from_frames")(path="smooth.mp4", image_paths_json=json.dumps(frames), fps=12)
    assert res["ok"], res
    assert res["frames"] == 24
    assert 1.8 <= float(res["duration_s"]) <= 2.3

    samp = mc.get("sample_video_frames")(path="smooth.mp4", count=6).output
    assert samp["ok"], samp
    assert samp["mean_motion"] > 0.3
    assert not any("slideshow hold" in x for x in samp["issues"])


def test_open_reference_search_project_world_and_bare_video_lookup(tmp_path):
    import json
    from PIL import Image, ImageDraw
    from kernel import world_2d
    from project import Project
    from tools.artifacts import media
    from tools.tool_scope import tool_scope
    from workflows.agent_evolution import AgentEvolutionWorkflow
    from workflows.base import WorkflowContext
    from workflows.main_agent import _search_scope_files

    pr = Project(tmp_path / "p")
    exp = pr.experiment(prompt="project 2d maze")

    # 1. Reference search sees workflows/, kits/, libs/ cleanly
    ref_hits = _search_scope_files(pr.dir, "maze_runner", scope="reference")
    assert "workflows/agent_evolution.py" in ref_hits
    assert "evolab" in ref_hits

    # 2. agent_evolution runs on a project 2D world generated by kernel.world_2d
    plan = world_2d.generate("maze", seed=0, cols=18, rows=14)
    world_2d.write(plan, pr.dir)
    res = AgentEvolutionWorkflow().run(WorkflowContext(project=pr, experiment=exp), scenario="project_world", generations=2, agents=20, seed=0)
    assert res["success"], res
    assert "evolution_final.mp4" in res["artifacts"]
    assert "final_population" in res["benchmark"]

    # 3. sample_video_frames finds bare workflow filename in artifacts/ and writes default QA sheet to temp/
    saved = {k: v for k, v in vars(tool_scope).items() if k.startswith("_default_")}
    bound = {n: getattr(tool_scope, n).get() for n in dir(tool_scope) if n.startswith("_bound_")}
    try:
        tool_scope.set_context(project=pr, experiment=exp)
        mc_scoped = media.build(None)
        samp = mc_scoped.get("sample_video_frames")(path="evolution_final.mp4", count=4).output
        assert samp["ok"], samp
        assert samp["sheet"].startswith("temp/"), samp["sheet"]
        assert not (exp.artifacts_dir / "evolution_final_frames.png").exists()
    finally:
        for k, v in saved.items():
            setattr(tool_scope, k, v)
        for n, v in bound.items():
            getattr(tool_scope, n).set(v)

