"""Stylised building footprints. All shapes are centred on the origin and given in metres."""
from __future__ import annotations
import numpy as np
from .geo import chaikin, rotate

SHAPES = ("rect", "L", "T", "U", "plus", "octagon", "round", "hex", "notch", "trapezoid", "slab")


def make_shape(kind: str, w: float, d: float, rng: np.random.Generator | None = None) -> np.ndarray:
    rng = rng or np.random.default_rng()
    hw, hd = w / 2, d / 2
    r = lambda a, b: float(rng.uniform(a, b))
    if kind == "L":
        cx, cy = r(0.35, 0.6) * w, r(0.35, 0.6) * d
        pts = [(-hw, -hd), (hw, -hd), (hw, -hd + cy), (-hw + cx, -hd + cy), (-hw + cx, hd), (-hw, hd)]
    elif kind == "T":
        a, b = r(0.3, 0.45) * w, r(0.35, 0.55) * d
        pts = [(-hw, hd), (hw, hd), (hw, hd - b), (a / 2, hd - b), (a / 2, -hd), (-a / 2, -hd),
               (-a / 2, hd - b), (-hw, hd - b)]
    elif kind == "U":
        a, b = r(0.28, 0.4) * w, r(0.4, 0.6) * d
        pts = [(-hw, -hd), (hw, -hd), (hw, hd), (hw - a, hd), (hw - a, -hd + b), (-hw + a, -hd + b),
               (-hw + a, hd), (-hw, hd)]
    elif kind == "plus":
        a, b = r(0.3, 0.4) * w, r(0.3, 0.4) * d
        pts = [(-a, -hd), (a, -hd), (a, -b), (hw, -b), (hw, b), (a, b), (a, hd), (-a, hd),
               (-a, b), (-hw, b), (-hw, -b), (-a, -b)]
    elif kind == "octagon":
        c = 0.28 * min(w, d)
        pts = [(-hw + c, -hd), (hw - c, -hd), (hw, -hd + c), (hw, hd - c), (hw - c, hd), (-hw + c, hd),
               (-hw, hd - c), (-hw, -hd + c)]
    elif kind == "round":
        t = np.linspace(0, 2 * np.pi, 20, endpoint=False)
        return np.stack([hw * np.cos(t), hd * np.sin(t)], axis=1)
    elif kind == "hex":
        t = np.linspace(0, 2 * np.pi, 6, endpoint=False) + np.pi / 6
        return np.stack([hw * np.cos(t), hd * np.sin(t)], axis=1)
    elif kind == "notch":
        a, b = r(0.2, 0.3) * w, r(0.2, 0.35) * d
        pts = [(-hw, -hd), (hw, -hd), (hw, hd), (a / 2, hd), (a / 2, hd - b), (-a / 2, hd - b),
               (-a / 2, hd), (-hw, hd)]
    elif kind == "trapezoid":
        k = r(0.15, 0.3) * w
        pts = [(-hw, -hd), (hw, -hd), (hw - k, hd), (-hw + k, hd)]
    elif kind == "slab":  # long thin bar
        pts = [(-hw, -hd * 0.45), (hw, -hd * 0.45), (hw, hd * 0.45), (-hw, hd * 0.45)]
    else:
        pts = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
    return np.asarray(pts, float)


def place(poly: np.ndarray, x: float, y: float, angle: float = 0.0) -> np.ndarray:
    return rotate(poly, angle) + np.array([x, y])


def styled(poly: np.ndarray, style: int) -> np.ndarray:
    """Corner treatment used when drawing: 0 sharp, 1 chamfered, 2 rounded."""
    if style == 0 or len(poly) < 3 or len(poly) > 40:
        return poly
    return chaikin(poly, 0.2 if style == 1 else 0.14, 1 if style == 1 else 2)
