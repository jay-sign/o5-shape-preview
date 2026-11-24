"""A workflow asks for the world form it needs; the form is made on demand or the refusal explains itself."""
import pytest

from kernel import world_forms as wf
from project import Project

MJCF = '<mujoco model="w"><worldbody><geom name="floor" type="plane" size="5 5 0.1"/></worldbody></mujoco>'


def _project(tmp_path):
    return Project(tmp_path / "p")


def test_aliases_and_unknown_form():
    assert wf.normalise("mujoco") == "mjcf" and wf.normalise("blend") == "blender"
    with pytest.raises(ValueError):
        wf.normalise("voxels")


def test_existing_form_is_pinned_per_experiment(tmp_path):
    pr = _project(tmp_path)
    (pr.dir / "world.xml").write_text(MJCF)
    exp = pr.experiment()
    p = exp.world_file("mjcf")
    assert p.read_text() == MJCF and p.parent == exp.world_dir


def test_blender_only_world_is_compiled_when_physics_is_needed(tmp_path, monkeypatch):
    pr = _project(tmp_path)
    (pr.dir / "scene.blend").write_bytes(b"BLENDER")
    calls = []

    def fake(project_dir, reporter):
        calls.append(project_dir)
        (project_dir / "world.xml").write_text(MJCF)

    monkeypatch.setitem(wf._MAKERS, "mjcf", fake)
    exp = pr.experiment()
    assert exp.ensure_world() is not None and calls                       # the physics path asks for mjcf and gets it
    assert (exp.world_dir / "scene.blend").is_file() and (exp.world_dir / "world.xml").is_file()


def test_blender_form_from_blender_only_world(tmp_path):
    pr = _project(tmp_path)
    (pr.dir / "scene.blend").write_bytes(b"BLENDER")
    exp = pr.experiment()
    assert exp.world_file("blender").name == "scene.blend"


def test_unavailable_form_explains_what_exists(tmp_path):
    pr = _project(tmp_path)
    (pr.dir / "world.xml").write_text(MJCF)
    with pytest.raises(wf.WorldFormUnavailable) as e:
        pr.experiment().world_file("blender")
    assert "MuJoCo physics model" in str(e.value) and "Blender scene" in str(e.value)


def test_compile_failure_is_a_clear_refusal(tmp_path, monkeypatch):
    pr = _project(tmp_path)
    (pr.dir / "scene.blend").write_bytes(b"BLENDER")

    def boom(project_dir, reporter):
        raise RuntimeError("no bpy here")

    monkeypatch.setitem(wf._MAKERS, "mjcf", boom)
    exp = pr.experiment()
    assert exp.ensure_world() is None                                   # legacy callers: no simulatable world
    with pytest.raises(wf.WorldFormUnavailable) as e:                   # world_file says why
        exp.world_file("mjcf")
    assert "no bpy here" in str(e.value)


def test_project_without_world_has_no_form(tmp_path):
    pr = _project(tmp_path)
    assert pr.experiment().ensure_world() is None
    with pytest.raises(wf.WorldFormUnavailable):
        pr.experiment().world_file("mjcf")


def test_blender_only_project_is_never_regenerated_and_reports_its_form(tmp_path):
    from project import Project
    from workflows._world_service import ensure_project_world
    pr = Project(tmp_path / "p")
    (pr.dir / "scene.blend").write_bytes(b"BLENDER-fake")

    class Ctx:
        project = pr
        extra = {}
        reporter = None
    assert ensure_project_world(Ctx(), "drop an egg") is False      # would have regenerated (and replaced) the scene before
    assert (pr.dir / "scene.blend").read_bytes() == b"BLENDER-fake"
    assert pr.world_form()["form"] == "blender"


def test_a_physics_only_world_can_be_exported_to_glb(tmp_path):
    import trimesh
    from kernel.world_forms import can_provide, provide
    (tmp_path / "world.xml").write_text('<mujoco><worldbody><geom name="floor" type="plane" size="0 0 .1" rgba="0.2 0.5 0.2 1"/>'
                                        '<body pos="0 0 1"><freejoint/><geom name="ball" type="sphere" size=".3"/></body></worldbody></mujoco>')
    assert can_provide(tmp_path, "gltf")
    p = provide(tmp_path, "gltf")
    assert p.name == "scene.glb" and p.read_bytes()[:4] == b"glTF"
    assert {"floor", "ball"} <= set(trimesh.load(p).geometry)
    assert abs(trimesh.load(p).bounds[1][2] - 1.3) < 1e-3                          # the ball sits at its start pose


def test_exporting_a_world_with_nothing_visible_says_why(tmp_path):
    import pytest
    from kernel.world_forms import WorldFormUnavailable, provide
    (tmp_path / "world.xml").write_text('<mujoco><worldbody><geom type="sphere" size=".1" group="4"/></worldbody></mujoco>')
    with pytest.raises(WorldFormUnavailable, match="no visible geoms"):
        provide(tmp_path, "gltf")
