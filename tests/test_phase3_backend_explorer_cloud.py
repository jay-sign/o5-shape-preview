"""Phase 3 audit tests: server, project_store, kernel, explorer, and cloud compute."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from project_store import ProjectStore


def test_runner_sticky_cancel_reset_and_ask_user_cleanup(tmp_path):
    from shape_tools import runner
    from world import World
    import server as srv_mod

    store = ProjectStore(tmp_path)
    srv = srv_mod.Server()
    srv.store = store

    runner.set_cancelled()
    assert runner.is_cancelled() is True

    emitted = []
    srv._start_build_thread(lambda: None, "run_1", None, 10, lambda m: {"started": False, "error": m})
    assert runner.is_cancelled() is False

    proj = store.create_project("Ask Cleanup Test")
    w = World(Path(proj["path"]))
    orig_emit = w.reporter
    w.reporter = None
    # Trigger cancel concurrently while waiting on ask_user
    t = threading.Timer(0.05, w.cancel)
    t.start()
    try:
        ans = w.ask_user("Continue?", options=["Yes", "No"])
    finally:
        t.join(timeout=2)
        runner.reset_cancelled()
    assert ans == "Cancelled by user."
    assert w._pending_question is None


def test_server_build_and_resume_emit_error_for_experiment_chat(monkeypatch, tmp_path):
    import server as srv_mod

    emitted = []
    monkeypatch.setattr(srv_mod, "emit", lambda payload: emitted.append(payload))
    srv = srv_mod.Server()
    srv.store = ProjectStore(tmp_path)

    r1 = srv._build(101, {"prompt": "", "from_experiment_chat": True})
    assert r1["started"] is False
    assert any(m.get("id") == 101 and m.get("event") == "error" for m in emitted)

    r2 = srv._build(102, {"prompt": "test", "workflow_id": "nonexistent_workflow"})
    assert r2["started"] is False
    assert any(m.get("id") == 102 and m.get("event") == "error" for m in emitted)

    r3 = srv._resume_build(103, {"slug": "no_such_project", "from_experiment_chat": True})
    assert r3["started"] is False
    assert any(m.get("id") == 103 and m.get("event") == "error" for m in emitted)


def test_project_store_error_status_traversal_readonly_delete_and_rename(tmp_path):
    store = ProjectStore(tmp_path)
    proj = store.create_project("Test Proj", prompt="drop egg")
    slug = proj["slug"]
    p_dir = Path(proj["path"])
    exp = store.create_experiment(slug, prompt="drop egg", experiment_id="exp_01")
    exp_dir = p_dir / "experiments" / "exp_01"
    store.update(exp_dir, filename="experiment.json", status="error")

    summ = store.experiment_summary(slug, "exp_01")
    assert summ["status"] == "failed"

    with pytest.raises(ValueError):
        store.dir_for("../outside")
    with pytest.raises(ValueError):
        store.dir_for("a/b")
    with pytest.raises(ValueError):
        store.chat_dir_for(slug, "../../evil")
    with pytest.raises(ValueError):
        store.delete_chat(slug, "../evil")

    # External explicit directory remains supported
    ext = tmp_path / "external_proj"
    ext.mkdir()
    assert store.dir_for(str(ext)).resolve() == ext.resolve()

    # Rename propagates slug into experiment/chat manifests
    new_slug = store.rename(slug, "Renamed Project")
    assert new_slug and new_slug != slug
    re_exp = json.loads((store.dir_for(new_slug) / "experiments" / "exp_01" / "experiment.json").read_text(encoding="utf-8"))
    assert re_exp["project_slug"] == new_slug

    # Nested app-owned project with read-only world files deletes cleanly on Windows
    nested = tmp_path / "projects" / "Demos" / "nested_proj"
    (nested / "experiments" / "e1" / "world").mkdir(parents=True)
    store.write(nested, {"name": "nested_proj", "slug": "nested_proj"})
    ro_file = nested / "experiments" / "e1" / "world" / "world.xml"
    ro_file.write_text("<mujoco/>", encoding="utf-8")
    os.chmod(ro_file, stat.S_IREAD)
    try:
        entries = store.list_summaries()
        nested_slug = next(e["slug"] for e in entries if Path(e["path"]).resolve() == nested.resolve())
        action = store.delete(nested_slug)
        assert action == "deleted"
        assert not nested.exists()
    finally:
        if ro_file.exists():
            os.chmod(ro_file, stat.S_IWRITE)


def test_explorer_token_auth_cors_free_port_and_shutdown(tmp_path):
    from explorer.server import Session, create_app
    from explorer.__main__ import _free_port

    proj = tmp_path / "proj"
    proj.mkdir()
    app = create_app(proj, auth_token="secret-token-123")
    client = app.test_client()

    assert client.get("/scene").status_code == 401
    assert client.post("/probe", json={}).status_code == 401
    assert client.get("/scene?token=secret-token-123").status_code == 200
    assert client.get("/health", headers={"X-Explorer-Token": "secret-token-123"}).status_code == 200

    evil = client.get("/scene?token=secret-token-123", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in evil.headers
    assert "Access-Control-Allow-Private-Network" not in evil.headers

    local = client.get("/scene?token=secret-token-123", headers={"Origin": "http://127.0.0.1:5173"})
    assert local.headers.get("Access-Control-Allow-Origin") == "http://127.0.0.1:5173"

    port = _free_port(0)
    assert port > 0

    sess = Session(proj)
    sess.frame_dir.mkdir(parents=True, exist_ok=True)
    (sess.frame_dir / "f.jpg").write_bytes(b"x")
    sess.shutdown()
    assert not sess.frame_dir.exists()


def test_kernel_models_import_without_torch_and_origin_render_windows_safe(monkeypatch, tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    code = (
        "import sys; sys.modules['torch'] = None; "
        "import kernel.models as km; "
        "import tools.surrogates.store as ss; "
        "assert hasattr(km, 'AdaptiveSurrogate')"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(repo_root), capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr

    # Verify origin_render handles non-fork / ThreadPoolExecutor path cleanly and cleans scratch
    import kernel.lab.origin_render as oren

    class DummySeg:
        n = 2

    class DummyCine:
        fps = 2
        total = 4
        segments = [DummySeg(), DummySeg(), DummySeg()]

        def frame(self, i: int) -> Image.Image:
            return Image.new("RGB", (32, 32), (i * 40, 100, 150))

    monkeypatch.setenv("O5_TEMP_DIR", str(tmp_path / "scratch"))
    out_mp4 = tmp_path / "out.mp4"
    poster = tmp_path / "poster.jpg"
    res = oren.render_film(DummyCine(), out_mp4, poster=poster, workers=2)
    assert res["frames"] == 4
    assert res["frames_dir"] is None
    assert out_mp4.is_file() and poster.is_file()
    scratch_left = list((tmp_path / "scratch").glob("origin_frames_*")) if (tmp_path / "scratch").exists() else []
    assert scratch_left == []


def test_cloud_worker_limits_film_data_dir_runner_entry_and_cityflow(monkeypatch, tmp_path):
    from cloud_worker.server import create_app_server
    from tools.compute import runner_entry
    from shape_tools import film

    srv, mgr = create_app_server(host="127.0.0.1", port=0, token="tok", work_root=tmp_path / "cw", max_upload_bytes=64)
    port = srv.server_port
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        import requests
        sess = requests.Session()
        sess.trust_env = False
        r_big = sess.post(
            f"http://127.0.0.1:{port}/jobs",
            headers={"Authorization": "Bearer tok"},
            data=b"x" * 200,
            timeout=5,
        )
        assert r_big.status_code == 413, r_big.text

        r_bad = sess.get(
            f"http://127.0.0.1:{port}/jobs/not-valid-id",
            headers={"Authorization": "Bearer tok"},
            timeout=5,
        )
        assert r_bad.status_code == 400, r_bad.text
    finally:
        srv.shutdown()
        srv.server_close()

    with pytest.raises(ValueError):
        runner_entry._run_bpy_render_replay(tmp_path, tmp_path / "out", {"replay_manifest_rel": "../../etc/passwd"}, lambda **kw: None)

    captured = {}

    class _Exp:
        dir = tmp_path / "exp"
        artifacts_dir = tmp_path / "exp" / "artifacts"

    class _Sess:
        exp = _Exp()
        ctx = None

        def _note(self, _name):
            pass

    (_Exp.dir / "replay_story_0").mkdir(parents=True)
    (_Exp.artifacts_dir).mkdir(parents=True)
    monkeypatch.setattr(film, "save_trajectory", lambda traj, p: Path(p) / "run.json")
    monkeypatch.setattr(film, "_film_preset", lambda s, k: {})
    monkeypatch.setattr(film, "_look", lambda s, a, f: {"ok": True})
    monkeypatch.setattr("tools.compute.gate.decide_compute", lambda *a, **kw: "cloud")

    def _fake_cloud(*a, **kw):
        captured.update(kw)
        return {"ok": True, "result": {"data": {"video": "v.mp4", "artifacts": ["v.mp4"]}}}

    monkeypatch.setattr("tools.compute.gate.run_cloud_job", _fake_cloud)
    res = film.film_trajectory(_Sess(), {}, quality="cinematic", data_dir="replay_story_0", video_name="v.mp4", draft=False)
    assert res["ok"] is True
    assert captured["manifest"]["replay_manifest_rel"] == "replay_story_0/run.json"
    assert "replay_story_0" in captured["input_dirs"]

    bb_src = Path(__file__).resolve().parents[1].joinpath("build_backend.py").read_text(encoding="utf-8")
    kb_src = Path(__file__).resolve().parents[1].joinpath("tools/compute/kaggle_backend.py").read_text(encoding="utf-8")
    assert '"cityflow"' in bb_src and '"cityflow"' in kb_src
