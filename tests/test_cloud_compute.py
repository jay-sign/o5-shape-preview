"""End-to-end tests for BYOC compute config, safe bundles, Remote Worker, Kaggle driver, and gating."""
from __future__ import annotations

import json
from pathlib import Path
import threading
from types import SimpleNamespace
import zipfile

import pytest

from cloud_worker.server import create_app_server
from tools.compute.config import (
    clear_provider,
    encode_pairing_string,
    load_config,
    masked_config,
    parse_pairing_string,
    save_config,
    test_connection as probe_connection,
)
from tools.compute.gate import decide_compute, get_effective_policy, run_cloud_job
from tools.compute.kaggle_backend import KaggleBackend
from tools.compute.remote_backend import RemoteWorkerBackend
from tools.compute.safe_zip import pack_job_bundle, unpack_zip_safe


def test_default_policy_is_device_when_unconfigured(tmp_path: Path):
    cfg = load_config(tmp_path)
    assert cfg["active_provider"] == "none"
    assert cfg["policy"] == "device"
    masked = masked_config(cfg)
    assert masked["configured"] is False
    assert masked["policy"] == "device"

    # Even attempting to force policy="cloud" without credentials clamps to device
    saved = save_config({"policy": "cloud"}, base_dir=tmp_path)
    assert saved["active_provider"] == "none"
    assert saved["policy"] == "device"
    ctx = SimpleNamespace(compute_config_dir=tmp_path, compute_policy="cloud")
    assert get_effective_policy(ctx) == "device"
    assert decide_compute(ctx, job_label="Render") == "local"


def test_pairing_string_and_masked_secret_lifecycle(tmp_path: Path):
    code = encode_pairing_string("https://worker.example.com:8420/", "tok_abc1234567", "A100")
    assert code.startswith("o5w://")
    url, tok, lbl = parse_pairing_string(code)
    assert url == "https://worker.example.com:8420"
    assert tok == "tok_abc1234567"
    assert lbl == "A100"

    saved = save_config(
        {"active_provider": "remote", "policy": "ask", "remote": {"pairing": code}},
        base_dir=tmp_path,
    )
    assert saved["active_provider"] == "remote"
    assert saved["policy"] == "ask"
    masked = masked_config(saved)
    assert masked["configured"] is True
    assert masked["remote"]["has_token"] is True
    assert "abc1234567" not in masked["remote"]["token_hint"]

    # Updating policy does not erase existing secret when token is omitted
    updated = save_config({"policy": "cloud", "remote": {"url": url}}, base_dir=tmp_path)
    assert updated["policy"] == "cloud"
    assert updated["remote"]["token"] == "tok_abc1234567"

    # Invalid pairing returns error dict safely from test_connection
    res = probe_connection({"active_provider": "remote", "remote": {"pairing": "o5w://!!!bad"}}, base_dir=tmp_path)
    assert res["ok"] is False
    assert res["error"]

    # Clear restores clean unconfigured 'device' state
    cleared = clear_provider("all", base_dir=tmp_path)
    assert cleared["active_provider"] == "none"
    assert cleared["policy"] == "device"


def test_kaggle_config_preserves_key_on_accelerator_change(tmp_path: Path):
    save_config(
        {
            "active_provider": "kaggle",
            "policy": "ask",
            "kaggle": {"username": "jay_user", "key": "KGAT_secret_9876", "accelerator": "NvidiaTeslaT4"},
        },
        base_dir=tmp_path,
    )
    updated = save_config(
        {"active_provider": "kaggle", "kaggle": {"username": "jay_user", "accelerator": "NvidiaTeslaP100"}},
        base_dir=tmp_path,
    )
    assert updated["kaggle"]["key"] == "KGAT_secret_9876"
    assert updated["kaggle"]["accelerator"] == "NvidiaTeslaP100"
    assert masked_config(updated)["kaggle"]["has_key"] is True


def test_safe_zip_blocks_path_traversal(tmp_path: Path):
    src_dir = tmp_path / "src"
    (src_dir / "__pycache__").mkdir(parents=True)
    (src_dir / "__pycache__" / "junk.pyc").write_bytes(b"pyc")
    (src_dir / "keep.txt").write_text("ok", encoding="utf-8")

    bundle = tmp_path / "bundle.zip"
    pack_job_bundle(bundle, dirs={"data": src_dir}, bytes_map={"meta.json": b"{}"})

    dest = tmp_path / "out"
    files = unpack_zip_safe(bundle, dest)
    assert "data/keep.txt" in files
    assert "meta.json" in files
    assert not any("junk.pyc" in f for f in files)

    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../escape.txt", "pwned")
    with pytest.raises(ValueError):
        unpack_zip_safe(evil, tmp_path / "evil_out")


