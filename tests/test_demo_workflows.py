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


def test_session_reports_progress_with_time_left(tmp_path):
    from workflows._lab import Session

    class Rep:
        def __init__(self): self.steps, self.drafts = [], []
        def phase_started(self, *a, **k): pass
        def phase_progress(self, *a, **k): pass
        def step_progress(self, **k): self.steps.append(k)
        def draft_ready(self, name, path, note): self.drafts.append(name)

    rep = Rep()
    ctx = _ctx(tmp_path)
    ctx.reporter = rep
    s = Session(ctx, "demo")
    s.t0 -= 10
    s.plan({"Compute": 1, "Render": 3})
    s.phase("Compute")
    s.progress("half", 0.5)
    s.phase("Render")
    s.progress("quarter", 0.25)
    pcts = [x["progress"] for x in rep.steps]
    assert pcts == sorted(pcts) and pcts[-1] == 43               # (1 + 0.75) / 4
    assert rep.steps[-1]["eta_s"] is not None and rep.steps[-1]["eta_s"] > 0
    s.draft_ready("draft.mp4")
    assert rep.drafts == ["draft.mp4"] and "draft.mp4" in s.artifacts


def test_cancel_inside_a_workflow_stops_it(tmp_path):
    from ai import AgentCancelled
    from workflows._lab import Session
    ctx = _ctx(tmp_path)
    s = Session(ctx, "demo")
    ctx.is_cancelled = lambda: True
    with pytest.raises(AgentCancelled):
        s.tracker(3, "step").step()


def test_out_of_range_request_hands_over_to_the_open_experiment(tmp_path):
    from workflows.impact_damage import ImpactDamageWorkflow
    r = ImpactDamageWorkflow().run(_ctx(tmp_path), speed=900)
    assert not r["success"] and r["hand_over"]["tool"] == "run_experiment" and "impact" in r["hand_over"]["note"]


def test_bad_frames_are_reported_in_the_summary(tmp_path):
    from workflows._lab import Session
    s = Session(_ctx(tmp_path), "demo")
    s.quality_problems.append("frame_0.png: almost black")
    r = s.finish("Done.")
    assert "almost black" in r["summary"] and r["quality_issues"]


def test_a_finished_demo_leaves_a_headline_that_the_report_and_deck_use(tmp_path):
    from workflows.alien_life import AlienLifeWorkflow
    from workflows.results_report import ResultsReportWorkflow
    ctx = _ctx(tmp_path)
    r = AlienLifeWorkflow().run(ctx, steps=1000, seeds=1)
    assert r["success"], r
    import json
    from project import Project
    exp_dir = Project(tmp_path / "p").experiment(r["experiment_id"]).dir
    hl = json.loads((exp_dir / "headline.json").read_text())
    assert hl["workflow"] == "alien_life" and 2 <= len(hl["numbers"]) <= 4 and hl["finding"].startswith("On ")
    rep = ResultsReportWorkflow().run(ctx, deck=True)
    assert rep["success"], rep
    art = exp_dir / "artifacts"
    assert (art / "results_report.html").is_file() and (art / "results_deck.pptx").is_file()
    html = (art / "results_report.html").read_text(encoding="utf-8")
    assert hl["finding"][:30] in html and hl["numbers"][0]["label"] in html


def test_a_failed_demo_leaves_no_headline(tmp_path):
    from workflows.alien_life import AlienLifeWorkflow
    ctx = _ctx(tmp_path)
    r = AlienLifeWorkflow().run(ctx, planet="nowhere")
    assert not r["success"]
    assert not list((tmp_path / "p").rglob("headline.json"))
