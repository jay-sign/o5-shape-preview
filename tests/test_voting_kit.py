"""The voting kit: the rules are right, the experiment is honest, the 2D electorate world round-trips, and the workflow runs end to end."""
import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from project import Project
from workflows.base import WorkflowContext

ROOT = Path(__file__).resolve().parent.parent


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def _elections(n=40, V=151, C=5, seed=1):
    from kits.voting import study as T, systems as S
    from kits.voting.electorate import random_electorate, sample_batch, utilities
    el = random_electorate(5)
    rng = np.random.default_rng(seed)
    U = utilities(T._distances(sample_batch(el, rng, n, V), sample_batch(el, rng, n, C)), "linear", el)
    return el, U, S.poll_leaders(U, rng), rng.random((n, C)), rng


# ---------------------------------------------------------------- the rules
def test_textbook_four_city_case_gives_each_family_its_own_winner():
    from kits.voting import validation
    ok, detail = validation._tennessee()
    assert ok, detail


@pytest.mark.parametrize("share", [0.0, 0.5, 1.0])
def test_the_fast_engine_matches_the_plain_python_reference_exactly(share):
    from kits.voting import reference
    el, U, front, tb, rng = _elections()
    out = reference.cross_check(U, rng.random(U.shape[:2]) < share, front, tb)
    assert all(a == b for a, b in out.values()), out


def test_condorcet_method_always_elects_the_condorcet_winner_and_borda_can_fail():
    from kits.voting import systems as S
    el, U, front, tb, _ = _elections(n=200, V=101)
    cw, _ = S.condorcet_winner_loser(S.pairwise(U))
    f = S.Field(U, np.zeros(U.shape[:2], bool), front, tb)
    w = S.winners("condorcet", f)
    assert cw.min() >= -1 and (w[cw >= 0] == cw[cw >= 0]).all()
    assert (S.winners("plurality", f)[cw >= 0] != cw[cw >= 0]).any()      # plurality does fail the test sometimes


def test_tactical_casting_changes_only_the_tactical_voters():
    from kits.voting import systems as S
    el, U, front, tb, rng = _elections(n=10)
    none = S.Field(U, np.zeros(U.shape[:2], bool), front, tb)
    some = S.Field(U, rng.random(U.shape[:2]) < 0.3, front, tb)
    for name in S.SYSTEMS:
        a, b = S.CAST[name](none), S.CAST[name](some)
        for k in a:
            same = np.isclose(a[k], b[k]).all(2) if a[k].dtype != bool else (a[k] == b[k]).all(2)
            assert same[~some.strat].all(), (name, k)                   # honest voters' ballots never change
    S_ = S.honest_scores(U)
    assert S_.min() == 0 and S_.max() == S.LEVELS and (S.honest_approval(U).sum(2) >= 1).all()


def test_unanimous_voters_get_their_favourite_everywhere_except_rating_ties():
    from kits.voting import validation
    from kits.voting.study import Settings
    ok, detail = validation._unanimity(Settings())
    assert ok, detail


# ---------------------------------------------------------------- the electorate and the experiment
def test_sampling_is_truncated_not_piled_on_the_walls():
    from kits.voting.electorate import Electorate, sample_batch
    wide = Electorate.from_dict({"blocs": [{"name": "x", "share": 1, "mu": [20, 20], "sigma": [17, 17]}]}, name="wide")
    v = sample_batch(wide, np.random.default_rng(0), 20, 1001)
    assert v.min() >= 0 and v.max() <= 40
    edge = ((v < 0.5) | (v > 39.5)).any(-1).mean()
    assert edge < 0.06, edge                                             # clipping would put about a quarter of the voters on the walls


def test_a_batch_is_reproducible_and_all_systems_share_the_same_elections():
    from kits.voting import study as T, systems as S
    from kits.voting.electorate import random_electorate
    el, st = random_electorate(3), T.Settings(voters=201)
    a, b = T.run_batch(el, st, 4, 30), T.run_batch(el, st, 4, 30)
    assert all(np.array_equal(a["d"][0.0][s], b["d"][0.0][s]) for s in S.SYSTEMS) and np.array_equal(a["b"], b["b"])
    # paired: no system can beat the best candidate, and the best candidate defines the scale
    assert all((a["d"][0.0][s] <= a["b"] + 1e-9).all() for s in S.SYSTEMS)


def test_error_bars_are_calibrated_and_the_scale_is_zero_to_one_hundred():
    from kits.voting import study as T, validation
    from kits.voting.electorate import random_electorate
    el = random_electorate(2)
    ok, detail = validation._calibrated(el, T.Settings(), batches=12)
    assert ok, detail
    ok, detail = validation._random_winner_zero(el, T.Settings())
    assert ok, detail


