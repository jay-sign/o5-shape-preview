import numpy as np
import pytest

from project import Project
from shape.utils.blend_to_mujoco import terrain
from shape.utils.blend_to_mujoco.converter import BlendToMuJoCo, ConversionError, ERROR_PREFIX
from workflows import _world_service as ws


def grid(n=20, size=50.0, fn=lambda X, Y: np.sin(X / 10) * 5):
    xs = np.linspace(-size, size, n)
    X, Y = np.meshgrid(xs, xs)
    v = np.c_[X.ravel(), Y.ravel(), fn(X, Y).ravel()]
    t = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            t += [[a, a + 1, a + n], [a + 1, a + n + 1, a + n]]
    return v, np.array(t)


@pytest.fixture
def no_bvh(monkeypatch):
    def boom(*a, **k):
        raise ImportError("no bvh")
    monkeypatch.setattr(terrain, "make_bvh", boom)


def test_heightfield_raster_path_samples_surface(no_bvh):
    v, t = grid()
    hf = terrain.build_heightfield(v, t, 64)
    assert not hf.flat and hf.miss_fraction == 0
    assert abs(hf.z_max - 5) < 0.6 and abs(hf.z_min + 5) < 0.6


def test_heightfield_ignores_nan_vertices(no_bvh):
    v, t = grid()
    v[7] = np.nan
    hf = terrain.build_heightfield(v, t, 64)
    assert np.isfinite(hf.data).all()


def test_degenerate_footprint_has_clear_error(no_bvh):
    v, t = grid()
    v[:, 1] *= 1e-9
    with pytest.raises(terrain.TerrainSampleError, match="degenerate"):
        terrain.build_heightfield(v, t, 64)


def test_vertical_mesh_has_clear_error(no_bvh):
    v, t = grid()
    v[:, [1, 2]] = v[:, [2, 1]]
    with pytest.raises(terrain.TerrainSampleError, match="vertical or folded"):
        terrain.build_heightfield(v, t, 64)


def test_all_nonfinite_mesh_rejected(no_bvh):
    v, t = grid()
    v[:] = np.nan
    with pytest.raises(terrain.TerrainSampleError, match="finite"):
        terrain.build_heightfield(v, t, 64)


def test_conversion_error_parses_structured_and_bpy_missing():
    e = ConversionError.from_output(1, ["x\n", ERROR_PREFIX + '{"type": "ValueError", "message": "boom", "stage": ""}\n'])
    assert e.summary == "ValueError: boom"
    e = ConversionError.from_output(1, ["ModuleNotFoundError: No module named 'bpy'\n"])
    assert "bpy" in e.summary and e.stage == "bpy-missing"
    e = ConversionError.from_output(3, ["", "something odd\n"])
    assert "code 3" in e.summary and "something odd" in e.summary


def test_unsampleable_terrain_demotes_instead_of_aborting(monkeypatch):
    from shape.utils.blend_to_mujoco import converter as cv

    class Plan:
        geoms = [1]
        method = "decompose"
        info = {}

    monkeypatch.setattr(cv, "plan_collision", lambda *a, **k: Plan())
    c = BlendToMuJoCo.__new__(BlendToMuJoCo)
    c.quality = "fast"
    v, t = grid(6)

    class It:
        name = "Hill"
        hf = None
        tiles = []
        role = "terrain"
        notes = []
        class mesh:
            tris = t

    warnings = []
    c._demote_terrain(It, v, warnings, "heightfield sampling failed (x)")
    assert It.role == "static" and It.tiles and warnings

    It.tiles, It.role = [], "terrain"
    It.mesh = type("M", (), {"tris": np.zeros((0, 3), int)})
    c._demote_terrain(It, v, warnings, "heightfield sampling failed (x)")
    assert It.role == "decor" and "visual-only" in warnings[-1]


def _fail(monkeypatch, exc):
    import shape.utils.blend_to_mujoco as pkg

    class Boom:
        def __init__(self, *a, **k): pass
        def convert(self):
            raise exc

    monkeypatch.setattr(pkg, "BlendToMuJoCo", Boom)


class Rep:
    def __init__(self):
        self.msgs = []
    def warning(self, m):
        self.msgs.append(m)


