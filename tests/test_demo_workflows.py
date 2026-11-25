"""The demo workflows (chain reaction, creature, society, alien, origin, outbreak, impact) run end to end with small settings."""
import pytest

from project import Project
from workflows.base import WorkflowContext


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
    assert hl["finding"][:30].replace("_", " ") in html and hl["numbers"][0]["label"].replace("_", " ") in html   # identifiers read as words


def test_a_failed_demo_leaves_no_headline(tmp_path):
    from workflows.alien_life import AlienLifeWorkflow
    ctx = _ctx(tmp_path)
    r = AlienLifeWorkflow().run(ctx, planet="nowhere")
    assert not r["success"]
    assert not list((tmp_path / "p").rglob("headline.json"))


class _Rep:
    def __init__(self):
        self.steps = []

    def phase_started(self, *a, **k): pass
    def phase_progress(self, *a, **k): pass
    def step_progress(self, **k): self.steps.append(k)
    def draft_ready(self, *a, **k): pass


DEMOS = [
    ("workflows.chain_reaction", "ChainReactionWorkflow", dict(path="straight", dominoes=12, search=True, trials=2, film=False)),
    ("workflows.creature_morphology", "CreatureMorphologyWorkflow", dict(generations=3, film=False)),
    ("workflows.society_rules", "SocietyRulesWorkflow", dict(steps=500, seeds=2)),
    ("workflows.alien_life", "AlienLifeWorkflow", dict(steps=1000, seeds=2)),
    ("workflows.origin_complexity", "OriginComplexityWorkflow", dict(steps=2000, seeds=2)),
    ("workflows.city_outbreak", "CityOutbreakWorkflow", dict(agents=800, days=40, seeds=2, animate=False, responses="masks")),
]


@pytest.mark.parametrize("module,cls,kw", DEMOS, ids=[d[1] for d in DEMOS])
def test_every_demo_reports_real_progress_with_time_left(tmp_path, module, cls, kw):
    import importlib
    ctx = _ctx(tmp_path)
    ctx.reporter = _Rep()
    r = getattr(importlib.import_module(module), cls)().run(ctx, **kw)
    assert r["success"], r
    pcts = [x["progress"] for x in ctx.reporter.steps if x.get("progress") is not None]
    assert len(pcts) >= 3 and pcts == sorted(pcts) and 0 <= pcts[0] and pcts[-1] < 100, pcts
    assert any(x.get("eta_s") is not None for x in ctx.reporter.steps), "no time-left estimate was ever given"


def test_robot_declares_a_plan_for_its_physics_and_render_phases(tmp_path, monkeypatch):
    import shape_tools.film as film
    monkeypatch.setattr(film, "film_trajectory", lambda *a, **k: {"ok": False, "error": "skipped in test"})
    from workflows.robot_course import RobotCourseWorkflow
    ctx = _ctx(tmp_path)
    ctx.reporter = _Rep()
    RobotCourseWorkflow().run(ctx, course="straight", seconds=5)
    assert any(x.get("progress") is not None for x in ctx.reporter.steps)


def test_stop_before_the_render_keeps_what_was_already_made(tmp_path):
    """A stop request after the search ends the run cleanly; the results written so far stay in the experiment."""
    from ai import AgentCancelled
    from workflows.chain_reaction import ChainReactionWorkflow
    from project import Project
    ctx = _ctx(tmp_path)

    def stopped():
        return bool(list((tmp_path / "p").rglob("chain_search.md")))
    ctx.cancel_token = stopped
    with pytest.raises(AgentCancelled):
        ChainReactionWorkflow().run(ctx, path="straight", dominoes=12, search=True, trials=1, film=True, quality="fast")
    kept = sorted(p.name for p in (tmp_path / "p").rglob("*") if p.is_file() and p.name.startswith(("chain_search", "chain_spacing")))
    assert "chain_search.md" in kept and "chain_spacing.png" in kept
    assert not list((tmp_path / "p").rglob("*.mp4"))                      # the render never started


@pytest.mark.parametrize("module,cls,kw", DEMOS, ids=[d[1] for d in DEMOS])
def test_demos_never_touch_the_projects_own_world(tmp_path, module, cls, kw):
    """A demo builds its own scene inside its experiment; the project's world and every other file stay as they were."""
    import hashlib
    import importlib
    ctx = _ctx(tmp_path)
    proj = ctx.project.dir
    world = proj / "world.xml"
    world.write_text("<mujoco><worldbody><geom type='plane' size='3 3 .1'/></worldbody></mujoco>")
    (proj / "world.json").write_text('{"forms": {"mjcf": "world.xml"}}')

    def snap():
        return {str(p.relative_to(proj)): hashlib.md5(p.read_bytes()).hexdigest() for p in proj.rglob("*") if p.is_file()}

    before = snap()
    assert getattr(importlib.import_module(module), cls)().run(ctx, **kw)["success"]
    changed = [k for k, v in before.items() if snap().get(k) != v and not k.startswith("experiments/")]
    added = [k for k in snap() if k not in before and not k.startswith("experiments/")]
    assert not changed and not [a for a in added if not a.startswith(("experiments", "history", "runs"))], (changed, added)


def test_a_workflow_run_on_its_own_titles_the_experiment_and_hides_its_bookkeeping(tmp_path):
    """What the user sees in the sidebar: the workflow's name, not 'Exp 01 Action', and no headline.json in the file list."""
    from project_store import ProjectStore
    from workflows.alien_life import AlienLifeWorkflow
    ctx = _ctx(tmp_path)
    r = AlienLifeWorkflow().run(ctx, planet="mars", steps=1000, seeds=1)
    assert r["success"]
    store = ProjectStore(tmp_path / "data")
    slug = store.register_project(str(ctx.project.dir))["slug"]
    summary = store.experiment_summary(slug, r["experiment_id"])
    assert summary["title"] == AlienLifeWorkflow().title
    names = [a["name"] for a in store.load_chat(slug, r["experiment_id"])["artifacts_list"]]
    assert "headline.json" not in names and any(n.endswith(".png") for n in names)
