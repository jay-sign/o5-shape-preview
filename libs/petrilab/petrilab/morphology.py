"""Morphology: a developmental body plan. The genome builds a *shape* and a set of *organs*, and every part has a job.

A body is grown from 29 genes (each in [0, 1]):

    size            overall scale
    shape1..4       how much of each radial harmonic bends the outline (egg, ellipse, triangle, square ...)
    phase1..4       where those bends point, so an ellipse can be aligned with the direction of travel or not
    6 organ slots   each has  length (0 = absent), angle around the body, and kind
    mouth, armor    reach and bite for feeding, and a tough membrane

and organs come in three kinds, chosen by a gene, so evolution can *grow*, *lose*, *move* and *re-purpose* them:

    flagellum   thrust. Best at the back. Costs upkeep.
    spike       defence. Predators are less likely to land a bite and get hurt trying. Adds drag.
    feeler      sensing. Longer reach of the senses, best at the front. Costs upkeep.

Nothing here is decoration. The shape sets drag and capacity; organs set thrust, defence and sight; the mouth sets
how well a predator bites; armour trades speed for survival. Selection does the rest.

    body = pt.Morphology()
    brain = pt.Brain(energy=True, body=body)
"""
from __future__ import annotations

import numpy as np

from .body import Body, Trait

SLOTS = 6
HARM = 4
K_ANGLES = np.linspace(0, 2 * np.pi, 48, endpoint=False).astype(np.float32)
KINDS = ("flagellum", "spike", "feeler")


def _names():
    n = ["size"] + [f"shape{k}" for k in range(1, HARM + 1)] + [f"phase{k}" for k in range(1, HARM + 1)]
    for j in range(SLOTS):
        n += [f"organ{j}_len", f"organ{j}_angle", f"organ{j}_kind"]
    return n + ["mouth", "armor"]


NAMES = _names()


