"""Workflows built on the libs (cityflow, evolab) run end to end and write their artifacts."""
import pytest

from project import Project
from workflows.base import WorkflowContext


@pytest.fixture(autouse=True)
def _restore_tool_scope():
    """Workflow sessions bind the global tool scope; put it back so other tests are unaffected."""
    from tools.tool_scope import tool_scope
    saved = {k: v for k, v in vars(tool_scope).items() if k.startswith("_default_")}
    bound = {n: getattr(tool_scope, n).get() for n in dir(tool_scope) if n.startswith("_bound_")}
    yield
    for k, v in saved.items():
        setattr(tool_scope, k, v)
    for n, v in bound.items():
        getattr(tool_scope, n).set(v)


def _ctx(tmp_path):
    pr = Project(tmp_path / "p")
    return WorkflowContext(project=pr, experiment=None, reporter=None, cancel_token=lambda: False)


def test_city_whatif_demo(tmp_path):
    from workflows.city_whatif import CityWhatIfWorkflow
    r = CityWhatIfWorkflow().run(_ctx(tmp_path), place="demo", change="close_worst_road", duration=60)
    assert r["success"], r
    assert "traffic_baseline.png" in r["artifacts"] and "traffic_comparison.html" in r["artifacts"]
    assert "total delay" in r["summary"]


@pytest.mark.parametrize("scenario", ["left_side", "predator_prey"])
def test_agent_evolution(tmp_path, scenario):
    from workflows.agent_evolution import AgentEvolutionWorkflow
    r = AgentEvolutionWorkflow().run(_ctx(tmp_path), scenario=scenario, generations=4, agents=30)
    assert r["success"], r
    assert "evolution_progress.png" in r["artifacts"]


def test_rl_training_maze(tmp_path):
    from workflows.rl_training import RLTrainingWorkflow
    r = RLTrainingWorkflow().run(_ctx(tmp_path), task="maze", size=6, episodes=600)
    assert r["success"], r
    assert r["evaluation"]["success_rate"] >= 0.8 and "rl_learning_curve.png" in r["artifacts"]
    assert r["baseline"]["success_rate"] < r["evaluation"]["success_rate"]


@pytest.mark.parametrize("bodies", ["traits", "morphology"])
def test_ecosystem_pond(tmp_path, bodies):
    from workflows.ecosystem_pond import EcosystemPondWorkflow
    r = EcosystemPondWorkflow().run(_ctx(tmp_path), steps=1500, bodies=bodies, control=False)
    assert r["success"], r
    assert "pond_population.png" in r["artifacts"] and "pond_replay.html" in r["artifacts"]


def test_crowd_evacuation(tmp_path):
    from workflows.crowd_evacuation import CrowdEvacuationWorkflow
    r = CrowdEvacuationWorkflow().run(_ctx(tmp_path), layout="partition", seeds=2)
    assert r["success"], r
    m = r["metrics"]
    assert m["shortest_path_completion"] == 1.0 and m["greedy_completion"] < 1.0
    assert "evacuation_clearance.png" in r["artifacts"]


def test_layout_design_compares_variants(tmp_path):
    from workflows.layout_design import LayoutDesignWorkflow
    r = LayoutDesignWorkflow().run(_ctx(tmp_path), size=1000, duration=60)
    assert r["success"], r
    assert set(r["kpis"]) == {"plain", "with_arterials"}
    assert "layout_comparison.html" in r["artifacts"]


def test_results_report_from_experiment_outputs(tmp_path):
    from workflows.crowd_evacuation import CrowdEvacuationWorkflow
    from workflows.results_report import ResultsReportWorkflow
    ctx = _ctx(tmp_path)
    assert CrowdEvacuationWorkflow().run(ctx, layout="partition", seeds=2)["success"]
    r = ResultsReportWorkflow().run(ctx, finding="Shortest-path walking clears a partitioned room", next_steps="Try two gaps; Add more people")
    assert r["success"], r
    html = (ctx.experiment.artifacts_dir / "results_report.html").read_text(encoding="utf-8")
    assert "Shortest-path walking" in html and "greedy" in html and "<img" in html


def test_results_report_also_builds_a_deck(tmp_path):
    from workflows.crowd_evacuation import CrowdEvacuationWorkflow
    from workflows.results_report import ResultsReportWorkflow
    ctx = _ctx(tmp_path)
    assert CrowdEvacuationWorkflow().run(ctx, layout="partition", seeds=2)["success"]
    r = ResultsReportWorkflow().run(ctx, finding="Shortest-path walking clears a partitioned room", deck=True)
    assert r["success"], r
    assert "results_deck.pptx" in r["artifacts"], r["summary"]
