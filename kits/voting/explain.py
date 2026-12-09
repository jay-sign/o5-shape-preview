"""One election, told round by round: the data behind the film, the map and the interactive page."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import systems as S
from .electorate import Electorate, sample_batch, utilities
from .study import Settings, _distances, _rng

LETTERS = "ABCDEFGHI"


@dataclass
class Showcase:
    el: Electorate
    voters: np.ndarray            # (V,2)
    cands: np.ndarray             # (C,2)
    U: np.ndarray                 # (V,C) honest utility
    tb: np.ndarray                # (C,)
    winners: dict                 # system -> candidate index, honest voters
    cw: int
    best: int                     # candidate who makes the electorate happiest
    seed_batch: int = 0

    @property
    def C(self) -> int:
        return self.cands.shape[0]


@dataclass
class Round:
    title: str
    caption: str
    values: np.ndarray            # (C,) what the bars show
    unit: str
    alive: np.ndarray             # (C,) bool, still in the race
    choice: np.ndarray            # (V,) candidate each voter is backing in this round, -1 for nobody
    winner: int = -1
    finalists: tuple = ()
    eliminated: int = -1
    extra: dict = field(default_factory=dict)


def pick_showcase(el: Electorate, st: Settings, search: int = 400, min_distinct: int = 4) -> Showcase:
    """Search a batch of elections for the most revealing one: many different winners, and a clear best candidate."""
    E, V, C = search, st.voters, st.candidates
    rng = _rng(st.seed, el.name, 777_000)
    voters, cands = sample_batch(el, rng, E, V), sample_batch(el, rng, E, C)
    U = utilities(_distances(voters, cands), st.utility, el)
    tb = rng.random((E, C))
    f = S.Field(U, np.zeros((E, V), bool), S.poll_leaders(U, rng), tb)
    W = np.stack([S.winners(s, f) for s in S.SYSTEMS], 1)
    distinct = np.array([len(set(w)) for w in W])
    cw, cl = S.condorcet_winner_loser(S.pairwise(U))
    ubar = U.mean(1)
    best = ubar.argmax(1)
    # reward disagreement, prefer a Condorcet winner to exist, and break ties by how badly plurality did
    gap = ubar.max(1) - ubar[np.arange(E), W[:, 0]]
    score = np.minimum(distinct, 5) * 10 + (cw >= 0) * 4 + gap / (np.abs(ubar).mean(1) + 1e-9)
    ok = distinct >= min(min_distinct, distinct.max())
    i = int(np.where(ok, score, -1).argmax())
    return Showcase(el, voters[i], cands[i], U[i], tb[i], {s: int(W[i, k]) for k, s in enumerate(S.SYSTEMS)}, int(cw[i]), int(best[i]))


def _counts(first: np.ndarray, C: int) -> np.ndarray:
    return np.bincount(first, minlength=C).astype(float)


def rounds(sc: Showcase, system: str) -> list[Round]:
    """Honest-voter tally of ``system`` on the showcase election, as the steps a viewer would follow."""
    U, tb, C = sc.U, sc.tb, sc.C
    V = U.shape[0]
    L = LETTERS
    fav = U.argmax(1)
    alive = np.ones(C, bool)
    out: list[Round] = []
    top = lambda v, mask=None: int(np.argmax(np.where(np.ones(C, bool) if mask is None else mask, v + 0.5 * tb, -np.inf)))
    if system == "plurality":
        c = _counts(fav, C)
        out.append(Round("Everyone votes for one candidate", f"Most first-choice votes wins. {L[top(c)]} takes it with {c.max() / V:.0%}.", c, "votes", alive, fav, winner=top(c)))
    elif system == "runoff":
        c = _counts(fav, C)
        a = top(c)
        b = top(c, np.arange(C) != a)
        out.append(Round("Round one: everyone votes for one candidate", f"Nobody is out of it yet. {L[a]} and {L[b]} lead.", c, "votes", alive, fav, finalists=(a, b)))
        ab = np.where(U[:, a] > U[:, b], a, b)
        c2 = _counts(ab, C)
        w = top(c2, np.arange(C) == a) if c2[a] >= c2[b] else b
        al = np.isin(np.arange(C), [a, b])
        out.append(Round("Round two: the top two go head to head", f"Everyone picks the one they prefer. {L[w]} wins {c2[w] / V:.0%}.", c2, "votes", al, ab, winner=w, finalists=(a, b)))
    elif system == "irv":
        al = alive.copy()
        for r in range(C):
            ch = np.where(al[None, :], U, -np.inf).argmax(1)
            c = _counts(ch, C)
            lead = int(c.argmax())
            if c[lead] > V / 2:
                out.append(Round(f"Round {r + 1}: count first choices among those still in",
                                 f"{L[lead]} has {c[lead] / V:.0%}, a majority of the ballots that are left. {L[lead]} wins.", c, "votes", al.copy(), ch, winner=lead))
                break
            lo = int(np.argmin(np.where(al, c + 0.5 * tb, np.inf)))
            out.append(Round(f"Round {r + 1}: count first choices among those still in",
                             f"Nobody has a majority. {L[lo]} has the fewest ({c[lo] / V:.0%}) and is eliminated; their voters move to their next choice.",
                             c, "votes", al.copy(), ch, eliminated=lo))
            al[lo] = False
    elif system == "borda":
        pts = np.argsort(np.argsort(U, 1), 1).sum(0).astype(float)
        out.append(Round("Every rank earns points", f"A voter's top choice gets {C - 1} points, the next {C - 2}, down to zero. {L[top(pts)]} collects the most.", pts, "points", alive, fav, winner=top(pts)))
    elif system == "approval":
        ap = S.honest_approval(U[None])[0].sum(0).astype(float)
        out.append(Round("Approve everyone you could live with", f"Each voter approves every candidate above their own average. {L[top(ap)]} is approved by the most people.", ap, "approvals", alive, fav, winner=top(ap)))
    elif system == "score":
        tot = S.honest_scores(U[None])[0].sum(0)
        out.append(Round("Score every candidate from 0 to 5", f"Totals decide. {L[top(tot)]} has the highest total score.", tot, "points", alive, fav, winner=top(tot)))
    elif system == "star":
        Sb = S.honest_scores(U[None])[0]
        tot = Sb.sum(0)
        a = top(tot)
        b = top(tot, np.arange(C) != a)
        out.append(Round("Score every candidate from 0 to 5", f"The two highest totals, {L[a]} and {L[b]}, go to an automatic runoff.", tot, "points", alive, fav, finalists=(a, b)))
        pa, pb = int((Sb[:, a] > Sb[:, b]).sum()), int((Sb[:, b] > Sb[:, a]).sum())
        w = b if pb > pa else a
        ab = np.where(Sb[:, a] >= Sb[:, b], a, b)
        ab = np.where(Sb[:, a] == Sb[:, b], -1, ab)
        out.append(Round("Automatic runoff", f"Each ballot counts for whichever finalist it scores higher. {L[w]} wins that head-to-head, {max(pa, pb)} ballots to {min(pa, pb)} (the rest score them equally).",
                         np.where(np.arange(C) == a, pa, np.where(np.arange(C) == b, pb, 0)).astype(float), "votes", np.isin(np.arange(C), [a, b]), ab, winner=w, finalists=(a, b)))
    elif system == "condorcet":
        pw = S.pairwise(U[None])[0]
        wins = (pw > pw.T).sum(1).astype(float)
        w = int(S.schulze_winners(pw[None], tb[None])[0])
        cyc = sc.cw < 0
        out.append(Round("Every candidate against every other", (f"{L[w]} beats every rival head to head: the Condorcet winner." if not cyc else f"No candidate beats everyone, so the Schulze rule picks {L[w]}."),
                         wins, "head-to-head wins", alive, fav, winner=w, extra={"pairwise": pw.tolist()}))
    else:
        raise ValueError(system)
    return out