def test_the_study_stops_when_precise_enough_and_says_why():
    from kits.voting import study as T
    from kits.voting.electorate import random_electorate
    st = T.Settings(min_elections=100, max_elections=300, precision=0.5, rank_precision=0.5)       # an easy target
    r = T.run_society(random_electorate(1), st)
    assert r.n == 100 and "target precision" in r.stopped
    r = T.run_society(random_electorate(1), replace(st, precision=1e-6))
    assert r.n == 300 and "cap" in r.stopped


def test_weight_robustness_and_scorecard_cover_every_system():
    from kits.voting import study as T, systems as S
    from kits.voting.electorate import random_electorate
    st = T.Settings(min_elections=100, max_elections=100)
    study = T.run_study([random_electorate(1)], st)
    card = T.scorecard(study)
    assert set(card) == set(S.SYSTEMS) and abs(sum(T.weight_robustness(card).values()) - 1) < 1e-9
    assert T.condorcet_stats(study)["condorcet"]["ce"] == 1.0


def test_settings_are_checked():
    from kits.voting.study import Settings
    for bad in (dict(voters=1000), dict(candidates=2), dict(utility="cubic"), dict(headline_level=0.3)):
        with pytest.raises(ValueError):
            Settings(**bad).check()


# ---------------------------------------------------------------- the 2D world
def test_the_electorate_world_round_trips_through_world_json(tmp_path):
    from kernel import world_2d
    from kernel.world_electorate import electorate_from_manifest
    from kernel.world_manifest import load_manifest
    assert "electorate" in world_2d.KINDS
    plan = world_2d.generate("electorate", 7, 40, 40)
    world_2d.write(plan, tmp_path)
    assert (tmp_path / "world.png").stat().st_size > 20_000 and "bloc" in (tmp_path / "world.svg").read_text()
    el = electorate_from_manifest(load_manifest(tmp_path))
    ref = plan.meta["electorate"]
    assert [b.name for b in el.blocs] == [b.name for b in ref.blocs] and np.allclose(el.arrays()[0], ref.arrays()[0], atol=1e-3)
    assert world_2d.generate("electorate", 7, 40, 40).meta["electorate"].to_dict() == ref.to_dict()        # seeded


def test_a_world_that_is_not_an_electorate_has_no_blocs(tmp_path):
    from kernel import world_2d
    from kernel.world_electorate import electorate_from_manifest
    from kernel.world_manifest import load_manifest
    world_2d.write(world_2d.generate("maze", 1, 20, 20), tmp_path)
    assert electorate_from_manifest(load_manifest(tmp_path)) is None


def test_user_electorates_are_offered_and_override_by_name(tmp_path):
    from kits.voting import world as W
    pr = Project(tmp_path / "p")
    pr.references_dir.mkdir(parents=True, exist_ok=True)
    mine = {"societies": {"polarized": {"label": "My split", "blocs": [{"name": "a", "share": 1, "mu": [5, 5], "sigma": [2, 2]}]},
                          "island": {"blocs": [{"name": "b", "share": 1, "mu": [20, 20], "sigma": [3, 3]}]}}}
    (pr.references_dir / "electorates.json").write_text(json.dumps(mine))
    out, notes = W.archetypes(pr)
    assert out["polarized"].label == "My split" and "island" in out and "consensus" in out and not notes


# ---------------------------------------------------------------- the interactive page
@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_javascript_rules_are_identical_to_the_python_rules(tmp_path):
    from kits.voting import systems as S
    rng = np.random.default_rng(42)
    cases, exp = [], []
    for _ in range(40):
        C, V = int(rng.integers(3, 8)), 151
        U = -np.linalg.norm(rng.uniform(0, 40, (V, 1, 2)) - rng.uniform(0, 40, (1, C, 2)), axis=2)
        tb, u, share = rng.random(C), rng.random(V), float(rng.choice([0, 0.3, 0.7, 1.0]))
        cnt = np.bincount(U.argmax(1), minlength=C)
        front = np.array(sorted(range(C), key=lambda k: (-cnt[k], k))[:min(3, C)])[None]
        f = S.Field(U[None], (u < share)[None], front, tb[None])
        cases.append(dict(U=U.tolist(), C=C, V=V, tb=tb.tolist(), u=u.tolist(), share=share))
        exp.append({s: int(S.winners(s, f)[0]) for s in S.SYSTEMS})
    (tmp_path / "cases.json").write_text(json.dumps({"cases": cases, "exp": exp}))
    js = (f'const V=require({json.dumps(str(ROOT / "kits/voting/lab_core.js"))});const d=JSON.parse(require("fs").readFileSync({json.dumps(str(tmp_path / "cases.json"))}));'
          'let bad=0;d.cases.forEach((c,i)=>{const w=V.winners(Float64Array.from(c.U.flat()),c.V,c.C,c.tb,c.u,c.share);for(const s of V.SYSTEMS)if(w[s]!==d.exp[i][s])bad++;});console.log(bad);')
    assert subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.strip() == "0"


