"""Turn the numbers into the sentences a presenter needs. Every claim is computed here from the results, none is written in advance."""
from __future__ import annotations

import numpy as np

from . import study as T, systems as S

L = S.LABELS


def _pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}%"


def findings(study: T.StudyResult, card: dict, weights: dict, rank_tactical: np.ndarray, composite: dict, grid: dict | None = None) -> dict:
    st = study.settings
    hl = int(round(st.headline_level * 100))
    honest, tact, stress = T.pooled_vse(study, 0.0), T.pooled_vse(study, st.headline_level), T.pooled_vse(study, st.stress_level)
    order = sorted(S.SYSTEMS, key=lambda s: -tact[s][0])
    top, second, worst = order[0], order[1], order[-1]
    n_el = sum(r.n for r in study.societies.values())
    # paired gap between the two best at the headline level, pooled over societies
    gaps = [T.vse_diff(r.d[st.headline_level][top], r.d[st.headline_level][second], r.b) for r in study.societies.values()]
    gap = float(np.mean([g[0] for g in gaps]))
    gap_se = float(np.sqrt(sum(g[1] ** 2 for g in gaps)) / len(gaps))
    separated = abs(gap) > 1.96 * gap_se
    p_top = float(rank_tactical[S.SYSTEMS.index(top), 0])
    drops = {s: honest[s][0] - stress[s][0] for s in S.SYSTEMS}
    fragile = sorted(S.SYSTEMS, key=lambda s: -drops[s])[:2]
    gains = {s: tact[s][0] - honest[s][0] for s in S.SYSTEMS}
    gainer = max(gains, key=gains.get)
    comp_top = max(composite, key=composite.get)
    comp_share = weights[comp_top]
    best_honest = max(S.SYSTEMS, key=lambda s: honest[s][0])

    parts = [f"Across {n_el:,} simulated elections in {len(study.societies)} kinds of society, {L[top]} left voters happiest "
             f"({_pct(tact[top][0])} of the best possible outcome with {hl}% tactical voters, {_pct(honest[top][0])} if everyone votes honestly), "
             f"{'ahead of' if separated else 'statistically tied with'} {L[second]} ({_pct(tact[second][0])}); {L[worst]} came last at {_pct(tact[worst][0])}."]
    parts.append(f"Scored on five criteria with equal weight, {L[comp_top]} ranks first overall, and stays first under {_pct(comp_share, 0)} of random weightings of what matters.")
    finding = " ".join(parts)

    highlights = [
        f"Honest voters: {L[best_honest]} is the most satisfying system at {_pct(honest[best_honest][0])}; plurality gets {_pct(honest['plurality'][0])}.",
        f"Tactical voting is not equally harmful: if every voter is tactical, {L[fragile[0]]} falls from {_pct(honest[fragile[0]][0])} to {_pct(stress[fragile[0]][0])} and {L[fragile[1]]} from {_pct(honest[fragile[1]][0])} to {_pct(stress[fragile[1]][0])}.",
        (f"{L[gainer]} actually improves with tactical voters ({_pct(honest[gainer][0])} to {_pct(tact[gainer][0])} at {hl}%), because voters stop wasting ballots on candidates who cannot win."
         if gains[gainer] > 0.005 else "No system improves meaningfully when voters turn tactical."),
        f"The Condorcet method elects the Condorcet winner by construction; plurality does so only {_pct(card['plurality']['condorcet'], 0)} of the time and IRV {_pct(card['irv']['condorcet'], 0)}.",
    ]
    if grid:                                                  # does the verdict survive other assumptions? computed, not asserted
        n_cfg = len(grid)
        best_in = {k: max(g["tactical"].values()) for k, g in grid.items()}
        tier = [x for x in S.SYSTEMS if all(best_in[k] - g["tactical"][x] <= 0.01 for k, g in grid.items())]
        firsts = {x: sum(1 for g in grid.values() if max(S.SYSTEMS, key=lambda y: g["tactical"][y]) == x) for x in S.SYSTEMS}
        lasts = [x for x in S.SYSTEMS if all(min(S.SYSTEMS, key=lambda y: g["tactical"][y]) == x for g in grid.values())]
        lead = max(firsts, key=firsts.get)
        if tier:
            names_ = " and ".join(L[x] for x in tier)
            msg = (f"Across {n_cfg} other assumption sets (3 utility models by 3 field sizes), {names_} stay{'' if len(tier) > 1 else 's'} within a point of the best in every one; "
                   f"the leader among the top systems shifts ({L[lead]} first in {firsts[lead]} of {n_cfg})")
        else:
            msg = f"The leader changes with the assumptions: {L[lead]} is first in only {firsts[lead]} of {n_cfg} sets"
        highlights.append(msg + (f", and {L[lasts[0]]} is last in all of them." if lasts else "."))
    highlights.append("Caveat: satisfaction is measured as closeness to the winner, a utilitarian yardstick that rating ballots (score, STAR) are built to serve, and Condorcet consistency "
                      "is a criterion Condorcet methods meet by definition. Voters here are rational spatial agents; real voters are not.")
    if grid:                                                  # the claim an audience can check: how often the leader stays within a point of the best
        near = sum(1 for g in grid.values() if max(g["tactical"].values()) - g["tactical"][top] <= 0.01)
        fourth = (f"{near} of {len(grid)}", f"assumption sets in which {L[top]} is within a point of the best")
    else:
        fourth = (f"{p_top * 100:.0f}%", f"chance {L[top]} stays first when the same elections are resampled (same assumptions)")
    numbers = [(_pct(tact[top][0]), f"voter satisfaction under {L[top]} ({hl}% tactical voters)"),
               (_pct(tact["plurality"][0]), "voter satisfaction under plurality"),
               (f"{n_el:,}", "elections simulated"), fourth]
    return {"finding": finding, "highlights": highlights, "numbers": numbers, "top": top, "second": second, "worst": worst, "separated": separated,
            "gap": gap, "gap_se": gap_se, "composite_top": comp_top, "fragile": fragile, "gainer": gainer, "p_top": p_top}


def headline_next_steps(f: dict, st: T.Settings) -> str:
    steps = ["Open election_lab.html and drag the candidates to see the systems disagree", "Change the tactical share or the society to test a claim"]
    if not f["separated"]:
        steps.insert(0, f"Run more elections: {L[f['top']]} and {L[f['second']]} are not yet separated")
    return "; ".join(steps)