def test_decide_compute_ask_and_cloud_policies(tmp_path: Path):
    save_config(
        {
            "active_provider": "remote",
            "policy": "ask",
            "remote": {"url": "http://127.0.0.1:9999", "label": "Studio GPU"},
        },
        base_dir=tmp_path,
    )
    asked: list[tuple[str, dict]] = []

    def ask_cloud(prompt, **kwargs):
        asked.append((prompt, kwargs))
        return "Send to cloud (Studio GPU)"

    ctx = SimpleNamespace(compute_config_dir=tmp_path, compute_policy="ask", ask_user=ask_cloud)
    assert decide_compute(ctx, job_label="Render 1080p") == "cloud"
    assert asked and asked[0][1].get("is_heavy") is True and asked[0][1].get("msg_type") == "compute"

    ctx_local = SimpleNamespace(
        compute_config_dir=tmp_path,
        compute_policy="ask",
        ask_user=lambda *_a, **_kw: "Run on this device",
    )
    assert decide_compute(ctx_local, job_label="Render 1080p") == "local"

    ctx_device = SimpleNamespace(compute_config_dir=tmp_path, compute_policy="device", ask_user=ask_cloud)
    assert decide_compute(ctx_device, job_label="Render 1080p") == "local"


def test_live_remote_worker_end_to_end_experiment_exec(tmp_path: Path):
    work_root = tmp_path / "worker_jobs"
    srv, _mgr = create_app_server(
        host="127.0.0.1",
        port=0,
        token="secret-worker-tok",
        label="LocalTestGPU",
        work_root=work_root,
    )
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        bad_backend = RemoteWorkerBackend(url=base_url, token="wrong")
        assert bad_backend.health()["ok"] is False

        appdata = tmp_path / "appdata"
        save_config(
            {
                "active_provider": "remote",
                "policy": "cloud",
                "remote": {"url": base_url, "token": "secret-worker-tok", "label": "LocalTestGPU"},
            },
            base_dir=appdata,
        )
        hc = probe_connection(base_dir=appdata)
        assert hc["ok"] is True
        assert hc["label"] == "LocalTestGPU"

        # Prepare minimal sandboxed simulation.py + evaluations.json
        job_inputs = tmp_path / "inputs"
        job_inputs.mkdir()
        sim_py = job_inputs / "simulation.py"
        sim_py.write_text(
            "def evaluate(candidate, scenario, seed, run):\n"
            "    score = float(candidate.get('x', 1)) + float(seed)\n"
            "    run.metric('score', score)\n"
            "    art = run.experiment_dir / 'artifacts' / f'note_{seed}.txt'\n"
            "    art.parent.mkdir(parents=True, exist_ok=True)\n"
            "    art.write_text(f'score={score}', encoding='utf-8')\n"
            "    run.attach('note', art)\n",
            encoding="utf-8",
        )
        evals_json = job_inputs / "evaluations.json"
        evals_json.write_text(
            json.dumps([
                {"candidate": {"x": 2}, "scenario": {}, "seed": 1, "candidate_id": "c1", "scenario_id": "s1"},
                {"candidate": {"x": 4}, "scenario": {}, "seed": 2, "candidate_id": "c2", "scenario_id": "s1"},
            ]),
            encoding="utf-8",
        )

        exp_dir = tmp_path / "exp"
        art_dir = tmp_path / "exp_art"
        events: list[tuple[str, str]] = []

        class _Reporter:
            def tool_started(self, cid, name, data=None):
                events.append(("started", name))

            def tool_finished(self, cid, name, result=None, error=None):
                events.append(("finished", name))

            def step_progress(self, **kw):
                events.append(("progress", str(kw.get("detail") or "")))

        ctx = SimpleNamespace(
            compute_config_dir=appdata,
            compute_policy="cloud",
            reporter=_Reporter(),
            is_cancelled=lambda: False,
        )
        res = run_cloud_job(
            ctx,
            exp_dir=exp_dir,
            artifacts_dir=art_dir,
            job_type="experiment_exec",
            manifest={"budget": {"max_runs": 5, "max_wall_clock_s": 60}},
            input_files={"simulation.py": sim_py, "evaluations.json": evals_json},
            step_label="Sweep test",
            timeout_s=45.0,
        )
        assert res["ok"] is True, res
        assert "runs.jsonl" in res["files"]
        assert (art_dir / "runs.jsonl").is_file()
        lines = [ln for ln in (art_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert len(lines) == 2
        assert all(json.loads(ln)["status"] == "succeeded" for ln in lines)
        assert (art_dir / "note_1.txt").is_file() and (art_dir / "note_2.txt").is_file()
        assert (exp_dir / "cloud_jobs.json").is_file()
        assert ("started", "submit_cloud_job") in events
        assert ("finished", "poll_cloud_job") in events
    finally:
        srv.shutdown()
        srv.server_close()


def test_kaggle_backend_mocked_flow(monkeypatch, tmp_path: Path):
    import tools.compute.kaggle_backend as kb

    art_zip_bytes_holder: dict[str, bytes] = {}
    out_zip_src = tmp_path / "kaggle_art_src"
    out_zip_src.mkdir()
    (out_zip_src / "render.mp4").write_bytes(b"mp4bytes")
    out_zip = tmp_path / "k_art.zip"
    pack_job_bundle(out_zip, files={"render.mp4": out_zip_src / "render.mp4"})
    art_zip_bytes_holder["data"] = out_zip.read_bytes()

    captured: dict[str, object] = {}

    class _Resp:
        def __init__(self, status_code=200, json_data=None, content=b"", headers=None):
            self.status_code = status_code
            self._json = json_data
            self.content = content
            self.headers = headers or {"Content-Type": "application/json"}
            self.text = ""
            self.ok = status_code < 400

        def json(self):
            return self._json

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

        def iter_content(self, chunk_size=65536):
            yield self.content

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_get(url, **kwargs):
        if url.endswith("/competitions/list"):
            return _Resp(200, [])
        if url.endswith("/datasets/view/jay/o5-shape-job-input"):
            return _Resp(404, {})
        if url.endswith("/kernels/status"):
            return _Resp(200, {"status": "complete"})
        if url.endswith("/kernels/output"):
            return _Resp(
                200,
                json_data={"files": [{"fileName": "artifacts.zip", "url": "https://cdn.example/art.zip"}]},
                headers={"Content-Type": "application/json"},
            )
        if url == "https://cdn.example/art.zip":
            return _Resp(200, content=art_zip_bytes_holder["data"], headers={"Content-Type": "application/zip"})
        raise AssertionError(f"Unexpected GET {url}")

    def fake_post(url, **kwargs):
        if url.endswith("/blobs/upload"):
            return _Resp(200, {"createUrl": "https://upload.example/blob", "token": "blob-tok"})
        if url.endswith("/datasets/create/new"):
            return _Resp(200, {"id": "ds-1", "status": "Ok"})
        if url.endswith("/kernels/push"):
            captured["kernel_payload"] = kwargs.get("json")
            return _Resp(200, {"ref": "jay/o5-shape-compute-runner"})
        raise AssertionError(f"Unexpected POST {url}")

    def fake_put(url, **kwargs):
        assert url == "https://upload.example/blob"
        return _Resp(200, {})

    monkeypatch.setattr(kb.requests, "get", fake_get)
    monkeypatch.setattr(kb.requests, "post", fake_post)
    monkeypatch.setattr(kb.requests, "put", fake_put)
    monkeypatch.setattr(kb.time, "sleep", lambda _s: None)

    backend = KaggleBackend(username="jay", key="KGAT_abc", accelerator="NvidiaTeslaP100")
    hc = backend.health()
    assert hc["ok"] is True
    assert hc["capabilities"]["gpu"] == "P100 GPU"

    job_zip = tmp_path / "in_job.zip"
    pack_job_bundle(job_zip, bytes_map={"manifest.json": b'{"job_type":"bpy_render_replay","job_id":"j1"}'})
    jid = backend.submit(job_zip, {"job_id": "j1", "job_type": "bpy_render_replay"})
    assert jid == "j1"
    assert captured["kernel_payload"]["machineShape"] == "NvidiaTeslaP100"
    assert captured["kernel_payload"]["enableGpu"] is True

    staged_kaggle_zip = tmp_path / "job_kaggle.o5bundle"
    with zipfile.ZipFile(staged_kaggle_zip) as zf:
        names = set(zf.namelist())
        assert "tools/compute/runner_entry.py" in names
        assert "tools/script_guard.py" in names

    assert backend.poll("j1")["status"] == "done"
    dest = tmp_path / "dl"
    extracted = backend.download("j1", dest, tmp_path / "dl.zip")
    assert "render.mp4" in extracted
    assert (dest / "render.mp4").read_bytes() == b"mp4bytes"


def test_bundle_remote_runtime_fallback_for_packaged_app(tmp_path: Path, monkeypatch):
    import build_backend
    import tools.compute.kaggle_backend as kb

    bundle_dir = tmp_path / "bundle"
    (bundle_dir / "tools" / "compute" / "generators").mkdir(parents=True)
    (bundle_dir / "tools" / "compute" / "runner_entry.py").write_text("# runner\n", encoding="utf-8")
    (bundle_dir / "tools" / "compute" / "kaggle_backend.py").write_text("# kb\n", encoding="utf-8")
    (bundle_dir / "tools" / "compute" / "generators" / "skip.py").write_text("# heavy\n", encoding="utf-8")
    (bundle_dir / "tools" / "script_guard.py").write_text("# guard\n", encoding="utf-8")
    (bundle_dir / "atomic_io.py").write_text("# io\n", encoding="utf-8")

    build_backend.bundle_remote_runtime(bundle_dir)
    runtime_zip = bundle_dir / "tools" / "compute" / "remote_runtime.zip"
    assert runtime_zip.is_file()

    # Simulate compiled .pyc-only packaged bundle by deleting raw .py sources
    for py_file in bundle_dir.rglob("*.py"):
        py_file.unlink()

    job_zip = tmp_path / "job.zip"
    pack_job_bundle(job_zip, bytes_map={"manifest.json": b'{"job_type":"experiment_exec","job_id":"j2"}'})

    out_zip = tmp_path / "job_kaggle.o5bundle"
    monkeypatch.setattr(kb, "__file__", str(bundle_dir / "tools" / "compute" / "kaggle_backend.py"))
    backend = KaggleBackend(username="jay", key="KGAT_abc")
    backend._package_with_runtime(job_zip, out_zip)

    with zipfile.ZipFile(out_zip) as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "tools/compute/runner_entry.py" in names
        assert "tools/script_guard.py" in names
        assert "atomic_io.py" in names
        assert "tools/compute/generators/skip.py" not in names
        assert "tools/compute/remote_runtime.zip" not in names


def test_json_reporter_ask_question_preserves_heavy_metadata():
    import server

    recorded = []
    emitted = []
    rep = server.JsonReporter.__new__(server.JsonReporter)
    rep._add = lambda entry, call_id=None: recorded.append((entry, call_id))
    rep._emit = lambda event, data: emitted.append((event, data))

    q_data = {
        "id": "q_cloud_1",
        "type": "compute",
        "isHeavy": True,
        "remember": True,
        "question": "Send heavy simulation to cloud GPU?",
        "options": [{"t": "Run on cloud"}, {"t": "Run on my device"}],
    }
    rep.ask_question(q_data)

    assert len(recorded) == 1
    entry, call_id = recorded[0]
    assert call_id == "q_cloud_1"
    assert entry["type"] == "ask"
    assert entry["msg_type"] == "compute"
    assert entry["isHeavy"] is True
    assert entry["remember"] is True
    assert emitted == [("ask_question", q_data)]


def test_runner_entry_rl_train_resolves_world_dir_layout(tmp_path: Path, monkeypatch):
    import sys
    import types
    import tools.compute.runner_entry as runner_entry

    job_dir = tmp_path / "job"
    out_dir = tmp_path / "out"
    (job_dir / "world").mkdir(parents=True)
    out_dir.mkdir(parents=True)
    expected_xml = job_dir / "world" / "world.xml"
    expected_xml.write_text("<mujoco/>", encoding="utf-8")

    seen_xmls = []

    class FakeEnv:
        def __init__(self, xml_path, **_kw):
            seen_xmls.append(Path(xml_path))

        def close(self):
            pass

    class FakeRLTask:
        def __init__(self, task, factory):
            self._env = factory()

        def train(self, **_kw):
            return SimpleNamespace(policy=SimpleNamespace(save=lambda _p: None), history={"returns": []})

        def evaluate(self, _policy, seeds=None):
            return SimpleNamespace(summary={"mean_return": 1.0, "n_seeds": len(seeds or [])})

    fake_agentforge = types.ModuleType("agentforge")
    fake_agentforge.AutoMuJoCoEnv = FakeEnv
    fake_agentforge.DomainRandomizationConfig = lambda **kw: kw
    fake_agentforge.PointNavigation = object
    fake_agentforge.RLTask = FakeRLTask
    fake_agentforge.record_rollout_replay = lambda *_a, **_kw: None

    fake_mpl = types.ModuleType("matplotlib")
    fake_mpl.use = lambda *_a, **_kw: None
    monkeypatch.setitem(sys.modules, "agentforge", fake_agentforge)
    monkeypatch.setitem(sys.modules, "matplotlib", fake_mpl)
    monkeypatch.setitem(sys.modules, "matplotlib.pyplot", types.ModuleType("matplotlib.pyplot"))

    res = runner_entry._run_rl_train(
        job_dir,
        out_dir,
        {"task": "project_world", "algorithm": "PPO", "timesteps": 100},
        lambda **_kw: None,
    )
    assert res["ok"] is True
    assert seen_xmls == [expected_xml, expected_xml]
