"""The electorate: voters and candidates as points on a 2D political plane.

Position is opinion. The plane is ``width`` x ``height`` metres (1 m = one unit of political distance); x runs from
economic left to right, y from authoritarian (top) to libertarian (bottom), the same orientation as the world's image.
An electorate is a mixture of **blocs** (a Gaussian blob of voters each), the way ``kernel.world_electorate`` stores a
2D world. ``sample_batch`` draws many independent elections at once; every election gets its own jittered copy of the
blocs, so conclusions are about the *kind* of society, not about one lucky picture.
"""
from __future__ import annotations

import numpy as np

from kernel.world_electorate import Bloc, Electorate, density, random_electorate, region_name  # noqa: F401  (the world and its data model live in the kernel)


def sample_batch(el: Electorate, rng: np.random.Generator, n_elections: int, n_points: int, jitter: bool = True) -> np.ndarray:
    """``(n_elections, n_points, 2)`` positions. With ``jitter`` each election moves, resizes and re-weights its blocs a little."""
    sh, mu, sg, rho = el.arrays()
    E, B = n_elections, len(sh)
    shares = np.broadcast_to(sh, (E, B)).copy()
    mus = np.broadcast_to(mu, (E, B, 2)).copy()
    sgs = np.broadcast_to(sg, (E, B, 2)).copy()
    if jitter:
        mus += rng.normal(0, 0.03 * min(el.width, el.height), mus.shape)
        sgs *= np.exp(rng.normal(0, 0.10, sgs.shape))
        shares *= np.exp(rng.normal(0, 0.20, shares.shape))
        shares /= shares.sum(1, keepdims=True)
    which = (rng.random((E, n_points))[:, :, None] > np.cumsum(shares, 1)[:, None, :]).sum(2).clip(0, B - 1)
    m = np.take_along_axis(mus, which[..., None], 1)
    s = np.take_along_axis(sgs, which[..., None], 1)
    r = rho[which]
    bounds = np.array([el.width, el.height])
    out = np.empty((E, n_points, 2))
    todo = np.ones((E, n_points), bool)
    for _ in range(40):                                       # truncated Gaussians: redraw whoever fell outside the world (no pile-up on the walls)
        z1, z2 = rng.normal(size=(E, n_points)), rng.normal(size=(E, n_points))
        x = m[..., 0] + s[..., 0] * z1
        y = m[..., 1] + s[..., 1] * (r * z1 + np.sqrt(1 - r * r) * z2)
        pt = np.stack([x, y], -1)
        inside = ((pt >= 0) & (pt <= bounds)).all(-1)
        take = todo & inside
        out[take] = pt[take]
        todo &= ~inside
        if not todo.any():
            break
    if todo.any():                                            # a bloc almost entirely outside the world: fall back to the nearest edge
        out[todo] = np.clip(pt[todo], 0.0, bounds)
    return out


def utilities(dist: np.ndarray, model: str, el: Electorate) -> np.ndarray:
    """Voter utility of each candidate from the voter-candidate distance (higher is happier)."""
    if model == "linear":
        return -dist
    if model == "quadratic":
        return -dist * dist
    if model == "bounded":
        h = 0.25 * el.width
        return np.exp(-dist * dist / (2 * h * h))
    raise ValueError("utility must be linear, quadratic or bounded")


UTILITY_MODELS = ("linear", "quadratic", "bounded")


