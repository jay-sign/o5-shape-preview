"""Regression tests for live activity streaming, instant disk artifacts sync, and runtime fixes."""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai import Agent, StreamChunk
import ai.gemini_web as gw
from project_store import ProjectStore
import server as srv_mod
from tools.script_runner import communicate_with_progress
from tools.tool_scope import tool_scope


def _touch(path: Path, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_scan_experiment_artifacts_includes_nested_json_npz_scripts_and_excludes_internal(tmp_path):
    store = ProjectStore(tmp_path)
    proj = store.create_project("Robot Parkour", prompt="jump 10m")
    slug = proj["slug"]
    p_dir = Path(proj["path"])
    exp = store.create_experiment(slug, prompt="jump 10m", experiment_id="exp_01_action")
    exp_dir = p_dir / "experiments" / "exp_01_action"

    # Mimic the exact robot_jump_10m deliverable structure plus scripts/overlays/internal files
    _touch(exp_dir / "artifacts" / "ruins_parkour_rollout" / "summary.json", b'{"jump_m": 10.2}')
    _touch(exp_dir / "artifacts" / "ruins_parkour_rollout" / "metrics.json", b'{"ok": true}')
    _touch(exp_dir / "artifacts" / "ruins_parkour_rollout" / "rollout_data.npz", b"NPZDATA")
    _touch(exp_dir / "scripts" / "run_parkour_rollout.py", b"print('hi')\n")
    _touch(exp_dir / "overlays" / "patch.json", b'{"mu": 0.9}')
    _touch(exp_dir / "report.md", b"# Report\n")

    # Excluded internal / noisy directories & files
    _touch(exp_dir / "activity.json", b"[]")
    _touch(exp_dir / "runs.jsonl", b"{}\n")
    _touch(exp_dir / "artifacts" / "__pycache__" / "cached.py", b"x")
    _touch(exp_dir / "artifacts" / "frames" / "f0001.png", b"png")
    _touch(exp_dir / "artifacts" / ".snapshots" / "snap.png", b"png")
    _touch(exp_dir / "artifacts" / "temp" / "scratch.json", b"{}")

    scanned = ProjectStore.scan_experiment_artifacts(p_dir, exp_dir)
    rels = {item["relative_path"] for item in scanned}
    assert "experiments/exp_01_action/artifacts/ruins_parkour_rollout/summary.json" in rels
    assert "experiments/exp_01_action/artifacts/ruins_parkour_rollout/metrics.json" in rels
    assert "experiments/exp_01_action/artifacts/ruins_parkour_rollout/rollout_data.npz" in rels
    assert "experiments/exp_01_action/scripts/run_parkour_rollout.py" in rels
    assert "experiments/exp_01_action/overlays/patch.json" in rels
    assert "experiments/exp_01_action/report.md" in rels

    names = {item["name"] for item in scanned}
    assert "activity.json" not in names
    assert "runs.jsonl" not in names
    assert "cached.py" not in names
    assert "f0001.png" not in names
    assert "snap.png" not in names
    assert "scratch.json" not in names
    assert all(isinstance(item.get("mtime_ms"), int) and item["mtime_ms"] > 0 for item in scanned)

    summ = store.experiment_summary(slug, "exp_01_action")
    assert "summary.json" in summ["artifacts"]
    assert "rollout_data.npz" in summ["artifacts"]

    chat = store.load_chat(slug, "exp_01_action")
    loaded_rels = {item["relative_path"] for item in chat["artifacts_list"]}
    assert "experiments/exp_01_action/artifacts/ruins_parkour_rollout/summary.json" in loaded_rels
    assert "experiments/exp_01_action/scripts/run_parkour_rollout.py" in loaded_rels


def test_json_reporter_emits_live_artifacts_chat_rebound_and_phase_ended(monkeypatch, tmp_path):
    emitted: list[dict] = []
    monkeypatch.setattr(srv_mod, "emit", lambda payload: emitted.append(payload))

    store = ProjectStore(tmp_path)
    proj = store.create_project("Live Sync Test", prompt="test")
    p_dir = Path(proj["path"])
    exp = store.create_experiment(proj["slug"], prompt="test", experiment_id="exp_01_live")
    exp_dir = p_dir / "experiments" / "exp_01_live"

    rep = srv_mod.JsonReporter(77, store)
    rep.project_dir = p_dir
    rep.project_slug = proj["slug"]
    rep.bind_experiment(SimpleNamespace(id="exp_01_live", dir=exp_dir))

    rebounds = [e for e in emitted if e.get("event") == "chat_rebound"]
    assert len(rebounds) == 1
    assert rebounds[0]["data"]["experiment_path"] == str(exp_dir)

    # First disk file triggers artifacts_updated when snapshot checked (or tool finished)
    out_file = _touch(exp_dir / "artifacts" / "plot.png", b"png-bytes-v1")
    rep.tool_started("c1", "run_script", {"path": "scripts/run.py"})
    rep.tool_finished("c1", "run_script", elapsed=1.2, result="ok")

    art_events = [e for e in emitted if e.get("event") == "artifacts_updated"]
    assert len(art_events) >= 2  # initial bind snapshot + after plot.png written
    latest = art_events[-1]["data"]
    assert latest["experiment_id"] == "exp_01_live"
    assert latest["experiment_path"] == str(exp_dir)
    assert "plot.png" in latest["artifacts"]
    assert any(a["name"] == "plot.png" and a["size"] == len(b"png-bytes-v1") for a in latest["artifacts_list"])

    # Unchanged disk signature does not spam duplicate events
    count_before = len(art_events)
    rep.emit_artifacts_snapshot()
    assert len([e for e in emitted if e.get("event") == "artifacts_updated"]) == count_before

    # Overwriting same filename in-place with different size emits fresh artifacts_updated
    _touch(out_file, b"png-bytes-v2-updated")
    rep.emit_artifacts_snapshot()
    assert len([e for e in emitted if e.get("event") == "artifacts_updated"]) == count_before + 1

    # phase_started + phase_ended + clean summary filter
    rep.phase_started("Designing", "Drafting contract")
    rep.phase_ended("Designing", ok=False)
    phase_starts = [e for e in emitted if e.get("event") == "phase_started"]
    phase_ends = [e for e in emitted if e.get("event") == "phase_ended"]
    assert phase_starts[-1]["data"]["active"] is True
    assert phase_ends[-1]["data"]["ok"] is False

    rep.text("I encountered an error doing what you asked. Could you try again?")
    rep.flush_text()
    rep.tool_started("c2", "write_file", {"path": "report.md"})
    rep.tool_finished("c2", "write_file", elapsed=0.1, result="ok")
    rep.text("All parkour metrics verified.")
    rep.text_done()
    assert rep.get_clean_summary_text() == "All parkour metrics verified."


def test_communicate_with_progress_streams_heartbeats(tmp_path):
    import subprocess

    script = tmp_path / "prog.py"
    script.write_text(
        "import sys, time\n"
        "print('Step 1/2 initializing', flush=True)\n"
        "time.sleep(1.0)\n"
        "print('Step 2/2 complete', flush=True)\n",
        encoding="utf-8",
    )
    events: list[dict] = []
    spy_reporter = SimpleNamespace(step_progress=lambda **kw: events.append(kw))
    ctx = SimpleNamespace(reporter=spy_reporter)

    proc = subprocess.Popen(
        [sys.executable, str(script)],
        cwd=str(tmp_path),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    tool_scope.set_context(compute_ctx=ctx)
    with tool_scope.bind_call("c_prog_1"):
        out, err = communicate_with_progress(
            proc,
            10.0,
            tool_name="run_script",
            label="prog.py",
        )
    assert proc.returncode == 0
    assert "Step 2/2 complete" in out
    assert err == ""
    assert any(e.get("call_id") == "c_prog_1" and "Step" in (e.get("detail") or "") for e in events)


def test_execute_stream_suppresses_single_chunk_transient_error_with_finish(monkeypatch):
    agent = Agent(model="auto", client_type="GEMINI-WEB")
    state = gw.WebSessionState()
    calls = {"n": 0}

    def fake_stream_raw(_agent, eff, _state, files=None):
        calls["n"] += 1
        if calls["n"] == 1:
            # Previously leaked when chunk.text and chunk.finish_reason arrived in one chunk
            yield StreamChunk(text=gw._TRANSIENT_ERROR_MESSAGES[0], finish_reason="STOP"), {}
        else:
            yield StreamChunk(text="Clean recovered reply", finish_reason="STOP"), {}

    monkeypatch.setattr(gw, "_stream_raw", fake_stream_raw)
    sr = gw.execute_stream(
        agent,
        prompt="hi",
        files=None,
        state=state,
        trace=[{"role": "user", "parts": [{"text": "hi"}]}],
    )
    list(sr)
    assert calls["n"] == 2
    assert sr.text == "Clean recovered reply"

    # Also verify attempt 1 returning only a transient error emits an error chunk instead of assistant text
    state2 = gw.WebSessionState()

    def always_transient(_agent, eff, _state, files=None):
        yield StreamChunk(text=gw._TRANSIENT_ERROR_MESSAGES[1], finish_reason="STOP"), {}

    monkeypatch.setattr(gw, "_stream_raw", always_transient)
    sr2 = gw.execute_stream(
        agent,
        prompt="hi",
        files=None,
        state=state2,
        trace=[{"role": "user", "parts": [{"text": "hi"}]}],
    )
    chunks2 = list(sr2)
    assert any(c.error for c in chunks2)
    assert gw._TRANSIENT_ERROR_MESSAGES[1] not in (sr2.text or "")


def test_designer_contract_recovery_and_phase_ended_on_abort(tmp_path, monkeypatch):
    from workflows.base import WorkflowContext
    from workflows.experiment_simulation import ExperimentSimulationWorkflow
    from project import Project
    import workflows.experiment_simulation as exp_sim_mod

    proj = Project(tmp_path / "proj")
    phase_events: list[tuple[str, dict]] = []

    class SpyRep:
        def phase_started(self, phase, note=""):
            phase_events.append(("started", {"phase": phase, "note": note}))

        def phase_ended(self, phase=None, ok=True):
            phase_events.append(("ended", {"phase": phase, "ok": ok}))

        def bind_experiment(self, exp): pass
        def warning(self, msg): pass
        def text(self, chunk): pass
        def text_done(self): pass
        def thought(self, t): pass

    wf = ExperimentSimulationWorkflow()
    ctx = WorkflowContext(project=proj, reporter=SpyRep())

    class DummySubAgent:
        def __init__(self):
            self.tools = SimpleNamespace(include=lambda *a, **k: None, add=lambda *a, **k: None)
            self.on_warning = None

    class DummyBaseAgent:
        def __init__(self, *a, **k):
            self.on_warning = None

        def __call__(self, *a, **k):
            return DummySubAgent()

    exp = proj.experiment("exp_recover")
    loop_prompts: list[str] = []

    def fake_loop(agent_inst, prompt_text, files=None, ctx=None):
        loop_prompts.append(prompt_text)
        if len(loop_prompts) == 2:
            # Recovery turn saves contract!
            exp.design_path.write_text("# Experiment\n", encoding="utf-8")
            return SimpleNamespace(text="Saved", has_tool_calls=False)
        return SimpleNamespace(text="# Experiment: Draft written only in chat without write_file call", has_tool_calls=False)

    monkeypatch.setattr("workflows._world_service.ensure_project_world", lambda *a, **k: False)
    monkeypatch.setattr(exp_sim_mod._contract, "ensure_valid", lambda e, repair: [])
    monkeypatch.setattr(exp_sim_mod._contract, "freeze", lambda e: None)
    monkeypatch.setattr(exp_sim_mod._contract, "list_artifacts", lambda e: [])
    monkeypatch.setattr(exp_sim_mod, "Agent", DummyBaseAgent)
    monkeypatch.setattr(exp_sim_mod, "make_ask_user_tool", lambda fn: (lambda **k: ""))
    def fake_review(*a, **k):
        exp.review_summary = "Approved"
        return True

    monkeypatch.setattr(wf, "_execute_agent_loop", fake_loop)
    monkeypatch.setattr(wf, "_review_and_revise", fake_review)

    res = wf.run(ctx, prompt="Test designer recovery", experiment_id="exp_recover")

    assert res["success"] is True
    assert len(loop_prompts) >= 2
    assert "write_file" in loop_prompts[1]
    assert phase_events[0] == ("started", {"phase": "Designing", "note": "Creating the experiment plan..."})
    assert phase_events[-1] == ("ended", {"phase": None, "ok": True})

    # Verify phase_ended(ok=False) still fires when Designer fails permanently
    phase_events.clear()
    exp2 = proj.experiment("exp_fail")
    monkeypatch.setattr(
        wf,
        "_execute_agent_loop",
        lambda *a, **k: SimpleNamespace(text="sorry cannot write", has_tool_calls=False),
    )
    with pytest.raises(RuntimeError, match="Experiment design contract was not created"):
        wf.run(ctx, prompt="Test abort", experiment_id="exp_fail")
    assert phase_events[-1] == ("ended", {"phase": None, "ok": False})


def test_built_ui_live_activity_no_fake_progress_and_instant_artifacts():
    """Verify the production Electron/React bundle renders live tools & instant artifacts without fake 0% bars."""
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import socket

    playwright_sync = pytest.importorskip("playwright.sync_api")
    dist_dir = Path(__file__).resolve().parent.parent / "out" / "renderer"
    if not (dist_dir / "index.html").is_file():
        pytest.skip("out/renderer not built")

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = partial(QuietHandler, directory=str(dist_dir))
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    try:
        with playwright_sync.sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as exc:
                pytest.skip(f"Playwright Chromium unavailable: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(
                """
                (() => {
                  let cb = null;
                  window.__push = (m) => cb && cb(m);
                  window.api = new Proxy({
                    getBackendStatus: () => Promise.resolve({ ready: true, projects: [] }),
                    send: () => Promise.resolve(1),
                    getComputeConfig: () => Promise.resolve({ configured: false, policy: 'device' }),
                    listProjects: () => Promise.resolve([]),
                    getChat: () => Promise.resolve(null),
                    onBackendMessage: (fn) => { cb = fn; return () => { cb = null; }; },
                    removeAllBackendListeners: () => { cb = null; },
                  }, { get: (t, k) => (k in t ? t[k] : () => Promise.resolve(null)) });
                })();
                """
            )
            page.goto(f"http://127.0.0.1:{port}/index.html")
            page.wait_for_timeout(800)

            # Drive live backend events directly into the React App listener
            page.evaluate(
                """() => {
                  window.__push({ event: 'ready', projects: [] });
                  window.__push({ event: 'result', id: 1, result: [] });
                  window.__push({
                    event: 'build_started',
                    id: 2,
                    data: {
                      slug: 'robot_test',
                      name: 'Robot Test',
                      experiment_id: 'world_setup',
                      is_world: true,
                      prompt: 'Test live jump simulation',
                      project_dir: 'C:/tmp/robot_test',
                      run_id: 'r1',
                    }
                  });
                  window.__push({
                    event: 'phase_started',
                    data: { phase: 'Designing', note: 'Creating the experiment plan...', active: true, turn: 1 }
                  });
                }"""
            )
            page.wait_for_timeout(350)

            # 1. Confirm no fake 0% progress bar or pulsing dot rendered while Designing has no numeric progress
            assert page.locator("#now").count() == 1
            assert page.locator("#now .lc .lc-dot").count() == 0
            assert page.locator("#now .lc .pg").count() == 0
            assert "Designing" in page.locator("#now .lc .ll").inner_text()

            # 2. Outer wrapper + inner leaf tool + completed step + phase_ended
            page.evaluate(
                """() => {
                  window.__push({
                    event: 'tool_call',
                    data: { call_id: 'c_wrap', name: 'run_experiment', args: { goal: 'jump' }, turn: 1 }
                  });
                  window.__push({
                    event: 'tool_call',
                    data: { call_id: 'c_read', name: 'read_file', args: { path: 'kits/robot/PLAYBOOK.md' }, turn: 1 }
                  });
                  window.__push({
                    event: 'tool_result',
                    data: { call_id: 'c_read', name: 'read_file', elapsed: 0.2, preview: 'ok', turn: 1 }
                  });
                  window.__push({
                    event: 'tool_call',
                    data: { call_id: 'c_script', name: 'run_script', args: { path: 'scripts/run_rollout.py' }, turn: 1 }
                  });
                  window.__push({
                    event: 'step_progress',
                    data: { call_id: 'c_script', name: 'run_script', detail: 'run_rollout.py: Step 3/10' }
                  });
                }"""
            )
            page.wait_for_timeout(350)

            # Active leaf script + live detail should appear in #now, NOT masked by run_experiment
            now_text = page.locator("#now .lc").inner_text()
            assert "run_rollout.py: Step 3/10" in now_text
            assert page.locator("#now .lc .pg").count() == 0

            # Active activity group must be auto-expanded (.grp.open) so completed read_file is visible
            assert page.locator(".m.grp.open .gbody .sr").count() >= 1
            assert "designing" in page.locator(".m.grp.open .gbody").inner_text().lower()
            assert "PLAYBOOK.md" in page.locator(".m.grp.open .gbody").inner_text()

            # 3. chat_rebound + live artifacts_updated before complete must populate #panel immediately
            page.evaluate(
                """() => {
                  window.__push({
                    event: 'chat_rebound',
                    data: {
                      slug: 'robot_test',
                      old_experiment_id: 'world_setup',
                      experiment_id: 'exp_01_action',
                      chat_id: 'exp_01_action',
                      experiment_path: 'C:/tmp/robot_test/experiments/exp_01_action',
                      is_world: false
                    }
                  });
                  window.__push({
                    event: 'artifacts_updated',
                    data: {
                      slug: 'robot_test',
                      experiment_id: 'exp_01_action',
                      experiment_path: 'C:/tmp/robot_test/experiments/exp_01_action',
                      project_dir: 'C:/tmp/robot_test',
                      artifacts: ['summary.json', 'rollout_data.npz'],
                      artifacts_list: [
                        {
                          name: 'summary.json',
                          path: 'C:/tmp/robot_test/experiments/exp_01_action/artifacts/ruins/summary.json',
                          relative_path: 'experiments/exp_01_action/artifacts/ruins/summary.json',
                          size: 512,
                          mtime_ms: 1700000001
                        },
                        {
                          name: 'rollout_data.npz',
                          path: 'C:/tmp/robot_test/experiments/exp_01_action/artifacts/ruins/rollout_data.npz',
                          relative_path: 'experiments/exp_01_action/artifacts/ruins/rollout_data.npz',
                          size: 4096,
                          mtime_ms: 1700000002
                        }
                      ]
                    }
                  });
                }"""
            )
            page.wait_for_timeout(350)

            assert page.locator("#pc").inner_text().strip() == "2"
            panel_text = page.locator("#panel").inner_text()
            assert "summary" in panel_text
            assert "rollout_data" in panel_text

            # 4. phase_ended clears active Designing phase when inner workflow exits while tool runs later
            page.evaluate(
                """() => {
                  window.__push({ event: 'tool_result', data: { call_id: 'c_script', name: 'run_script', elapsed: 4.1, turn: 1 } });
                  window.__push({ event: 'tool_result', data: { call_id: 'c_wrap', name: 'run_experiment', error: 'aborted', turn: 1 } });
                  window.__push({ event: 'phase_ended', data: { phase: 'Designing', ok: false } });
                }"""
            )
            page.wait_for_timeout(250)
            now_after = page.locator("#now .lc .ll").inner_text()
            assert "Designing" not in now_after
            assert errors == []
            browser.close()
    finally:
        srv.shutdown()


def test_built_ui_steering_bubble_and_multiturn_alignment():
    """Verify live user_guidance renders visibly in #chat, partial conversation histories stay aligned, and follow-ups preserve state."""
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import socket

    playwright_sync = pytest.importorskip("playwright.sync_api")
    dist_dir = Path(__file__).resolve().parent.parent / "out" / "renderer"
    if not (dist_dir / "index.html").is_file():
        pytest.skip("out/renderer not built")

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = partial(QuietHandler, directory=str(dist_dir))
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    try:
        with playwright_sync.sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as exc:
                pytest.skip(f"Playwright Chromium unavailable: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(
                """
                (() => {
                  let cb = null;
                  window.__push = (m) => cb && cb(m);
                  window.api = new Proxy({
                    getBackendStatus: () => Promise.resolve({ ready: true, projects: [] }),
                    send: () => Promise.resolve(1),
                    getComputeConfig: () => Promise.resolve({ configured: false, policy: 'device' }),
                    listProjects: () => Promise.resolve([]),
                    getChat: () => Promise.resolve(null),
                    onBackendMessage: (fn) => { cb = fn; return () => { cb = null; }; },
                    removeAllBackendListeners: () => { cb = null; },
                  }, { get: (t, k) => (k in t ? t[k] : () => Promise.resolve(null)) });
                })();
                """
            )
            page.goto(f"http://127.0.0.1:{port}/index.html")
            page.wait_for_timeout(800)

            # 1. Live steering (user_guidance) renders visibly in #chat, AND guidance_unconsumed restores composer text
            page.evaluate(
                """() => {
                  window.__push({ event: 'ready', projects: [] });
                  window.__push({
                    event: 'build_started',
                    id: 1,
                    data: {
                      slug: 'steer_ui_test',
                      experiment_id: 'exp_01_steer',
                      chat_id: 'exp_01_steer',
                      prompt: 'Simulate pendulum',
                      project_dir: 'C:/tmp/steer_ui_test',
                      experiment_path: 'C:/tmp/steer_ui_test/experiments/exp_01_steer'
                    }
                  });
                  window.__push({ event: 'user_turn', data: { prompt: 'Simulate pendulum', turn: 1 } });
                  window.__push({ event: 'tool_call', data: { call_id: 'c1', name: 'write_file', args: { path: 'scripts/sim.py' }, turn: 1 } });
                  window.__push({ event: 'tool_result', data: { call_id: 'c1', name: 'write_file', elapsed: 0.4, turn: 1 } });
                  window.__push({ event: 'user_guidance', data: { message: 'Use longer rod 2m', files: [], time: 1700000002, turn: 1 } });
                  window.__push({ event: 'tool_call', data: { call_id: 'c2', name: 'run_script', args: { path: 'scripts/sim.py' }, turn: 1 } });
                  window.__push({ event: 'tool_result', data: { call_id: 'c2', name: 'run_script', elapsed: 1.2, turn: 1 } });
                }"""
            )
            page.wait_for_timeout(350)
            chat_text = page.locator("#chat").inner_text()
            assert "Simulate pendulum" in chat_text
            assert "Use longer rod 2m" in chat_text
            bubbles = [b.strip() for b in page.locator("#chat .u .bub").all_inner_texts()]
            assert any("Use longer rod 2m" in b for b in bubbles)

            page.evaluate(
                """() => {
                  window.__push({ event: 'guidance_unconsumed', data: { items: [{ message: 'Unconsumed tail note', files: [] }] } });
                }"""
            )
            page.wait_for_timeout(150)
            composer_val = page.locator(".box textarea").input_value()
            assert "Unconsumed tail note" in composer_val

            # 2. Follow-up build_started on same experiment keeps artifacts and does not drop history
            page.evaluate(
                """() => {
                  window.__push({
                    event: 'artifacts_updated',
                    data: {
                      slug: 'steer_ui_test',
                      experiment_id: 'exp_01_steer',
                      artifacts: ['sim.py'],
                      artifacts_list: [{ name: 'sim.py', path: 'C:/tmp/steer_ui_test/experiments/exp_01_steer/sim.py', size: 100 }]
                    }
                  });
                  window.__push({
                    event: 'complete',
                    data: {
                      slug: 'steer_ui_test',
                      experiment_id: 'exp_01_steer',
                      chat_id: 'exp_01_steer',
                      duration: 5.0,
                      artifacts: ['sim.py'],
                      artifacts_list: [{ name: 'sim.py', path: 'C:/tmp/steer_ui_test/experiments/exp_01_steer/sim.py', size: 100 }]
                    }
                  });
                  window.__push({
                    event: 'build_started',
                    id: 2,
                    data: {
                      slug: 'steer_ui_test',
                      experiment_id: 'exp_01_steer',
                      chat_id: 'exp_01_steer',
                      resumed: true,
                      prompt: 'Now increase damping',
                      experiment_prompt: 'Simulate pendulum',
                      project_dir: 'C:/tmp/steer_ui_test',
                      experiment_path: 'C:/tmp/steer_ui_test/experiments/exp_01_steer'
                    }
                  });
                }"""
            )
            page.wait_for_timeout(250)
            assert page.locator("#pc").inner_text().strip() == "1"
            followup_bubbles = [b.strip() for b in page.locator("#chat .u .bub").all_inner_texts()]
            assert followup_bubbles == ["Simulate pendulum", "Use longer rod 2m", "Now increase damping"]

            # 3. Loading a partial conversation_messages (missing Turn 1) aligns all 3 turns chronologically
            page.evaluate(
                """() => {
                  window.__push({
                    event: 'complete',
                    data: {
                      slug: 'steer_ui_test',
                      experiment_id: 'exp_01_steer',
                      chat_id: 'exp_01_steer',
                      duration: 8.0,
                      artifacts: ['sim.py'],
                      artifacts_list: [{ name: 'sim.py', path: 'C:/tmp/steer_ui_test/experiments/exp_01_steer/sim.py', size: 100 }]
                    }
                  });
                  window.__push({
                    event: 'result',
                    id: 99,
                    result: {
                      type: 'chat',
                      data: {
                        id: 'exp_partial',
                        experiment_id: 'exp_partial',
                        chat_id: 'exp_partial',
                        slug: 'steer_ui_test',
                        project_slug: 'steer_ui_test',
                        prompt: 'Turn 1 original prompt',
                        status: 'complete',
                        conversation_messages: [
                          { role: 'user', content: 'Turn 2 continue' },
                          { role: 'assistant', content: 'Turn 2 reply' },
                          { role: 'user', content: 'Turn 3 check' },
                          { role: 'assistant', content: 'Turn 3 reply' }
                        ],
                        log: [
                          { type: 'user_turn', text: 'Turn 1 original prompt', time: 100, turn: 1 },
                          { type: 'tool', name: 'write_file', args: { path: 'Turn1_design.md' }, status: 'done', time: 101, turn: 1 },
                          { type: 'user_turn', text: 'Turn 2 continue', time: 200, turn: 2 },
                          { type: 'tool', name: 'run_script', args: { path: 'Turn2_sim.py' }, status: 'done', time: 201, turn: 2 },
                          { type: 'user_turn', text: 'Turn 3 check', time: 300, turn: 3 },
                          { type: 'assistant_text', text: 'Turn 3 reply', time: 305, turn: 3 }
                        ]
                      }
                    }
                  });
                }"""
            )
            page.wait_for_timeout(400)
            loaded_bubbles = [b.strip() for b in page.locator("#chat .u .bub").all_inner_texts()]
            assert loaded_bubbles == ["Turn 1 original prompt", "Turn 2 continue", "Turn 3 check"]
            # Expand both turn activity groups and verify chronological turn alignment
            for gbtn in page.locator("#chat .m.grp .gh").all():
                gbtn.click()
            page.wait_for_timeout(150)
            full_chat = page.locator("#chat").inner_text()
            idx_t1 = full_chat.index("Turn 1 original prompt")
            idx_s1 = full_chat.index("Turn1_design.md")
            idx_t2 = full_chat.index("Turn 2 continue")
            idx_s2 = full_chat.index("Running Script")
            idx_t3 = full_chat.index("Turn 3 check")
            idx_a3 = full_chat.index("Turn 3 reply")
            assert idx_t1 < idx_s1 < idx_t2 < idx_s2 < idx_t3 < idx_a3
            assert errors == []
            browser.close()
    finally:
        srv.shutdown()


def test_mid_generation_chat_switching_and_followup_isolation():
    """Switching between world_setup and a running exp_* follow-up keeps each chat isolated and preserves history."""
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import socket

    playwright_sync = pytest.importorskip("playwright.sync_api")
    dist_dir = Path(__file__).resolve().parent.parent / "out" / "renderer"
    if not (dist_dir / "index.html").is_file():
        pytest.skip("out/renderer not built")

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = partial(QuietHandler, directory=str(dist_dir))
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    try:
        with playwright_sync.sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as exc:
                pytest.skip(f"Playwright Chromium unavailable: {exc}")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(
                """
                (() => {
                  let cb = null;
                  window.__push = (m) => cb && cb(m);
                  const WORLD_CHAT = {
                    id: 'world_setup',
                    experiment_id: 'world_setup',
                    chat_id: 'world_setup',
                    slug: 'rj_switch',
                    project_slug: 'rj_switch',
                    is_world: true,
                    title: 'World: Drop Rig',
                    prompt: 'Build 10m drop arena',
                    status: 'complete',
                    log: [],
                    answer: { summary: '# Drop Rig Environment\\nHeight: 10 m bay with reference markers.' },
                    text: '# Drop Rig Environment\\nHeight: 10 m bay with reference markers.',
                    conversation_messages: [{ role: 'user', content: 'Build 10m drop arena' }],
                    artifacts: ['design.md', 'world.xml'],
                    artifacts_list: [{ name: 'design.md', path: 'C:/tmp/rj_switch/design.md', size: 200 }],
                  };
                  const EXP_CHAT = {
                    id: 'exp_01_action',
                    experiment_id: 'exp_01_action',
                    chat_id: 'exp_01_action',
                    slug: 'rj_switch',
                    project_slug: 'rj_switch',
                    is_world: false,
                    title: '10m Jello Drop',
                    prompt: 'Build 10m drop arena',
                    status: 'complete',
                    conversation_messages: [
                      { role: 'user', content: 'Build 10m drop arena' },
                      { role: 'user', content: 'continue please' },
                      { role: 'assistant', content: 'Baseline drop simulation finished.' },
                      { role: 'user', content: 'why is it low poly?' },
                      { role: 'assistant', content: 'Real-time MuJoCo proxy meshes were used.' },
                    ],
                    log: [
                      { type: 'user_turn', text: 'Build 10m drop arena', turn: 1, time: 100 },
                      { type: 'tool', name: 'write_file', args: { path: 'design.md' }, status: 'done', turn: 1, time: 101 },
                      { type: 'user_turn', text: 'continue please', turn: 2, time: 200 },
                      { type: 'tool', name: 'run_script', args: { path: 'simulation.py' }, status: 'done', turn: 2, time: 201 },
                      { type: 'assistant_text', text: 'Baseline drop simulation finished.', turn: 2, time: 205 },
                      { type: 'user_turn', text: 'why is it low poly?', turn: 3, time: 300 },
                      { type: 'assistant_text', text: 'Real-time MuJoCo proxy meshes were used.', turn: 3, time: 305 },
                    ],
                    artifacts: ['simulation.py'],
                    artifacts_list: [{ name: 'simulation.py', path: 'C:/tmp/rj_switch/experiments/exp_01_action/simulation.py', size: 300 }],
                  };
                  const PROJECTS = [{
                    slug: 'rj_switch',
                    name: 'rj_switch',
                    prompt: 'Build 10m drop arena',
                    status: 'complete',
                    has_world: true,
                    created: 1700000000,
                    experiments: [EXP_CHAT, WORLD_CHAT],
                    chats: [EXP_CHAT, WORLD_CHAT],
                  }];
                  const emitChat = (expId) => {
                    const data = expId === 'world_setup' ? WORLD_CHAT : EXP_CHAT;
                    setTimeout(() => cb && cb({ event: 'result', id: 50, result: { type: 'chat', data } }), 20);
                  };
                  window.api = new Proxy({
                    getBackendStatus: () => Promise.resolve({ ready: true, projects: PROJECTS }),
                    listProjects: () => Promise.resolve(PROJECTS),
                    getChat: (_proj, expId) => { emitChat(expId); return Promise.resolve(null); },
                    send: (cmd, params) => {
                      if (cmd === 'get_chat') emitChat(params?.experiment_id);
                      if (cmd === 'build') {
                        setTimeout(() => {
                          cb && cb({
                            event: 'build_started',
                            id: 77,
                            data: {
                              slug: 'rj_switch',
                              experiment_id: 'exp_01_action',
                              chat_id: 'exp_01_action',
                              resumed: true,
                              prompt: params?.prompt || 'can you do the blender render now',
                              experiment_prompt: 'Build 10m drop arena',
                              project_dir: 'C:/tmp/rj_switch',
                              experiment_path: 'C:/tmp/rj_switch/experiments/exp_01_action',
                            },
                          });
                          cb && cb({
                            event: 'user_turn',
                            data: { prompt: params?.prompt || 'can you do the blender render now', turn: 4, time: 400 },
                          });
                          cb && cb({
                            event: 'tool_call',
                            data: { call_id: 'c_blend', name: 'run_script', args: { path: 'render_blender.py' }, turn: 4, time: 401 },
                          });
                        }, 20);
                      }
                      return Promise.resolve(1);
                    },
                    getComputeConfig: () => Promise.resolve({ configured: false, policy: 'device' }),
                    onBackendMessage: (fn) => { cb = fn; return () => { cb = null; }; },
                    removeAllBackendListeners: () => { cb = null; },
                  }, { get: (t, k) => (k in t ? t[k] : () => Promise.resolve(null)) });
                })();
                """
            )
            page.goto(f"http://127.0.0.1:{port}/index.html")
            page.wait_for_timeout(600)

            # Open project -> lands on exp_01_action
            page.locator(".project-group-header", has_text="rj_switch").click()
            page.wait_for_timeout(400)
            initial_bubbles = [b.strip() for b in page.locator("#chat .u .bub").all_inner_texts()]
            assert initial_bubbles == ["Build 10m drop arena", "continue please", "why is it low poly?"]

            # Send Turn 4 follow-up on exp_01_action (and verify no duplicate bubble even if user_turn echoed)
            page.locator(".box textarea").fill("can you do the blender render now")
            page.locator(".box textarea").press("Enter")
            page.wait_for_timeout(350)
            live_bubbles = [b.strip() for b in page.locator("#chat .u .bub").all_inner_texts()]
            assert live_bubbles == [
                "Build 10m drop arena",
                "continue please",
                "why is it low poly?",
                "can you do the blender render now",
            ]
            assert page.locator("#now").count() == 1
            assert "render_blender.py" in page.locator("#now .lc").inner_text()

            # Switch to world_setup WHILE exp_01_action is still generating Turn 4
            page.locator(".chat-row", has_text="World: Drop Rig").click()
            page.wait_for_timeout(350)
            world_text = page.locator("#chat").inner_text()
            assert "Drop Rig Environment" in world_text
            assert "can you do the blender render now" not in world_text
            assert "To reproduce the run" not in world_text
            assert page.locator("#now .lc").count() == 0

            # Switch back to exp_01_action in sidebar -> all 3 prior turns + Turn 4 + live tool must remain intact
            page.locator(".chat-row", has_text="10m Jello Drop").click()
            page.wait_for_timeout(350)
            # Duplicate live user_turn for the already-open Turn 4 must not produce a second Turn 4 bubble
            page.evaluate(
                """() => {
                  window.__push({ event: 'user_turn', data: { prompt: 'can you do the blender render now', turn: 4, time: 999 } });
                }"""
            )
            page.wait_for_timeout(150)
            restored_bubbles = [b.strip() for b in page.locator("#chat .u .bub").all_inner_texts()]
            assert restored_bubbles == [
                "Build 10m drop arena",
                "continue please",
                "why is it low poly?",
                "can you do the blender render now",
            ]
            assert page.locator("#now").count() == 1
            assert "render_blender.py" in page.locator("#now .lc").inner_text()
            assert "Baseline drop simulation finished." in page.locator("#chat").inner_text()

            # Also verify View Live Progress banner from + New experiment restores everything cleanly
            page.locator(".new-chat-btn").click()
            page.wait_for_timeout(300)
            assert page.locator(".background-generating-banner").count() == 1
            page.locator(".background-generating-banner").click()
            page.wait_for_timeout(350)
            banner_bubbles = [b.strip() for b in page.locator("#chat .u .bub").all_inner_texts()]
            assert banner_bubbles == restored_bubbles

            # Verify status='stopped' and status='error' render cleanly without 'Finished in' or stale report fallback
            page.evaluate(
                """() => {
                  window.__push({ event: 'cancelled', data: { slug: 'rj_switch', experiment_id: 'exp_01_action', chat_id: 'exp_01_action' } });
                }"""
            )
            page.wait_for_timeout(150)
            page.evaluate(
                """() => {
                  window.__push({
                    event: 'result',
                    id: 101,
                    result: {
                      type: 'chat',
                      data: {
                        id: 'exp_02_stopped',
                        experiment_id: 'exp_02_stopped',
                        chat_id: 'exp_02_stopped',
                        slug: 'rj_switch',
                        project_slug: 'rj_switch',
                        status: 'stopped',
                        prompt: 'Build 10m drop arena',
                        answer: { summary: '# Old Stale Report\\nShould not stamp below failed turn 2.' },
                        conversation_messages: [
                          { role: 'user', content: 'Build 10m drop arena' },
                          { role: 'assistant', content: 'Turn 1 done.' },
                          { role: 'user', content: 'Cancelled turn 2' }
                        ],
                        log: [
                          { type: 'user_turn', text: 'Build 10m drop arena', turn: 1, time: 100 },
                          { type: 'assistant_text', text: 'Turn 1 done.', turn: 1, time: 105 },
                          { type: 'user_turn', text: 'Cancelled turn 2', turn: 2, time: 200 }
                        ],
                        artifacts: ['report.md'],
                        artifacts_list: [{ name: 'report.md', path: 'C:/tmp/rj_switch/experiments/exp_02_stopped/report.md', size: 100 }]
                      }
                    }
                  });
                }"""
            )
            page.wait_for_timeout(200)
            stopped_txt = page.locator("#chat").inner_text()
            assert "Stopped. Everything produced so far is kept." in stopped_txt
            assert "Finished in" not in stopped_txt
            assert "Old Stale Report" not in stopped_txt

            page.evaluate(
                """() => {
                  window.__push({
                    event: 'result',
                    id: 102,
                    result: {
                      type: 'chat',
                      data: {
                        id: 'exp_03_error',
                        experiment_id: 'exp_03_error',
                        chat_id: 'exp_03_error',
                        slug: 'rj_switch',
                        project_slug: 'rj_switch',
                        status: 'error',
                        error: 'Provider HTTP 401',
                        prompt: 'Build 10m drop arena',
                        answer: { summary: '# Old Stale Report\\nShould not stamp below failed turn 2.' },
                        conversation_messages: [
                          { role: 'user', content: 'Build 10m drop arena' },
                          { role: 'assistant', content: 'Turn 1 done.' },
                          { role: 'user', content: 'Errored turn 2' }
                        ],
                        log: [
                          { type: 'user_turn', text: 'Build 10m drop arena', turn: 1, time: 100 },
                          { type: 'assistant_text', text: 'Turn 1 done.', turn: 1, time: 105 },
                          { type: 'user_turn', text: 'Errored turn 2', turn: 2, time: 200 }
                        ],
                        artifacts: ['report.md'],
                        artifacts_list: [{ name: 'report.md', path: 'C:/tmp/rj_switch/experiments/exp_03_error/report.md', size: 100 }]
                      }
                    }
                  });
                }"""
            )
            page.wait_for_timeout(200)
            err_txt = page.locator("#chat").inner_text()
            assert "Provider HTTP 401" in err_txt
            assert "Finished in" not in err_txt
            assert "Old Stale Report" not in err_txt
            assert errors == []
            browser.close()
    finally:
        srv.shutdown()
