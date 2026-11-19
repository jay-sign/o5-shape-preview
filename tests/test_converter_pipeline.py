"""End-to-end converter run on a synthetic scene (no Blender): the user's failure case, a terrain that cannot be sampled."""
import numpy as np
import pytest

from shape.utils.blend_to_mujoco import converter as cv
from shape.utils.blend_to_mujoco.scene import Instance, MeshData, SceneData

mujoco = pytest.importorskip("mujoco")


def _mesh(key, verts, tris):
    n = len(tris)
    return MeshData(key=key, verts=np.asarray(verts, float), tris=np.asarray(tris, np.int32), corner_uv=None,
                    corner_normals=np.tile(np.array([0, 0, 1], np.float32), (n, 3, 1)),
                    tri_material=np.full(n, -1, np.int32))


def _grid(n, size, fn):
    xs = np.linspace(-size, size, n)
    X, Y = np.meshgrid(xs, xs)
    v = np.c_[X.ravel(), Y.ravel(), fn(X, Y).ravel()]
    t = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            t += [[a, a + 1, a + n], [a + 1, a + n + 1, a + n]]
    return v, t


def _box(sx, sy, sz):
    v = np.array([[x, y, z] for x in (-sx, sx) for y in (-sy, sy) for z in (0, 2 * sz)], float)
    t = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    return v, t


def _scene(ridge_verts):
    hv, ht = _grid(24, 60, lambda X, Y: np.sin(X / 15) * 4)
    bv, bt = _box(2, 2, 1.5)
    meshes = {"hill": _mesh("hill", hv, ht), "ridge": _mesh("ridge", *ridge_verts), "house": _mesh("house", bv, bt)}
    q = np.array([1.0, 0, 0, 0])
    inst = [Instance("Village_Hillside", "hill", np.zeros(3), q),
            Instance("Mountain_Ridge_Near", "ridge", np.array([0, 40.0, 0]), q),
            Instance("House_01", "house", np.array([5.0, 5.0, 4.0]), q)]
    return SceneData("t.blend", 1.0, meshes, inst, [], [], [], None, [])


def test_unsampleable_terrain_does_not_abort_the_world(tmp_path, monkeypatch):
    rv, rt = _grid(10, 30, lambda X, Y: Y * 0)         # a vertical sheet in the xz plane, so no xy footprint
    rv = rv[:, [0, 2, 1]]
    rv[:, 2] = np.tile(np.linspace(0, 12, 10), 10)
    monkeypatch.setattr(cv, "extract_scene", lambda *a, **k: _scene((rv, rt)))
    blend = tmp_path / "w.blend"
    blend.write_bytes(b"x")
    c = cv.BlendToMuJoCo(blend, tmp_path / "out", quality="fast", validate=False, cache=False, verbose=False)
    res = c.convert(in_subprocess=False)
    assert (tmp_path / "out" / "scene.xml").is_file()
    mujoco.MjModel.from_xml_path(str(res.xml_path))
    warns = " ".join(res.report["warnings"])
    assert "Mountain_Ridge_Near" in warns
    roles = {o["name"]: o["role"] for o in res.report["objects"]}
    assert roles["Village_Hillside"] == "terrain" and roles["Mountain_Ridge_Near"] in ("static", "decor")


def test_generated_model_that_does_not_load_is_a_conversion_error(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<mujoco><worldbody><geom type='mesh' mesh='nope'/></worldbody></mujoco>")
    c = cv.BlendToMuJoCo.__new__(cv.BlendToMuJoCo)
    with pytest.raises(cv.ConversionError, match="could not load"):
        c._check_loads(bad)


def test_object_whose_collision_fails_becomes_visual_only(tmp_path, monkeypatch):
    hv, ht = _grid(8, 20, lambda X, Y: X * 0)
    monkeypatch.setattr(cv, "extract_scene", lambda *a, **k: _scene((hv, ht)))
    real = cv.plan_collision

    def flaky(verts, tris, mode, quality):
        if len(tris) == 12:                           # the house box
            raise RuntimeError("coacd exploded")
        return real(verts, tris, mode, quality)

    monkeypatch.setattr(cv, "plan_collision", flaky)
    blend = tmp_path / "w.blend"
    blend.write_bytes(b"x")
    res = cv.BlendToMuJoCo(blend, tmp_path / "out", quality="fast", validate=False, cache=False,
                           verbose=False).convert(in_subprocess=False)
    mujoco.MjModel.from_xml_path(str(res.xml_path))
    assert any("House_01" in w and "visual-only" in w for w in res.report["warnings"])
    assert {o["name"]: o["role"] for o in res.report["objects"]}["House_01"] == "decor"
