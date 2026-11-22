"""The demo workflows (chain reaction, creature, society, alien, origin, outbreak, impact) run end to end with small settings."""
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


def test_chain_reaction(tmp_path):
    from workflows.chain_reaction import ChainReactionWorkflow
    r = ChainReactionWorkflow().run(_ctx(tmp_path), path="straight", dominoes=12, search=False, film=False)
    assert r["success"], r
    assert "chain_topple_times.png" in r["artifacts"]


def test_impact_damage(tmp_path):
    from workflows.impact_damage import ImpactDamageWorkflow
    r = ImpactDamageWorkflow().run(_ctx(tmp_path), film=False)
    assert r["success"], r
    by = {row[0]: row for row in r["designs"]}
    assert by["none"][2] > 100 > by["crumple"][2]          # a rigid wall is far harsher than a crumple zone
    assert r["check"]["ok"]


def test_impact_validation(tmp_path):
    from workflows.impact_damage import ImpactDamageWorkflow
    assert not ImpactDamageWorkflow().run(_ctx(tmp_path), absorbers="magic")["success"]


def test_creature_morphology(tmp_path):
    from workflows.creature_morphology import CreatureMorphologyWorkflow
    r = CreatureMorphologyWorkflow().run(_ctx(tmp_path), generations=2, population=6, film=False)
    assert r["success"], r


def test_society_rules(tmp_path):
    from workflows.society_rules import SocietyRulesWorkflow
    r = SocietyRulesWorkflow().run(_ctx(tmp_path), steps=600, seeds=1, agents=30, replay=False)
    assert r["success"], r


def test_alien_life(tmp_path):
    from workflows.alien_life import AlienLifeWorkflow
    r = AlienLifeWorkflow().run(_ctx(tmp_path), steps=1000, seeds=1)
    assert r["success"], r


def test_origin_complexity(tmp_path):
    from workflows.origin_complexity import OriginComplexityWorkflow
    r = OriginComplexityWorkflow().run(_ctx(tmp_path), steps=2000, seeds=1)
    assert r["success"], r


def test_city_outbreak(tmp_path):
    from workflows.city_outbreak import CityOutbreakWorkflow
    r = CityOutbreakWorkflow().run(_ctx(tmp_path), agents=800, days=40, seeds=1, animate=False, responses="masks")
    assert r["success"], r