def test_failed_import_restores_world_records_failure_and_warns(tmp_path, monkeypatch):
    pr = Project(tmp_path / "p")
    pr.world_xml.write_text("<mujoco model='old'/>")
    blend = tmp_path / "in.blend"
    blend.write_bytes(b"blend-v1")
    _fail(monkeypatch, ConversionError("terrain broke", stage="collision", log_tail="tail"))
    rep = Rep()
    out = ws.import_blend(pr, rep, blend)
    assert out["success"] is False and "terrain broke" in out["error"]
    assert pr.world_xml.read_text() == "<mujoco model='old'/>"
    assert any("terrain broke" in m for m in rep.msgs)
    assert ws.previous_conversion_failure(pr, blend) is not None
    blend.write_bytes(b"blend-v2")                      # a changed file is retried
    assert ws.previous_conversion_failure(pr, blend) is None


def test_cancelled_import_is_not_recorded(tmp_path, monkeypatch):
    pr = Project(tmp_path / "p")
    blend = tmp_path / "in.blend"
    blend.write_bytes(b"x")
    _fail(monkeypatch, RuntimeError("Conversion cancelled by user."))
    out = ws.import_blend(pr, Rep(), blend)
    assert out["success"] is False and out["cancelled"] is True
    assert ws.previous_conversion_failure(pr, blend) is None


def test_history_is_pruned(tmp_path):
    pr = Project(tmp_path / "p")
    root = pr.world_history_dir
    for i in range(12):
        (root / f"before-2026010{i:02d}-000000").mkdir(parents=True)
    ws.prune_world_history(pr, keep=5)
    assert len(list(root.iterdir())) == 5


def test_server_reporter_exposes_all_warning_names():
    import server
    for name in ("warning", "warn", "log_warning"):
        assert callable(getattr(server.JsonReporter, name))


def _converter_with_child(tmp_path, monkeypatch, code, reporter=None):
    import subprocess, sys
    from shape.utils.blend_to_mujoco import converter as cv
    blend = tmp_path / "w.blend"
    blend.write_bytes(b"x")
    real = subprocess.Popen

    def fake(cmd, **kw):
        return real([sys.executable, "-u", "-c", code], **kw)

    monkeypatch.setattr(cv.subprocess, "Popen", fake)
    c = BlendToMuJoCo(blend, tmp_path / "out", quality="fast", reporter=reporter, cache=False)
    return c, tmp_path / "out" / "scene.xml", cv


def test_subprocess_failure_is_structured(tmp_path, monkeypatch):
    code = ("print('[blend2mujoco] building collision for 3 bodies (2 unique shapes)');"
            "print('[blend2mujoco]   My.Mesh-1: box');"
            "print('[blend2mujoco][error] {\"type\": \"ValueError\", \"message\": \"bad terrain\", \"stage\": \"\"}');"
            "raise SystemExit(1)")

    class R:
        calls = []
        def phase_progress(self, phase, note="", detail="", progress=None):
            self.calls.append((phase, detail, progress))

    r = R()
    c, xml, cv = _converter_with_child(tmp_path, monkeypatch, code, r)
    c.progress_phase = "Compile Physics"
    with pytest.raises(ConversionError) as ei:
        c.convert(in_subprocess=True)
    assert ei.value.summary == "ValueError: bad terrain"
    assert any(p == "Compile Physics" and "My.Mesh-1" in d and "1 of 2" in d for p, d, _ in r.calls)


def test_silent_child_is_stopped_by_stall_watchdog(tmp_path, monkeypatch):
    monkeypatch.setenv("O5_BLEND_STALL_SECONDS", "1")
    c, xml, cv = _converter_with_child(tmp_path, monkeypatch, "import time; time.sleep(30)")
    with pytest.raises(ConversionError) as ei:
        c.convert(in_subprocess=True)
    assert ei.value.stage == "stalled"


def test_stall_limit_default_is_generous(monkeypatch):
    from shape.utils.blend_to_mujoco.converter import _stall_seconds
    monkeypatch.delenv("O5_BLEND_STALL_SECONDS", raising=False)
    assert _stall_seconds() >= 1800
    monkeypatch.setenv("O5_BLEND_STALL_SECONDS", "junk")
    assert _stall_seconds() == 1800
