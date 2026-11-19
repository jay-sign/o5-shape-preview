"""2D shallow-water inundation over a heightmap (local-inertial scheme, Bates et al. 2010).

Valid for: surface flood routing, levee/barrier overtopping, drainage and ponding.
Not valid for: 3D turbulence, spray, wave impact, non-hydrostatic pressure, sediment.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

G = 9.81


def make_valley_terrain(nx: int = 120, ny: int = 80, dx: float = 10.0, seed: int = 0) -> dict:
    """A river valley sloping down to the east with a village on a low terrace."""
    rng = np.random.default_rng(seed)
    x = np.arange(nx) * dx
    y = np.arange(ny) * dx
    X, Y = np.meshgrid(x, y)
    slope = 6.0 * (1 - X / x[-1])                      # falls 6 m west->east
    channel = -2.5 * np.exp(-((Y - y[-1] * 0.5) / (y[-1] * 0.08)) ** 2)
    bank = 0.6 * np.abs(Y - y[-1] * 0.5) / y[-1]
    noise = rng.normal(0, 0.05, X.shape)
    z = slope + channel + bank + noise
    village = (X > x[-1] * 0.45) & (X < x[-1] * 0.7) & (Y > y[-1] * 0.58) & (Y < y[-1] * 0.85)
    return {"z": z, "dx": dx, "village": village,
            "source": (slice(ny // 2 - 3, ny // 2 + 4), slice(0, 3)), "channel_row": ny // 2}


@dataclass
class FloodResult:
    max_depth: np.ndarray
    final_depth: np.ndarray
    times: list = field(default_factory=list)
    frames: list = field(default_factory=list)     # depth snapshots for animation
    volume_in: float = 0.0
    steps: int = 0


def simulate(z: np.ndarray, dx: float, inflow_m3s: float, duration_s: float,
             source: tuple | None = None, rain_mm_h: float = 0.0, manning: float = 0.04,
             barriers: np.ndarray | None = None, drain_mask: np.ndarray | None = None,
             drain_rate_ms: float = 0.0, snapshots: int = 0, hydrograph=None) -> FloodResult:
    """Run the flood. `barriers` adds metres of height (levees, walls). `drain_mask` cells remove water."""
    ny, nx = z.shape
    zb = z + (barriers if barriers is not None else 0.0)
    h = np.zeros_like(z)
    qx = np.zeros((ny, nx + 1))
    qy = np.zeros((ny + 1, nx))
    t, steps = 0.0, 0
    maxd = np.zeros_like(z)
    res = FloodResult(maxd, h)
    src = source or (slice(ny // 2 - 3, ny // 2 + 4), slice(0, 3))
    src_mask = np.zeros_like(z, bool); src_mask[src] = True
    n_src = max(int(src_mask.sum()), 1)
    next_snap = 0.0
    snap_dt = duration_s / snapshots if snapshots else None
    n2 = manning ** 2
    while t < duration_s:
        hmax = max(float(h.max()), 0.05)
        dt = min(0.7 * dx / np.sqrt(G * hmax), 5.0, duration_s - t)
        dt = max(dt, 0.02)
        eta = zb + h
        # x faces (interior)
        hf = np.maximum(eta[:, 1:], eta[:, :-1]) - np.maximum(zb[:, 1:], zb[:, :-1])
        hf = np.maximum(hf, 0.0)
        slope = (eta[:, 1:] - eta[:, :-1]) / dx
        q = qx[:, 1:-1]
        wet = hf > 1e-3
        num = q - G * hf * slope * dt
        den = 1 + G * dt * n2 * np.abs(q) / np.maximum(hf, 1e-3) ** (7 / 3)
        qx[:, 1:-1] = np.where(wet, num / den, 0.0)
        # y faces
        hf = np.maximum(eta[1:, :], eta[:-1, :]) - np.maximum(zb[1:, :], zb[:-1, :])
        hf = np.maximum(hf, 0.0)
        slope = (eta[1:, :] - eta[:-1, :]) / dx
        q = qy[1:-1, :]
        wet = hf > 1e-3
        num = q - G * hf * slope * dt
        den = 1 + G * dt * n2 * np.abs(q) / np.maximum(hf, 1e-3) ** (7 / 3)
        qy[1:-1, :] = np.where(wet, num / den, 0.0)
        # open outflow at east boundary (critical-ish), closed elsewhere
        hb = h[:, -1]
        qx[:, -1] = np.sqrt(G) * hb ** 1.5 * 0.5
        div = (qx[:, 1:] - qx[:, :-1] + qy[1:, :] - qy[:-1, :]) / dx
        h = h - dt * div
        qin = hydrograph(t) if hydrograph else inflow_m3s
        h[src_mask] += dt * qin / (n_src * dx * dx)
        if rain_mm_h:
            h += dt * rain_mm_h / 1000.0 / 3600.0
        if drain_mask is not None and drain_rate_ms:
            h[drain_mask] = np.maximum(h[drain_mask] - dt * drain_rate_ms, 0.0)
        h = np.maximum(h, 0.0)
        res.volume_in += dt * qin
        t += dt; steps += 1
        if steps % 50 == 0 and not np.isfinite(h).all():
            raise FloatingPointError(f"flood solver diverged (non-finite depth) at t={t:.1f}s; reduce the inflow, "
                                     "smooth the terrain, or use a coarser grid")
        np.maximum(maxd, h, out=maxd)
        if snap_dt and t >= next_snap:
            res.frames.append(h.copy()); res.times.append(round(t, 1)); next_snap += snap_dt
    res.final_depth, res.steps = h, steps
    return res


def damage_metrics(res: FloodResult, protect: np.ndarray, dx: float, threshold_m: float = 0.1) -> dict:
    """Flooded protected area, worst depth, and a simple depth-damage index."""
    d = res.max_depth[protect]
    flooded = d > threshold_m
    dmg = np.clip(d / 2.0, 0, 1)           # 0 at dry, 1 at >=2 m (generic depth-damage curve)
    return {
        "flooded_area_m2": float(flooded.sum() * dx * dx),
        "flooded_fraction": float(flooded.mean()) if d.size else 0.0,
        "max_depth_m": float(d.max()) if d.size else 0.0,
        "damage_index": float(dmg.mean()) if d.size else 0.0,
    }
