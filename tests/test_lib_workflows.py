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
