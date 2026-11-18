from project import Project
from workflows._world_service import create_world
from workflows.base import WorkflowContext


def ctx_for(pr):
    return WorkflowContext(project=pr, experiment=None, reporter=None, cancel_token=lambda: False,
                           ask_user=None, guidance_drainer=None)


def test_failed_regeneration_keeps_previous_world(tmp_path, monkeypatch):
    import shape.environment as env
    pr = Project(tmp_path / "p")
    pr.world_xml.write_text("<mujoco/>")

    class Boom:
        def __init__(self, *a, **k): pass
        def generate(self, prompt):
            pr.world_xml.write_text("half written")
            raise RuntimeError("blender died")

    monkeypatch.setattr(env, "Environment", Boom)
    out = create_world(ctx_for(pr), prompt="x")
    assert out["success"] is False and "blender died" in out["error"]
    assert pr.world_xml.read_text() == "<mujoco/>"


def test_successful_regeneration_leaves_history(tmp_path, monkeypatch):
    import shape.environment as env
    pr = Project(tmp_path / "p")
    pr.world_xml.write_text("<mujoco model='old'/>")

    class Ok:
        used_fallback = False
        def __init__(self, *a, **k): pass
        def generate(self, prompt):
            pr.world_xml.write_text("<mujoco model='new'/>")

    monkeypatch.setattr(env, "Environment", Ok)
    out = create_world(ctx_for(pr), prompt="x")
    assert out["success"] is True and out["previous_world"]
    assert "old" in (next(__import__("pathlib").Path(out["previous_world"]).rglob("world.xml"))).read_text()
