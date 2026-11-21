"""Small geometry toolbox (numpy only)."""
from __future__ import annotations
import math
import numpy as np

EARTH_R = 6371008.8


class Projection:
    """Local equirectangular projection (metres) around an origin. Accurate to <0.1 % within ~20 km."""

    def __init__(self, lat0: float, lon0: float):
        self.lat0, self.lon0 = float(lat0), float(lon0)
        self.k = math.cos(math.radians(self.lat0))

    def forward(self, lat, lon):
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        return (np.radians(lon - self.lon0) * EARTH_R * self.k, np.radians(lat - self.lat0) * EARTH_R)

    def inverse(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        return (self.lat0 + np.degrees(y / EARTH_R), self.lon0 + np.degrees(x / (EARTH_R * self.k)))

    def to_dict(self):
        return {"lat0": self.lat0, "lon0": self.lon0}


def polyline_length(p: np.ndarray) -> float:
    return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0


def cumulative(p: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])


def polygon_area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))  # signed


def polygon_centroid(p: np.ndarray):
    a = polygon_area(p)
    if abs(a) < 1e-9:
        return p.mean(axis=0)
    x, y = p[:, 0], p[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    c = x * y1 - x1 * y
    return np.array([((x + x1) * c).sum() / (6 * a), ((y + y1) * c).sum() / (6 * a)])


def chaikin(p: np.ndarray, ratio: float = 0.25, iters: int = 1) -> np.ndarray:
    """Corner cutting for closed polygons: 1 iteration = chamfer, 2-3 = rounded."""
    for _ in range(iters):
        q = np.roll(p, -1, axis=0)
        a, b = p + ratio * (q - p), p + (1 - ratio) * (q - p)
        p = np.empty((2 * len(a), 2))
        p[0::2], p[1::2] = a, b
    return p


def rotate(p: np.ndarray, angle: float, origin=(0.0, 0.0)) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    o = np.asarray(origin)
    return (p - o) @ np.array([[c, s], [-s, c]]) + o


def point_segments_distance(pt, a: np.ndarray, b: np.ndarray):
    """Distance from pt to many segments a->b (N,2). Returns (dist, t, foot)."""
    ab = b - a
    ap = np.asarray(pt) - a
    L2 = (ab ** 2).sum(1)
    t = np.where(L2 > 1e-12, (ap * ab).sum(1) / np.maximum(L2, 1e-12), 0.0)
    t = np.clip(t, 0, 1)
    foot = a + ab * t[:, None]
    return np.hypot(*(foot - np.asarray(pt)).T), t, foot


def project_on_polyline(pt, p: np.ndarray):
    """Return (distance_to_line, arclength_of_foot, foot_xy)."""
    d, t, foot = point_segments_distance(pt, p[:-1], p[1:])
    i = int(np.argmin(d))
    seg = np.hypot(*(p[1:] - p[:-1]).T)
    s = seg[:i].sum() + t[i] * seg[i]
    return float(d[i]), float(s), foot[i]


def split_polyline(p: np.ndarray, s: float):
    """Split polyline at arclength s -> (first, second) sharing the cut point."""
    cum = cumulative(p)
    s = float(np.clip(s, 1e-6, cum[-1] - 1e-6))
    i = int(np.searchsorted(cum, s) - 1)
    i = max(0, min(i, len(p) - 2))
    t = (s - cum[i]) / max(cum[i + 1] - cum[i], 1e-9)
    cut = p[i] + t * (p[i + 1] - p[i])
    return np.vstack([p[: i + 1], cut]), np.vstack([cut, p[i + 1:]])


def offset_polyline(p: np.ndarray, d: float) -> np.ndarray:
    """Shift a polyline d metres to its right (negative = left)."""
    if len(p) < 2 or d == 0:
        return p
    t = np.diff(p, axis=0)
    t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    n = np.stack([t[:, 1], -t[:, 0]], axis=1)  # right normal
    nv = np.empty_like(p)
    nv[0], nv[-1] = n[0], n[-1]
    if len(p) > 2:
        m = n[:-1] + n[1:]
        m /= np.maximum(np.hypot(*m.T), 1e-9)[:, None]
        nv[1:-1] = m
    return p + nv * d


def bearing_at_end(p: np.ndarray) -> float:
    d = p[-1] - p[-2] if len(p) > 1 else np.array([1.0, 0.0])
    return math.atan2(d[1], d[0])
