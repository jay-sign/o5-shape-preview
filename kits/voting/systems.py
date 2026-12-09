"""Eight voting rules on identical voters, vectorised over many elections at once.

Shapes: E elections, V voters, C candidates. ``Field.U`` holds every voter's honest utility for every candidate.
Each rule has two halves, so each can be tested alone:

* ``cast``  turns utilities into ballots, honestly or tactically (``Field.strat`` marks the tactical voters);
* ``tally`` turns ballots into one winner per election, breaking exact ties with the shared random ``Field.tb``.

Tactical voters follow the simple heuristics from the voting-theory literature (Quinn's VSE studies, Smith's Bayesian
regret): they read an honest first-choice poll, take its leaders, and then
  * plurality: vote for the better of the top two (compromise);   two-round and IRV: the better of the top three;
  * Borda and Condorcet: bury the rival, the worse of the top two, last;
  * approval, score, STAR: exaggerate to 0 or max around the midpoint of the top two.
These are typical tactics, not worst cases, so the vulnerability they show is a floor, not a ceiling.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BIG = 1e9
LEVELS = 5                                  # score ballots are whole numbers 0..5
SYSTEMS = ("plurality", "runoff", "irv", "borda", "approval", "score", "star", "condorcet")
LABELS = {"plurality": "Plurality", "runoff": "Two-round runoff", "irv": "Ranked-choice (IRV)", "borda": "Borda count",
          "approval": "Approval", "score": "Score", "star": "STAR", "condorcet": "Condorcet (Schulze)"}
SHORT = {"plurality": "Plurality", "runoff": "Runoff", "irv": "IRV", "borda": "Borda", "approval": "Approval", "score": "Score",
         "star": "STAR", "condorcet": "Condorcet"}
FAMILY = {"plurality": "pick one", "runoff": "pick one", "irv": "rank", "borda": "rank", "condorcet": "rank",
          "approval": "rate", "score": "rate", "star": "rate"}


@dataclass
class Field:
    U: np.ndarray            # (E,V,C) honest utility
    strat: np.ndarray        # (E,V) bool, tactical voters
    front: np.ndarray        # (E,3) poll leaders, best first
    tb: np.ndarray           # (E,C) tie-break noise in [0,1)


# ---------------------------------------------------------------- helpers
def _gather(front_ids: np.ndarray, V: int) -> np.ndarray:
    return np.broadcast_to(front_ids[:, None, :], (front_ids.shape[0], V, front_ids.shape[1]))


def _best_of(U: np.ndarray, ids: np.ndarray):
    """Per voter, the candidate among ``ids`` they like most, and their utilities for ``ids``. ids: (E,k)."""
    g = _gather(ids, U.shape[1])
    ui = np.take_along_axis(U, g, 2)
    j = ui.argmax(2)
    return np.take_along_axis(g, j[..., None], 2)[..., 0], ui, g


def honest_scores(U: np.ndarray) -> np.ndarray:
    lo, hi = U.min(2, keepdims=True), U.max(2, keepdims=True)
    return np.rint(LEVELS * (U - lo) / (hi - lo + 1e-12))


def honest_approval(U: np.ndarray) -> np.ndarray:
    return U > U.mean(2, keepdims=True)


def pairwise(P: np.ndarray) -> np.ndarray:
    """``pw[e,i,j]`` = voters who rank i above j."""
    return (P[:, :, :, None] > P[:, :, None, :]).sum(1)


def condorcet_winner_loser(pw: np.ndarray):
    """Index of the Condorcet winner and loser per election, -1 where there is none."""
    E, C, _ = pw.shape
    beats = pw > pw.transpose(0, 2, 1)
    eye = np.eye(C, dtype=bool)[None]
    win = (beats | eye).all(2)
    lose = ((pw.transpose(0, 2, 1) > pw) | eye).all(2)
    cw = np.where(win.any(1), win.argmax(1), -1)
    cl = np.where(lose.any(1), lose.argmax(1), -1)
    return cw, cl


def _pick(total: np.ndarray, tb: np.ndarray) -> np.ndarray:
    return (total + 0.5 * tb).argmax(1)


def _counts(first: np.ndarray, C: int) -> np.ndarray:
    E = first.shape[0]
    return np.bincount((first + C * np.arange(E)[:, None]).ravel(), minlength=E * C).reshape(E, C)


# ---------------------------------------------------------------- casting
def _compromise(f: Field, k: int) -> dict:
    fav, _, _ = _best_of(f.U, f.front[:, :k])
    boost = np.zeros_like(f.U)
    np.put_along_axis(boost, fav[..., None], BIG, 2)
    return {"P": f.U + np.where(f.strat[..., None], boost, 0.0), "U": f.U}


def _bury(f: Field) -> dict:
    ids = f.front[:, :2]
    g = _gather(ids, f.U.shape[1])
    ui = np.take_along_axis(f.U, g, 2)
    rival = np.take_along_axis(g, ui.argmin(2)[..., None], 2)[..., 0]
    pen = np.zeros_like(f.U)
    np.put_along_axis(pen, rival[..., None], -BIG, 2)
    return {"P": f.U + np.where(f.strat[..., None], pen, 0.0)}


def _midpoint_approval(f: Field) -> np.ndarray:
    ui = np.take_along_axis(f.U, _gather(f.front[:, :2], f.U.shape[1]), 2)
    return f.U >= ui.mean(2, keepdims=True)


def _cast_approval(f: Field) -> dict:
    return {"A": np.where(f.strat[..., None], _midpoint_approval(f), honest_approval(f.U))}


def _cast_score(f: Field) -> dict:
    return {"S": np.where(f.strat[..., None], LEVELS * _midpoint_approval(f), honest_scores(f.U))}


CAST = {
    "plurality": lambda f: _compromise(f, 2),
    "runoff": lambda f: _compromise(f, 3),
    "irv": lambda f: _compromise(f, 3),
    "borda": _bury,
    "condorcet": _bury,
    "approval": _cast_approval,
    "score": _cast_score,
    "star": _cast_score,
}


# ---------------------------------------------------------------- tallying
def _plurality(b, tb):
    P = b["P"]
    return _pick(_counts(P.argmax(2), P.shape[2]), tb)


def _runoff(b, tb):
    P, U = b["P"], b["U"]
    E, V, C = P.shape
    order = np.argsort(-(_counts(P.argmax(2), C) + 0.5 * tb), 1)
    a, c = order[:, 0], order[:, 1]
    ua = np.take_along_axis(U, a[:, None, None].repeat(V, 1), 2)[..., 0]
    uc = np.take_along_axis(U, c[:, None, None].repeat(V, 1), 2)[..., 0]
    na = (ua > uc).sum(1)
    nc = (uc > ua).sum(1)
    return np.where(na > nc, a, np.where(nc > na, c, np.where(tb[np.arange(E), a] >= tb[np.arange(E), c], a, c)))


def _irv(b, tb):
    P = b["P"]
    E, V, C = P.shape
    active = np.ones((E, C), bool)
    for _ in range(C - 1):
        first = np.where(active[:, None, :], P, -np.inf).argmax(2)
        cnt = _counts(first, C) + 0.5 * tb
        out = np.where(active, cnt, np.inf).argmin(1)
        active[np.arange(E), out] = False
    return active.argmax(1)


def _borda(b, tb):
    P = b["P"]
    pts = np.argsort(np.argsort(P, 2), 2)
    return _pick(pts.sum(1), tb)


def schulze_winners(pw: np.ndarray, tb: np.ndarray) -> np.ndarray:
    E, C, _ = pw.shape
    p = np.where(pw > pw.transpose(0, 2, 1), pw, 0).astype(np.int64)
    for k in range(C):
        p = np.maximum(p, np.minimum(p[:, :, k:k + 1], p[:, k:k + 1, :]))
    ok = (p >= p.transpose(0, 2, 1)) | np.eye(C, dtype=bool)[None]
    return np.where(ok.all(2), tb, -1.0).argmax(1)


def _condorcet(b, tb):
    return schulze_winners(pairwise(b["P"]), tb)


def _approval(b, tb):
    return _pick(b["A"].sum(1), tb)


def _score(b, tb):
    return _pick(b["S"].sum(1), tb)


def _star(b, tb):
    S = b["S"]
    E, V, C = S.shape
    tot = S.sum(1)
    order = np.argsort(-(tot + 0.5 * tb), 1)
    a, c = order[:, 0], order[:, 1]
    sa = np.take_along_axis(S, a[:, None, None].repeat(V, 1), 2)[..., 0]
    sc = np.take_along_axis(S, c[:, None, None].repeat(V, 1), 2)[..., 0]
    return np.where((sc > sa).sum(1) > (sa > sc).sum(1), c, a)


TALLY = {"plurality": _plurality, "runoff": _runoff, "irv": _irv, "borda": _borda, "approval": _approval, "score": _score,
         "star": _star, "condorcet": _condorcet}


def winners(system: str, f: Field) -> np.ndarray:
    """The winning candidate index of every election under ``system``."""
    return TALLY[system](CAST[system](f), f.tb)


def poll_leaders(U: np.ndarray, rng: np.random.Generator, noise: float = 0.03, k: int = 3) -> np.ndarray:
    """What an honest first-choice poll with sampling noise would show: the ``k`` leaders, best first."""
    E, V, C = U.shape
    share = _counts(U.argmax(2), C) / V + rng.normal(0, noise, (E, C))
    return np.argsort(-share, 1)[:, :min(k, C)]
