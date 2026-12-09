"""Integration tests for promoted Slime Race & Terrain Driving workflows."""
import json

from project import Project
from workflows.base import WorkflowContext


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def test_slime_numpy_and_workflow_smoke(tmp_path):
    from workflows.slime_race import SlimeRaceWorkflow
    ctx = _ctx(tmp_path)
    r = SlimeRaceWorkflow().run(ctx, mode="slime", generations=3, population=10, top_k=3, workers=1)
    assert r["success"], r
    for art in ("slime_evolution.html", "slime_progress.png", "slime_species.png", "slime_results.json"):
        assert art in r["artifacts"], art
    html = (ctx.experiment.artifacts_dir / "slime_evolution.html").read_text(encoding="utf-8")
    assert "SlimeSim" in html and "THREE" in html and "/*APP*/" not in html


def test_driving_navigation_benchmark_and_project_world(tmp_path):
    from kernel import world_2d
    from workflows.driving_navigation import DrivingNavigationWorkflow

    ctx = _ctx(tmp_path)
    r = DrivingNavigationWorkflow().run(ctx, mode="benchmark", difficulty="easy", worlds=6, gif=False)
    assert r["success"], r
    for art in ("driving_replay.html", "driving_rates.png", "driving_topdown.png", "driving_results.json"):
        assert art in r["artifacts"], art
    html = (ctx.experiment.artifacts_dir / "driving_replay.html").read_text(encoding="utf-8")
    assert "D.path" in html and "__DATA__" not in html

    # project_world roundtrip via world_2d -> Scenario
    plan = world_2d.generate("terrain", seed=3, cols=40, rows=40)
    world_2d.write(plan, ctx.project.dir)
    r2 = DrivingNavigationWorkflow().run(_ctx(tmp_path / "pw"), mode="project_world", gif=False)
    assert "driving_replay.html" in r2["artifacts"]


def test_slime_workflow_spine_creatures_mode(tmp_path):
    from workflows.slime_race import SlimeRaceWorkflow

    ctx = _ctx(tmp_path)
    r = SlimeRaceWorkflow().run(
        ctx,
        mode="spine_creatures",
        generations=2,
        population=6,
        duration=2.5,
        top_k=2,
        workers=1,
        seed=5,
    )
    assert r["success"], r
    for art in ("creature_evolution.html", "slime_progress.png", "slime_species.png", "slime_results.json"):
        assert art in r["artifacts"], art
    html = (ctx.experiment.artifacts_dir / "creature_evolution.html").read_text(encoding="utf-8")
    assert "THREE" in html and "/*__DATA__*/" not in html
