"""Slow, plain-Python versions of every tally, written from the textbook definitions with no numpy tricks.

They exist to check ``systems.py``: the vectorised engine must pick the same winner as these on every election
(``cross_check``). Ties are broken the same way (highest ``tb`` among the tied), so agreement can be exact.
"""
from __future__ import annotations

import numpy as np

from . import systems as S


def _best(candidates, score, tb):
    top = max(score[c] for c in candidates)
    return max((c for c in candidates if score[c] == top), key=lambda c: tb[c])


def _worst(candidates, score, tb):
    low = min(score[c] for c in candidates)
    return min((c for c in candidates if score[c] == low), key=lambda c: tb[c])


def _ranking(row):
    return sorted(range(len(row)), key=lambda c: -row[c])


def plurality(P, tb):
    C = P.shape[1]
    score = [0] * C
    for v in range(P.shape[0]):
        score[_ranking(P[v])[0]] += 1
    return _best(range(C), score, tb)


def runoff(P, U, tb):
    C = P.shape[1]
    score = [0] * C
    for v in range(P.shape[0]):
        score[_ranking(P[v])[0]] += 1
    first = _best(range(C), score, tb)
    second = _best([c for c in range(C) if c != first], score, tb)
    a = sum(1 for v in range(U.shape[0]) if U[v, first] > U[v, second])
    c = sum(1 for v in range(U.shape[0]) if U[v, second] > U[v, first])
    if a != c:
        return first if a > c else second
    return first if tb[first] >= tb[second] else second


def irv(P, tb):
    alive = list(range(P.shape[1]))
    while len(alive) > 1:
        score = {c: 0 for c in alive}
        for v in range(P.shape[0]):
            for c in _ranking(P[v]):
                if c in alive:
                    score[c] += 1
                    break
        alive.remove(_worst(alive, score, tb))
    return alive[0]


def borda(P, tb):
    C = P.shape[1]
    score = [0] * C
    for v in range(P.shape[0]):
        for points, c in enumerate(reversed(_ranking(P[v]))):
            score[c] += points
    return _best(range(C), score, tb)


def approval(A, tb):
    C = A.shape[1]
    return _best(range(C), [int(A[:, c].sum()) for c in range(C)], tb)


def score(Sb, tb):
    C = Sb.shape[1]
    return _best(range(C), [int(Sb[:, c].sum()) for c in range(C)], tb)


def star(Sb, tb):
    C = Sb.shape[1]
    tot = [int(Sb[:, c].sum()) for c in range(C)]
    a = _best(range(C), tot, tb)
    c = _best([x for x in range(C) if x != a], tot, tb)
    pa = sum(1 for v in range(Sb.shape[0]) if Sb[v, a] > Sb[v, c])
    pc = sum(1 for v in range(Sb.shape[0]) if Sb[v, c] > Sb[v, a])
    return c if pc > pa else a


def schulze(P, tb):
    C = P.shape[1]
    d = [[sum(1 for v in range(P.shape[0]) if P[v, i] > P[v, j]) if i != j else 0 for j in range(C)] for i in range(C)]
    p = [[d[i][j] if d[i][j] > d[j][i] else 0 for j in range(C)] for i in range(C)]
    for k in range(C):
        for i in range(C):
            if i == k:
                continue
            for j in range(C):
                if j == i or j == k:
                    continue
                p[i][j] = max(p[i][j], min(p[i][k], p[k][j]))
    winners = [i for i in range(C) if all(p[i][j] >= p[j][i] for j in range(C) if j != i)]
    return max(winners, key=lambda c: tb[c])


def winner(system: str, ballots: dict, tb) -> int:
    """The reference winner of one election (``ballots`` arrays have no election axis)."""
    if system == "plurality":
        return plurality(ballots["P"], tb)
    if system == "runoff":
        return runoff(ballots["P"], ballots["U"], tb)
    if system == "irv":
        return irv(ballots["P"], tb)
    if system == "borda":
        return borda(ballots["P"], tb)
    if system == "condorcet":
        return schulze(ballots["P"], tb)
    if system == "approval":
        return approval(ballots["A"], tb)
    if system == "score":
        return score(ballots["S"], tb)
    if system == "star":
        return star(ballots["S"], tb)
    raise ValueError(system)


def cross_check(U: np.ndarray, strat: np.ndarray, front: np.ndarray, tb: np.ndarray) -> dict:
    """Run every system on these elections in both engines. Returns ``{system: (agreeing, total)}``."""
    f = S.Field(U, strat, front, tb)
    out = {}
    for name in S.SYSTEMS:
        ballots = S.CAST[name](f)
        fast = S.TALLY[name](ballots, tb)
        ok = sum(int(fast[e] == winner(name, {k: v[e] for k, v in ballots.items()}, tb[e])) for e in range(U.shape[0]))
        out[name] = (ok, int(U.shape[0]))
    return out
