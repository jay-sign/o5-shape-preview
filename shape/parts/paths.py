"""Paths for placing things: each returns an (N, 3) array of base positions plus a (N,) array of headings (radians)."""
from __future__ import annotations
import numpy as np


def _headings(P):
    d = np.diff(P[:, :2], axis=0)
    h = np.arctan2(d[:, 1], d[:, 0])
    return np.r_[h, h[-1]] if len(h) else np.zeros(len(P))


def line_path(start, direction_deg: float, length: float, spacing: float, z: float = 0.0):
    n = int(length // spacing) + 1
    a = np.radians(direction_deg)
    t = np.arange(n) * spacing
    P = np.stack([start[0] + t * np.cos(a), start[1] + t * np.sin(a), np.full(n, z)], 1)
    return P, np.full(n, a)


def arc_path(center, radius: float, start_deg: float, sweep_deg: float, spacing: float, z: float = 0.0):
    L = abs(np.radians(sweep_deg)) * radius
    n = int(L // spacing) + 1
    ang = np.radians(start_deg) + np.sign(sweep_deg) * np.arange(n) * spacing / radius
    P = np.stack([center[0] + radius * np.cos(ang), center[1] + radius * np.sin(ang), np.full(n, z)], 1)
    return P, _headings(P)


def polyline_path(points, spacing: float, z: float = 0.0):
    """Evenly spaced along a polyline given as [(x, y), ...]."""
    pts = np.asarray(points, float)[:, :2]
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); cum = np.r_[0, np.cumsum(seg)]
    s = np.arange(0, cum[-1] + 1e-9, spacing)
    P = np.stack([np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1]), np.full(len(s), z)], 1)
    return P, _headings(P)