class Morphology(Body):
    """Heritable shape + organs. Drop-in replacement for :class:`Body` (``pt.Brain(body=pt.Morphology())``)."""

    def __init__(self, mutation: float = 0.06, rate: float = 0.12, organ_rate: float = 0.2, spread: float = 0.1,
                 organs: float = 0.45, seed_shape: float = 0.35, duplication: float = 0.03):
        """
        mutation    gaussian step on a gene that mutates
        rate        chance a body gene mutates at birth (organs use ``organ_rate``)
        organs      how many founder slots carry an organ (0 = start as plain blobs, 1 = every slot full)
        seed_shape  how lumpy the founders' outlines are
        """
        super().__init__([Trait(n, 0.0, 1.0, 0.5, "", "morph") for n in NAMES], mutation=mutation, rate=rate, spread=spread)
        self.organ_rate, self.organs, self.seed_shape, self.duplication = organ_rate, organs, seed_shape, duplication
        self.is_morph = True

    # ---------------------------------------------------------------- genes
    def founders(self, n: int, rng: np.random.Generator) -> np.ndarray:
        g = np.zeros((n, len(NAMES)), np.float32)
        ix = {k: i for i, k in enumerate(NAMES)}
        g[:, ix["size"]] = np.clip(0.45 + rng.standard_normal(n) * self.spread, 0, 1)
        for k in range(1, HARM + 1):
            g[:, ix[f"shape{k}"]] = rng.random(n) * self.seed_shape
            g[:, ix[f"phase{k}"]] = rng.random(n)
        for j in range(SLOTS):
            has = rng.random(n) < self.organs
            g[:, ix[f"organ{j}_len"]] = np.where(has, 0.35 + rng.random(n) * 0.4, rng.random(n) * 0.25)
            g[:, ix[f"organ{j}_angle"]] = rng.random(n)
            g[:, ix[f"organ{j}_kind"]] = rng.random(n)
        g[:, ix["mouth"]] = rng.random(n) * 0.4
        g[:, ix["armor"]] = rng.random(n) * 0.2
        return g

    def mutate_genes(self, genes: np.ndarray, rng: np.random.Generator, f: float) -> np.ndarray:
        """Per-gene mutation; organ genes use their own rate, and an organ can duplicate onto a sibling slot."""
        n = len(genes)
        rate = np.full(len(NAMES), self.rate, np.float32)
        for i, nm in enumerate(NAMES):
            if nm.startswith("organ"): rate[i] = self.organ_rate
        hit = rng.random(genes.shape) < rate * f
        out = np.clip(genes + hit * rng.standard_normal(genes.shape) * self.mutation * f, 0, 1)
        # occasional duplication: copy one slot into another (a new organ, like a gene duplication)
        dup = rng.random(n) < self.duplication * f
        for i in np.flatnonzero(dup):
            a, b = rng.choice(SLOTS, 2, replace=False)
            out[i, (1 + 2 * HARM) + 3 * b: (1 + 2 * HARM) + 3 * b + 3] = out[i, (1 + 2 * HARM) + 3 * a: (1 + 2 * HARM) + 3 * a + 3]
            out[i, (1 + 2 * HARM) + 3 * b + 1] = (out[i, (1 + 2 * HARM) + 3 * b + 1] + rng.uniform(0.1, 0.9)) % 1.0
        return out.astype(np.float32)

    # -------------------------------------------------------------- decode
    @staticmethod
    def _parts(ph: np.ndarray):
        ph = np.atleast_2d(ph)
        size = 0.6 + 0.9 * ph[:, 0]
        amp = ph[:, 1:1 + HARM] * (0.5 / np.arange(1, HARM + 1))
        phs = ph[:, 1 + HARM:1 + 2 * HARM] * 2 * np.pi
        o = ph[:, 1 + 2 * HARM: 1 + 2 * HARM + 3 * SLOTS].reshape(len(ph), SLOTS, 3)
        L = np.clip((o[..., 0] - 0.3) / 0.7, 0, 1)
        ang = o[..., 1] * 2 * np.pi
        kind = np.minimum((o[..., 2] * 3).astype(int), 2)
        mouth, armor = ph[:, -2], ph[:, -1]
        return size, amp, phs, L, ang, kind, mouth, armor

    @staticmethod
    def radius(amp, phs, theta):
        """Outline radius (mean 1) at angles ``theta`` for a batch: (n,HARM),(n,HARM),(m,) -> (n,m)."""
        k = np.arange(1, HARM + 1)[None, :, None]
        r = 1 + (amp[:, :, None] * np.cos(k * theta[None, None, :] + phs[:, :, None])).sum(1)
        return np.clip(r, 0.35, None)

    def derived(self, ph: np.ndarray) -> dict:
        size, amp, phs, L, ang, kind, mouth, armor = self._parts(ph)
        r = self.radius(amp, phs, K_ANGLES)
        xs, ys = r * np.cos(K_ANGLES), r * np.sin(K_ANGLES)
        width = (ys.max(1) - ys.min(1)) / 2          # frontal width in body radii
        length = (xs.max(1) - xs.min(1)) / 2
        flag, spk, fee = (kind == 0) * L, (kind == 1) * L, (kind == 2) * L
        back = np.maximum(0, -np.cos(ang)); front = np.maximum(0, np.cos(ang))
        thrust = 1 - np.exp(-1.2 * (flag * (0.3 + 0.7 * back)).sum(1))
        spike_len = spk.sum(1)
        spike = 1 - np.exp(-0.9 * spike_len)
        feel = (fee * (0.4 + 0.6 * front)).sum(1)
        sight = 3.0 + 6.5 * (1 - np.exp(-0.8 * feel))
        drag = 0.5 * width * size + 0.3 * spike_len + 0.5 * armor
        speed = np.clip(0.45 + 1.35 * thrust / (1 + 0.8 * drag), 0.3, 2.0)
        area = size ** 2 * (length * width)
        defense = 1 - (1 - 0.6 * spike) * (1 - 0.7 * armor)
        metab = (0.55 + 0.2 * area + 0.18 * speed ** 2 + 0.07 * flag.sum(1) + 0.1 * spike_len
                 + 0.3 * armor * size + 0.06 * fee.sum(1) + 0.2 * mouth)
        return dict(size=size.astype(np.float32), speed=speed.astype(np.float32), sight=sight.astype(np.float32),
                    metab=metab.astype(np.float32), ecap=(150.0 * size ** 1.3).astype(np.float32),
                    bite=mouth.astype(np.float32), defense=defense.astype(np.float32), spike=spike.astype(np.float32),
                    reach=(1 + 0.5 * mouth).astype(np.float32),
                    # extras for summaries
                    thrust=thrust, aspect=length / width, n_flagella=(flag > 0.05).sum(1), n_spikes=(spk > 0.05).sum(1),
                    n_feelers=(fee > 0.05).sum(1), armor=armor, mouth=mouth, area=area)

    #: statistics logged every 100 steps (name -> unit)
    SUMMARY = {"speed": "x", "sight": "cells", "defense": "", "metab": "x", "area": "", "aspect": "",
               "n_flagella": "", "n_spikes": "", "n_feelers": "", "armor": "", "mouth": "", "thrust": ""}

    def summary(self, ph: np.ndarray) -> dict:
        d = self.derived(ph)
        return {k: d[k].astype(np.float32) for k in self.SUMMARY}

    # ------------------------------------------------------------- geometry
    def geometry(self, ph_row: np.ndarray) -> dict:
        """Everything needed to draw one body, in a frame where +x is forward and the mean radius is 1."""
        size, amp, phs, L, ang, kind, mouth, armor = self._parts(ph_row)
        th = np.linspace(0, 2 * np.pi, 64, endpoint=False)
        r = self.radius(amp, phs, th)[0]
        organs = []
        for j in range(SLOTS):
            if L[0, j] > 0.05:
                a = float(ang[0, j])
                rb = float(self.radius(amp, phs, np.array([a]))[0, 0])
                organs.append(dict(kind=KINDS[int(kind[0, j])], angle=a, length=float(L[0, j]), base=rb))
        return dict(scale=float(size[0]), outline=np.stack([r * np.cos(th), r * np.sin(th)], 1), organs=organs,
                    mouth=float(mouth[0]), armor=float(armor[0]))

    def compact(self, ph_row: np.ndarray) -> list:
        """A small JSON-able description of one body for the browser: genes rounded to 2 places."""
        return [round(float(v), 2) for v in np.asarray(ph_row).ravel()]


