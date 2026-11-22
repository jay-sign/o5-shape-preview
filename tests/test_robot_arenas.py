"""Robot arenas and the training story run through the workflow."""
import pytest

from project import Project
from workflows.base import WorkflowContext


@pytest.fixture(autouse=True)
def _restore_tool_scope():
    from tools.tool_scope import tool_scope
    saved = {k: v for k, v in vars(tool_scope).items() if k.startswith("_default_")}
    bound = {n: getattr(tool_scope, n).get() for n in dir(tool_scope) if n.startswith("_bound_")}
    yield
    for k, v in saved.items():
        setattr(tool_scope, k, v)
    for n, v in bound.items():
        getattr(tool_scope, n).set(v)


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def test_arenas_listed_and_validated(tmp_path):
    from workflows.robot_course import COURSES, RobotCourseWorkflow
    assert {"ruins", "debris"} <= set(COURSES)
    r = RobotCourseWorkflow().run(_ctx(tmp_path), course="nowhere")
    assert not r["success"]


def test_story_runs_without_render(tmp_path, monkeypatch):
    import shape_tools.film as film
    monkeypatch.setattr(film, "film_trajectory", lambda *a, **k: {"ok": False, "error": "skipped in test"})
    from workflows.robot_course import RobotCourseWorkflow
    r = RobotCourseWorkflow().run(_ctx(tmp_path), course="ruins", story=True)
    assert r["success"], r
    assert "robot_training_curve.png" in r["artifacts"] and "robot_story.md" in r["artifacts"]
    assert "First attempts" in r["summary"] and "Trained walker" in r["summary"]
