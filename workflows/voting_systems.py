"""Which voting system is best? Eight systems counted on identical elections in a 2D political world, honest and tactical."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any, Callable

import numpy as np

from ._lab import Session, video_issues
from .base import BaseWorkflow, WorkflowContext

# Chart names read as captions in the report and sort into the order of the story.
F_WORLD = "a_political_world_of_voters.png"
F_ELECTION = "behind_one_election_same_voters_different_winners.png"
F_SATISFACTION = "citizens_satisfaction_with_each_voting_system.png"
F_TACTICS = "does_tactical_voting_break_them.png"
F_SOCIETIES = "every_society_tested_satisfaction_by_society.png"
F_AGREEMENT = "frequency_of_agreement_between_systems.png"
F_SCORECARD = "grading_each_system_on_five_criteria.png"
F_ROBUST = "how_the_ranking_holds_under_other_assumptions.png"
F_PRECISION = "diagnostics/precision_of_the_estimates.png"
F_FILM = "election_night.mp4"
F_LAB = "election_lab.html"


class VotingSystemsWorkflow(BaseWorkflow):
    routing = ("Which voting system or electoral rule is best (plurality, two-round, ranked-choice, Borda, approval, score, STAR, Condorcet), compared on a 2D political world "
               "with honest and tactical voters, with a film, an interactive Election Lab and a validation suite; the default for 'which voting system is best'")
    kit = "voting"

    @property
    def id(self) -> str:
        return "voting_systems"

    @property
    def tool_name(self) -> str:
        return "run_voting_systems"

    @property
    def title(self) -> str:
        return "Which Voting System Is Best?"

    @property
    def description(self) -> str:
        return (
            "Voters and candidates are points on a 2D political plane (position is opinion). Eight voting systems count the same ballots in thousands of simulated "
            "elections across the project's own electorate world and five kinds of society, with honest and tactical voters. Returns voter satisfaction (0% = random "
            "winner, 100% = always the best candidate) with 95% intervals, Condorcet efficiency, clone and spoiler resistance, a robustness check across assumptions, a "
            "validation table, an election-night film, an interactive Election Lab page and a poster of one election where the systems disagree."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, quality: str = "fast", societies: str = "all", candidates: int = 5, voters: int = 1001, tactical_share: float = 0.25,
            utility: str = "linear", seed: int = 0, elections: int = 0, film: bool | None = None, sensitivity: bool | None = None, lab: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kernel.world_electorate import render_image
        from kits import base as kits_base
        import kits.voting  # noqa: F401  (registers the kit)
        from kits.voting import charts as C, explain as X, lab as lab_mod, render as R, story, study as T, systems as S, validation as V, world as W
        quality = str(quality).lower()
        pool, notes = W.archetypes(ctx.project)
        wanted = [x.strip() for x in str(societies).split(",") if x.strip()] or ["all"]
        names = list(W.ORDER[:1]) + list(pool) if wanted == ["all"] else wanted
        if (quality not in ("fast", "cinematic") or not (3 <= int(candidates) <= 9) or not (101 <= int(voters) <= 3001) or int(voters) % 2 == 0
                or utility not in T.UTILITY_MODELS or not (0.05 <= float(tactical_share) <= 0.5) or not (0 <= int(elections) <= 6000)
                or any(n != "world" and n not in pool for n in names) or not names):
            return s.refuse(f"Use quality fast or cinematic; societies 'all' or a list from world, {', '.join(pool)}; 3-9 candidates; an odd number of voters 101-3001; "
                            f"utility {', '.join(T.UTILITY_MODELS)}; tactical_share 0.05-0.5; elections 0-6000 (0 picks by quality).", kit="voting")
        final = quality == "cinematic"
        film = final if film is None else bool(film)
        sensitivity = final if sensitivity is None else bool(sensitivity)
        levels = tuple(sorted({0.0, 0.25, round(float(tactical_share), 4), 0.5, 1.0}))
        st = T.Settings(voters=int(voters), candidates=int(candidates), utility=utility, levels=levels, headline_level=round(float(tactical_share), 4), seed=int(seed),
                        min_elections=400 if final else 150, max_elections=int(elections) or (3000 if final else 400),
                        precision=0.02 if final else 0.04, rank_precision=0.004 if final else 0.012)
        st.min_elections = min(st.min_elections, st.max_elections)
        st.check()
        s.plan({"Setting the stage": 1, "Running elections": 10 if final else 5, "Stress tests": 4 if sensitivity else 0.01, "Checking the work": 2,
                "Drawing": 4, "Filming": 5 if film else 0.01})

        # ---- the stage
        s.phase("Setting the stage", "reading the world")
        els, world_note = [], ""
        for n in names:
            if n == "world":
                el, world_note = W.project_electorate(ctx.project)
            else:
                el = pool[n]
            els.append(el)
        world_el = next((e for e in els if e.name == "world"), els[0])
        sc = X.pick_showcase(world_el, replace(st, voters=min(st.voters, 1001)))
        render_image(world_el).save(s.path(F_WORLD), "PNG")
        s._note(F_WORLD)
        s.draft_ready(F_WORLD, "The world")

        # ---- the experiment
        s.phase("Running elections", f"{len(els)} societies, 8 systems, {len(levels)} levels of tactical voting")
        study = T.run_study(els, st, progress=lambda f, msg: s.progress(msg, f), cancel=s.check_cancel)
        grid = {}
        if sensitivity:
            s.phase("Stress tests", "other utility models and candidate counts")
            grid = T.sensitivity_grid(els, st, elections=120, progress=lambda f, msg: s.progress(msg, f), cancel=s.check_cancel)

        # ---- the checks
        s.phase("Checking the work", "validation suite")
        checks = V.validate(study, world_el, quick=not final)
        card = T.scorecard(study)
        comp = T.composite(card)
        weights = T.weight_robustness(card)
        hl = st.headline_level
        rank_t = T.rank_probabilities(study, hl, seed=st.seed)
        story_ = story.findings(study, card, weights, rank_t, comp, grid)
        pooled = {lv: T.pooled_vse(study, lv) for lv in levels}
        cond = T.condorcet_stats(study)
        clones = T.clone_stats(study)
        reg = T.regret(study, hl)
        agree = T.agreement(study)
        per_soc = T.society_vse(study, 0.0)
        per_soc_t = T.society_vse(study, hl)
        n_el = sum(r.n for r in study.societies.values())
        capped = [r.name for r in study.societies.values() if r.stopped.startswith("hit the cap") and T.worst_halfwidth(r) > 0.03]
        qc = kits_base.get("voting").run_check({"failed_checks": [c["name"] for c in checks if not c["ok"]], "capped": capped,
                                                "tie_for_first": "" if story_["separated"] else f"{S.LABELS[story_['top']]} and {S.LABELS[story_['second']]}",
                                                "n_elections": min(r.n for r in study.societies.values())})

        # ---- drawing
        s.phase("Drawing", "charts")
        label = {e.name: (e.label or e.name) for e in els}
        hlp = int(round(hl * 100))
        tactical = {k: v for k, v in pooled[hl].items()}
        s.figure(F_SATISFACTION, lambda ax: C.dumbbell(ax, pooled[0.0], tactical, hlp), size=(9.5, 5.6), title="How happy does each system leave its voters?",
                 subtitle=f"Voter satisfaction: 0% is a random winner, 100% is always the best candidate. {n_el:,} elections, 95% intervals.")
        series = {sys_: {lv: pooled[lv][sys_][0] for lv in levels} for sys_ in S.SYSTEMS}
        s.figure(F_TACTICS, lambda ax: C.tactics(ax, series, levels), size=(9.5, 5.6), title="Does tactical voting break them?",
                 subtitle="Voter satisfaction as more voters vote tactically. Rank-based systems with burying tactics are the exposed ones.")
        soc_order = list(study.societies)
        M = np.array([[per_soc[n][sys_] for n in soc_order] + [pooled[0.0][sys_][0]] for sys_ in S.SYSTEMS])
        s.figure(F_SOCIETIES, lambda ax: C.heat(ax, M, [S.LABELS[x] for x in S.SYSTEMS], [label[n] for n in soc_order] + ["Average"], vmin=0.5, vmax=1.0, bold_max_col=True),
                 size=(10, 5.4), title="Does the answer depend on the society?", subtitle="Voter satisfaction with honest voters; the best system in each column is in bold.")
        s.figure(F_AGREEMENT, lambda ax: C.heat(ax, agree, [S.SHORT[x] for x in S.SYSTEMS], [S.SHORT[x] for x in S.SYSTEMS], fmt="{:.0%}", vmin=0.3, vmax=1.0),
                 size=(8.6, 6.2), title="How often do two systems pick the same winner?", subtitle="Share of elections in which both elect the same candidate, honest voters.")
        order = sorted(S.SYSTEMS, key=lambda x: -comp[x])
        crit = [c for c in T.CRITERIA]
        SC = np.array([[card[x][c] for c in crit] + [comp[x]] for x in order])
        s.figure(F_SCORECARD, lambda ax: C.heat(ax, SC, [S.LABELS[x] for x in order], [T.CRITERIA_SHORT[c] for c in crit] + ["Overall"], vmin=0.4, vmax=1.0, bold_max_col=True),
                 size=(10, 5.4), title="Grading each system on five criteria", subtitle=f"Equal weights; best in each column in bold. {S.LABELS[story_['composite_top']]} is first under {weights[story_['composite_top']] * 100:.0f}% of random weightings.")
        if grid:
            cfgs = list(grid)
            ranks = np.array([[sorted(S.SYSTEMS, key=lambda y: -grid[c]["tactical"][y]).index(x) + 1 for c in cfgs] for x in S.SYSTEMS])
            s.figure(F_ROBUST, lambda ax: C.rank_grid(ax, ranks, [f"{grid[c]['utility']}\n{grid[c]['candidates']} cand." for c in cfgs]), size=(10.5, 5.4),
                     title="Does the ranking survive other assumptions?", subtitle=f"Rank by satisfaction with {hlp}% tactical voters; 1 is best. Three utility models, three field sizes.")
        (s.exp.artifacts_dir / "diagnostics").mkdir(exist_ok=True)
        s.figure(F_PRECISION, lambda ax: C.convergence(ax, {label[n]: r.halfwidth for n, r in study.societies.items()}, st.precision), size=(8.6, 5),
                 title="How precise are the estimates?", subtitle="Elections are added until every system's interval is narrower than the target.")
        poster = R.poster(sc)
        poster.save(s.path(F_ELECTION), "PNG")
        s._note(F_ELECTION)

        # ---- tables
        s.save_table("a_scorecard.md", ["system", "honest voters", f"{hlp}% tactical", "everyone tactical", "elects Condorcet winner", "clone resistance", "overall", "first under random weights"],
                     [[S.LABELS[x], f"{pooled[0.0][x][0] * 100:.1f}% ±{1.96 * pooled[0.0][x][1] * 100:.1f}", f"{pooled[hl][x][0] * 100:.1f}% ±{1.96 * pooled[hl][x][1] * 100:.1f}",
                       f"{pooled[st.stress_level][x][0] * 100:.1f}% ±{1.96 * pooled[st.stress_level][x][1] * 100:.1f}", f"{card[x]['condorcet'] * 100:.0f}%", f"{card[x]['clone'] * 100:.1f}%",
                       f"{comp[x] * 100:.1f}", f"{weights[x] * 100:.0f}%"] for x in order],
                     title=f"Scorecard: {n_el:,} elections, {st.candidates} candidates, {st.voters:,} voters, {st.utility} utility")
        s.save_table("b_societies.md", ["system"] + [label[n] for n in soc_order], [[S.LABELS[x]] + [f"{per_soc[n][x] * 100:.1f}%" for n in soc_order] for x in S.SYSTEMS],
                     title="Voter satisfaction by society (honest voters)")
        s.save_table("c_validation.md", ["check", "result", "what it shows"], [[c["name"], "pass" if c["ok"] else "FAIL", c["detail"]] for c in checks], title="Validation")
        if grid:
            s.save_table("d_sensitivity.md", ["assumptions"] + [S.SHORT[x] for x in S.SYSTEMS],
                         [[c] + [f"{grid[c]['tactical'][x] * 100:.1f}%" for x in S.SYSTEMS] for c in grid], title=f"Satisfaction with {hlp}% tactical voters under other assumptions")

        # ---- the page and the film
        if lab:
            s.save_text(F_LAB, lab_mod.build(sc, {x: (pooled[0.0][x][0], pooled[hl][x][0]) for x in S.SYSTEMS}, level=hl))
            s.draft_ready(F_LAB, "Election Lab")
        if film:
            s.phase("Filming", "election night")
            self._film(s, sc, R, video_issues)

        # ---- the record
        res = {"settings": {k: (list(v) if isinstance(v, tuple) else v) for k, v in st.__dict__.items()}, "world_note": world_note,
               "electorates": {e.name: e.to_dict() for e in els}, "notes": notes,
               "elections": {r.name: {"n": r.n, "stopped": r.stopped} for r in study.societies.values()},
               "satisfaction": {str(lv): {x: {"vse": v[0], "se": v[1]} for x, v in pooled[lv].items()} for lv in levels},
               "by_society": {"honest": per_soc, "tactical": per_soc_t}, "condorcet": cond, "clone_violation": clones, "regret": reg,
               "agreement": {"systems": list(S.SYSTEMS), "matrix": agree.tolist()}, "scorecard": card, "composite": comp, "weight_robustness": weights,
               "rank_probability_tactical": {x: rank_t[i].tolist() for i, x in enumerate(S.SYSTEMS)}, "validation": checks, "sensitivity": grid,
               "showcase": {"winners": {k: X.LETTERS[v] for k, v in sc.winners.items()}, "condorcet_winner": X.LETTERS[sc.cw] if sc.cw >= 0 else None, "happiest": X.LETTERS[sc.best]},
               "findings": {k: v for k, v in story_.items() if k != "numbers"}, "check": qc}
        s.save_json("voting_results.json", res)
        for x in S.SYSTEMS:
            s.record(x, {"system": x}, "all_societies", {"societies": names, "candidates": st.candidates, "voters": st.voters, "tactical_share": hl, "utility": utility},
                     {"vse_honest": pooled[0.0][x][0], "vse_tactical": pooled[hl][x][0], "vse_all_tactical": pooled[st.stress_level][x][0], "condorcet_efficiency": card[x]["condorcet"],
                      "clone_violation": clones.get(x, float("nan")), "composite": comp[x]}, seed=st.seed, stage="evaluation")
        s.headline(story_["numbers"], finding=story_["finding"], next_steps=story.headline_next_steps(story_, st))
        bad = [c["name"] for c in checks if not c["ok"]]
        summary = story_["finding"] + (f" {len(checks)} of {len(checks)} validation checks passed." if not bad else f" Validation failed: {', '.join(bad)}.")
        return s.finish(summary, success=not bad, check=qc, comparison=res["satisfaction"], highlights=story_["highlights"], world=world_note)

    @staticmethod
    def _film(s, sc, R, video_issues) -> None:
        import imageio
        path = s.path(F_FILM)
        kept = []
        total = 0
        try:
            w = imageio.get_writer(path, fps=R.FPS, codec="libx264", quality=6, macro_block_size=1, pixelformat="yuv420p", ffmpeg_params=["-movflags", "+faststart"])
            for i, fr in enumerate(R.film_frames(sc)):
                w.append_data(fr)
                total += 1
                if i % 6 == 0:
                    kept.append(fr)
                if i % 60 == 0:
                    s.check_cancel()
                    s.progress(f"frame {i}", min(0.95, i / 860))
            w.close()
        except Exception as exc:
            s._warn(f"The film could not be written: {type(exc).__name__}: {exc}")
            return
        issues = video_issues(kept, max(1, R.FPS // 6))
        s.video_notes[F_FILM] = issues
        s._note(F_FILM)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_voting_systems(quality: str = "fast", societies: str = "all", candidates: int = 5, voters: int = 1001, tactical_share: float = 0.25,
                               utility: str = "linear", seed: int = 0, elections: int = 0, film: bool | None = None, sensitivity: bool | None = None, lab: bool = True) -> str:
            """Compare eight voting systems on a 2D political world: which one leaves voters happiest, with and without tactical voting.

            Args:
                quality: fast (a draft in about a minute; use it to look) or cinematic (tight 95% intervals, robustness grid, film).
                societies: all, or a comma list from world (the project's own electorate), consensus, polarized, majority_minority, fragmented, diffuse and any the user added.
                candidates: Candidates per election (3-9).
                voters: Voters per election, odd (101-3001).
                tactical_share: Share of voters who vote tactically in the headline numbers (0.05-0.5).
                utility: How voters feel distance: linear, quadratic or bounded.
                seed: Random seed; the same seed gives the same numbers.
                elections: Cap on elections per society (0 picks by quality; up to 6000).
                film: Make the election-night film (default: only for cinematic).
                sensitivity: Re-run under other utility models and candidate counts (default: only for cinematic).
                lab: Save the interactive Election Lab page.
            """
            return json.dumps(wf.run(ctx, quality=quality, societies=societies, candidates=candidates, voters=voters, tactical_share=tactical_share, utility=utility, seed=seed,
                                     elections=elections, film=film, sensitivity=sensitivity, lab=lab), indent=2, default=str)
        return run_voting_systems
