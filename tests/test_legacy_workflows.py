"""The older domain workflows that stay in the registry: each runs end to end, refuses bad input, and writes only inside its experiment."""
import importlib
import json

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


# (module, class, small valid arguments, an artifact the run must leave, arguments that must be refused)
CASES = [
    ("flood_mitigation", "FloodMitigationWorkflow", dict(inflow_m3s=300.0, duration_h=0.5), ".png", dict(inflow_m3s=-5.0)),
    ("seismic_structural", "SeismicStructuralWorkflow", dict(floors=3), ".png", dict(floors=-1)),
    ("planet_survival", "PlanetSurvivalWorkflow", dict(), ".png", dict(custom_worlds_json="{not json")),
    ("ballistics_trajectory", "BallisticsTrajectoryWorkflow", dict(ramp_angle_deg=25.0), ".png", dict(ramp_angle_deg=-400.0)),
    ("traffic_layout", "TrafficLayoutWorkflow", dict(rows=4, cols=4), ".png", dict(rows=1, cols=99)),
    ("route_navigation", "RouteNavigationWorkflow", dict(course="slalom", iterations=2, population=6, budget_s=30.0, render=False), ".json", dict(course="nowhere")),
    ("policy_training", "PolicyTrainingWorkflow", dict(iterations=2, population=4, budget_s=30.0, render=False), ".json", dict(iterations=9999)),
]


def _workflow(module, cls):
    return getattr(importlib.import_module(f"workflows.{module}"), cls)()


@pytest.mark.parametrize("module,cls,ok_args,artifact,bad_args", CASES, ids=[c[0] for c in CASES])
def test_runs_refuses_and_stays_inside_its_experiment(tmp_path, module, cls, ok_args, artifact, bad_args):
    ctx = _ctx(tmp_path)
    r = _workflow(module, cls).run(ctx, **ok_args)
    assert r["success"], r["summary"]
    assert any(a.endswith(artifact) for a in r["artifacts"]), r["artifacts"]
    exp_dir = Project(tmp_path / "p").experiment(r["experiment_id"]).dir
    for name in r["artifacts"]:
        assert (exp_dir / "artifacts" / name).is_file(), name
    outside = [p for p in (tmp_path / "p").rglob("*") if p.is_file() and exp_dir not in p.parents and "experiments" in p.parts]
    assert not outside, outside                                      # nothing written into another experiment
    bad = _workflow(module, cls).run(_ctx(tmp_path / "bad"), **bad_args)
    assert not bad["success"] and bad["summary"]


def test_executive_deck_builds_a_deck_from_an_experiment_with_results(tmp_path):
    from workflows.flood_mitigation import FloodMitigationWorkflow
    from workflows.executive_deck import ExecutiveDeckWorkflow
    ctx = _ctx(tmp_path)
    assert FloodMitigationWorkflow().run(ctx, inflow_m3s=300.0, duration_h=0.5)["success"]
    r = ExecutiveDeckWorkflow().run(ctx, title="Flood options")
    assert r["success"], r["summary"]
    assert any(a.endswith(".pptx") for a in r["artifacts"])


def test_cinematic_replay_refuses_a_file_outside_the_project_and_bad_quality(tmp_path):
    from workflows.cinematic_replay import CinematicReplayWorkflow
    outside = tmp_path / "elsewhere.json"
    outside.write_text(json.dumps({"manifest": {}}))
    r = CinematicReplayWorkflow().run(_ctx(tmp_path), source="trajectory_file", trajectory_file=str(outside))
    assert not r["success"]
    assert not CinematicReplayWorkflow().run(_ctx(tmp_path / "q"), quality="ultra")["success"]


def test_surrogate_refuses_to_fit_without_real_runs(tmp_path):
    from workflows.surrogate_optimize import SurrogateOptimizeWorkflow
    r = SurrogateOptimizeWorkflow().run(_ctx(tmp_path), candidate_count=200)
    assert not r["success"] and "Run the simulation" in r["summary"]