def test_the_lab_page_is_self_contained():
    from kits.voting import explain as X, lab
    from kits.voting.electorate import random_electorate
    from kits.voting.study import Settings
    sc = X.pick_showcase(random_electorate(7), Settings(), search=60)
    html = lab.build(sc, {"plurality": (0.7, 0.8)})
    assert "const VOTING" in html and "http://" not in html.replace("http://www.w3.org", "") and "https://" not in html and "/*DATA*/" not in html
    assert len(sc.voters) == 1001 and sc.cands.shape == (5, 2)


def test_every_rounds_story_ends_on_the_engines_winner():
    from kits.voting import explain as X, systems as S
    from kits.voting.electorate import random_electorate
    from kits.voting.study import Settings
    sc = X.pick_showcase(random_electorate(7), Settings(), search=60)
    for name in S.SYSTEMS:
        assert X.rounds(sc, name)[-1].winner == sc.winners[name], name


# ---------------------------------------------------------------- the workflow
def test_the_workflow_refuses_what_it_cannot_do(tmp_path):
    from workflows.voting_systems import VotingSystemsWorkflow
    for bad in (dict(candidates=2), dict(voters=1000), dict(utility="cubic"), dict(societies="atlantis"), dict(quality="slow"), dict(tactical_share=0.9)):
        r = VotingSystemsWorkflow().run(_ctx(tmp_path), **bad)
        assert not r["success"] and r["hand_over"]["tool"] == "run_experiment", bad


def test_the_workflow_runs_end_to_end_and_every_validation_passes(tmp_path):
    from workflows.voting_systems import VotingSystemsWorkflow
    ctx = _ctx(tmp_path)
    r = VotingSystemsWorkflow().run(ctx, societies="world,polarized", elections=150, film=False)
    assert r["success"], r
    for name in ("a_political_world_of_voters.png", "behind_one_election_same_voters_different_winners.png", "citizens_satisfaction_with_each_voting_system.png",
                 "does_tactical_voting_break_them.png", "grading_each_system_on_five_criteria.png", "election_lab.html", "voting_results.json", "a_scorecard.md"):
        assert name in r["artifacts"], name
    res = json.loads((ctx.experiment.artifacts_dir / "voting_results.json").read_text())
    assert all(c["ok"] for c in res["validation"]) and len(res["validation"]) == 7
    hl = json.loads((ctx.experiment.dir / "headline.json").read_text())
    assert hl["workflow"] == "voting_systems" and 2 <= len(hl["numbers"]) <= 4 and "elections" in hl["finding"]
    assert "built-in" in res["world_note"]                                # this project has no electorate world


def test_the_workflow_runs_on_the_projects_own_electorate_world(tmp_path):
    from kernel import world_2d
    from kernel.world_import import import_world
    from kernel.world_manifest import detect_forms, write_manifest
    from workflows.voting_systems import VotingSystemsWorkflow
    ctx = _ctx(tmp_path)
    plan = world_2d.generate("electorate", 11, 40, 40)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    world_2d.write(plan, scratch)
    for f in ("world.svg", "world.png"):
        import_world(ctx.project.dir, scratch / f, history_dir=ctx.project.world_history_dir)
    m = world_2d.manifest(plan)
    m.forms = detect_forms(ctx.project.dir)
    write_manifest(m, ctx.project.dir)
    r = VotingSystemsWorkflow().run(ctx, societies="world", elections=100, film=False, lab=False)
    assert r["success"], r
    assert "project's own" in r["world"]
    res = json.loads((ctx.experiment.artifacts_dir / "voting_results.json").read_text())
    assert "world" in res["elections"] and "built-in" not in res["world_note"]
    used = res["electorates"]["world"]                                   # the exact electorate is stored, so the run can be repeated
    assert [b["name"] for b in used["blocs"]] == [b.name for b in plan.meta["electorate"].blocs]


def test_the_kit_check_fails_on_a_failed_validation():
    import kits.voting as kit
    assert kit.KIT.run_check({"failed_checks": ["Reproducible"], "n_elections": 500})["ok"] is False
    assert kit.KIT.run_check({"failed_checks": [], "n_elections": 500})["ok"] is True
