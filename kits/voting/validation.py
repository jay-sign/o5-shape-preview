"""Checks that the experiment measures what it claims to, run with every study and reported next to the results."""
from __future__ import annotations

import hashlib
from dataclasses import replace

import numpy as np

from . import reference, study as T, systems as S
from .electorate import Electorate, sample_batch, utilities


def _tennessee() -> tuple[bool, str]:
    """The textbook four-city profile: every family of rule has a different winner."""
    groups = [(42, [0, 1, 2, 3]), (26, [1, 2, 3, 0]), (15, [2, 3, 1, 0]), (17, [3, 2, 1, 0])]
    rows = []
    for n, order in groups:
        pref = np.zeros(4)
        for r, c in enumerate(order):
            pref[c] = 4 - r
        rows += [pref] * n
    U = np.array(rows)[None]
    f = S.Field(U, np.zeros((1, 100), bool), np.array([[0, 1, 3]]), np.random.default_rng(0).random((1, 4)))
    names = ["Memphis", "Nashville", "Chattanooga", "Knoxville"]
    got = {s: names[int(S.winners(s, f)[0])] for s in ("plurality", "runoff", "irv", "borda", "condorcet")}
    want = {"plurality": "Memphis", "runoff": "Nashville", "irv": "Knoxville", "borda": "Nashville", "condorcet": "Nashville"}
    return got == want, "plurality " + got["plurality"] + ", runoff " + got["runoff"] + ", IRV " + got["irv"] + ", Borda " + got["borda"] + ", Condorcet " + got["condorcet"]


def _cross_check(el: Electorate, st: T.Settings, n: int = 60) -> tuple[bool, str]:
    rng = np.random.default_rng(st.seed + 99)
    E, V, C = n, 151, st.candidates
    U = utilities(T._distances(sample_batch(el, rng, E, V), sample_batch(el, rng, E, C)), st.utility, el)
    front, tb = S.poll_leaders(U, rng), rng.random((E, C))
    agree = total = 0
    for share in (0.0, 0.5, 1.0):
        for a, b in reference.cross_check(U, rng.random((E, V)) < share, front, tb).values():
            agree += a
            total += b
    return agree == total, f"{agree} of {total} winners identical to the plain-Python reference (8 systems, 3 tactical levels)"


def _unanimity(st: T.Settings) -> tuple[bool, str]:
    """If everybody agrees, rules that pick one name elect the favourite; rating ballots may tie when two candidates round to the same score."""
    rng = np.random.default_rng(5)
    E, V, C = 40, 101, st.candidates
    U = np.repeat(rng.normal(size=(E, 1, C)), V, 1)
    f = S.Field(U, np.zeros((E, V), bool), S.poll_leaders(U, rng), rng.random((E, C)))
    fav = U[:, 0].argmax(1)
    bad = []
    for s in S.SYSTEMS:
        w = S.winners(s, f)
        if s in ("approval", "score", "star"):
            ballot = S.CAST[s](f)["A" if s == "approval" else "S"][:, 0]
            ok = (ballot[np.arange(E), w] == ballot[np.arange(E), fav]).all()      # at worst a tie with the favourite
        else:
            ok = (w == fav).all()
        if not ok:
            bad.append(s)
    return not bad, ("every system elects the unanimous favourite (rating ballots may tie at the same score)" if not bad else "failed: " + ", ".join(bad))


def _random_winner_zero(el: Electorate, st: T.Settings) -> tuple[bool, str]:
    rng = np.random.default_rng(11)
    E, V, C = 2500, 301, st.candidates
    U = utilities(T._distances(sample_batch(el, rng, E, V), sample_batch(el, rng, E, C)), st.utility, el)
    ubar = U.mean(1)
    d = ubar[np.arange(E), rng.integers(0, C, E)] - ubar.mean(1)
    b = ubar.max(1) - ubar.mean(1)
    r, se = T.vse(d, b)
    return abs(r) < 2.5 * se, f"a random winner scores {r * 100:.1f}% (95% interval ±{1.96 * se * 100:.1f}), the best candidate 100%"


def _reproducible(el: Electorate, st: T.Settings) -> tuple[bool, str]:
    s2 = replace(st, levels=(0.0, st.headline_level, st.stress_level))
    h = lambda: hashlib.sha256(b"".join(np.ascontiguousarray(T.run_batch(el, s2, 3, 40)["d"][0.0][s]).tobytes() for s in S.SYSTEMS)).hexdigest()[:12]
    a, b = h(), h()
    return a == b, f"same seed gives the same result (fingerprint {a})"


def _calibrated(el: Electorate, st: T.Settings, batches: int = 30) -> tuple[bool, str]:
    """Is the reported error bar honest? Compare the predicted standard error with the real spread over independent batches."""
    s1 = replace(st, levels=(0.0,), clones=False)
    ratios = []
    parts = [T.run_batch(el, s1, 10_000 + i, 100) for i in range(batches)]
    for name in S.SYSTEMS:
        est = [T.vse(p["d"][0.0][name], p["b"]) for p in parts]
        ratios.append(np.mean([e[1] for e in est]) / np.std([e[0] for e in est], ddof=1))
    m = float(np.mean(ratios))
    return 0.8 < m < 1.25, f"predicted error bars match the observed spread over {batches} independent runs (ratio {m:.2f}, 1.00 is perfect)"


def _condorcet_efficiency(study: T.StudyResult) -> tuple[bool, str]:
    r = [float((x.win[0.0]["condorcet"][x.cw >= 0] == x.cw[x.cw >= 0]).mean()) for x in study.societies.values()]
    return min(r) == 1.0, f"the Condorcet method elects the Condorcet winner in {min(r) * 100:.0f}% of elections that have one"


def validate(study: T.StudyResult, el: Electorate, quick: bool = False) -> list[dict]:
    """Every check as ``{name, ok, detail}``."""
    st = study.settings
    checks = [
        ("Textbook case (four cities)", _tennessee()),
        ("Fast engine matches plain-Python reference", _cross_check(el, st, 30 if quick else 60)),
        ("Unanimous electorate", _unanimity(st)),
        ("Scale of satisfaction", _random_winner_zero(el, st)),
        ("Condorcet consistency", _condorcet_efficiency(study)),
        ("Reproducible", _reproducible(el, st)),
        ("Error bars are honest", _calibrated(el, st, 12 if quick else 30)),
    ]
    return [{"name": n, "ok": bool(ok), "detail": d} for n, (ok, d) in checks]