def paths(geom: dict, cx: float, cy: float, rad: float, heading: float, t: float = 0.0, phase: float = 0.0):
    """Backend-neutral drawing instructions for one organism, back to front.

    Returns ``[(role, kind, data, width)]`` where kind is ``poly`` (list of points), ``line`` (polyline) or ``dot``
    ``(x, y, r)``. Widths are in units of ``rad``. Roles: flagellum, spike, feeler, body, rim, mouth, nucleus.
    """
    ch, sh = np.cos(heading), np.sin(heading)
    R = rad * geom["scale"]
    def tf(u, v):                                          # body frame (forward = +x) -> canvas
        return (cx + R * (u * ch - v * sh), cy + R * (u * sh + v * ch))
    out = []
    for o in geom["organs"]:
        a, L, rb = o["angle"], o["length"], o["base"]
        ca, sa = np.cos(a), np.sin(a)
        bx, by = ca * rb * 0.92, sa * rb * 0.92
        if o["kind"] == "flagellum":
            ln, pts = 1.9 * L + 0.25, []
            for k in range(11):
                u = k / 10
                wob = np.sin(t * 0.55 + phase - k * 0.8) * (0.06 + 0.2 * L) * u * 1.6
                pts.append(tf(bx + ca * ln * u - sa * wob, by + sa * ln * u + ca * wob))
            out.append(("flagellum", "line", pts, 0.2))
        elif o["kind"] == "spike":
            ln = 0.28 + 0.95 * L
            hw = 0.11 + 0.05 * L
            out.append(("spike", "poly", [tf(bx - sa * hw, by + ca * hw), tf(bx + ca * ln, by + sa * ln), tf(bx + sa * hw, by - ca * hw)], 0))
        else:
            ln = 0.4 + 1.5 * L
            bend = 0.18 * np.sin(t * 0.3 + phase + a)
            pts = [tf(bx + ca * ln * u - sa * bend * u * u, by + sa * ln * u + ca * bend * u * u) for u in np.linspace(0, 1, 7)]
            out.append(("feeler", "line", pts, 0.08))
            out.append(("feeler", "dot", (*pts[-1], 0.1 * rad * geom["scale"]), 0))
    poly = [tf(float(x), float(y)) for x, y in geom["outline"]]
    out.append(("body", "poly", poly, 0))
    if geom["armor"] > 0.22:
        out.append(("rim", "line", poly + [poly[0]], 0.06 + 0.2 * geom["armor"]))
    if geom["mouth"] > 0.12:
        m = geom["mouth"]
        fr = float(np.interp(0, np.linspace(-np.pi, np.pi, len(geom["outline"])), np.roll(np.hypot(*geom["outline"].T), len(geom["outline"]) // 2)))
        out.append(("mouth", "poly", [tf(fr * .55, -m * .34), tf(fr * 1.0, -m * .2), tf(fr * 1.0, m * .2), tf(fr * .55, m * .34)], 0))
    nx, ny = tf(0.15, 0.0)
    out.append(("nucleus", "dot", (nx, ny, 0.2 * R), 0))
    return out
