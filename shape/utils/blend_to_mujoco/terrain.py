"""Terrain -> MuJoCo heightfield, sampled with Blender's own BVH ray casting (mathutils)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage


@dataclass
class Heightfield:
    data: np.ndarray            # (ny, nx) float32 in [0,1]; row 0 = min y, col 0 = min x
    size: tuple                 # MuJoCo (half_x, half_y, elevation_range, base)
    pos: np.ndarray             # geom position (cx, cy, z_min)
    flat: bool
    z_min: float
    z_max: float
    multi_layer_fraction: float
    cell: float
    miss_fraction: float


def make_bvh(verts: np.ndarray, tris: np.ndarray):
    from mathutils.bvhtree import BVHTree
    return BVHTree.FromPolygons([tuple(v) for v in verts.tolist()],
                                [tuple(t) for t in tris.tolist()], all_triangles=True)


class TerrainSampleError(ValueError):
    """A terrain mesh that cannot be turned into a heightfield (carries a human-readable reason)."""


def _clean_mesh(verts: np.ndarray, tris: np.ndarray):
    """Drop triangles that touch non-finite vertices; return (verts, tris, n_dropped)."""
    verts = np.asarray(verts, float)
    tris = np.asarray(tris, int)
    if len(verts) == 0 or len(tris) == 0:
        raise TerrainSampleError("terrain mesh has no triangles")
    good_v = np.isfinite(verts).all(axis=1)
    keep = good_v[tris].all(axis=1)
    dropped = int((~keep).sum())
    if not keep.any():
        raise TerrainSampleError("terrain mesh has no triangles with finite coordinates "
                                 f"({int((~good_v).sum())} of {len(verts)} vertices are NaN/inf)")
    return verts, tris[keep], dropped


def _raster_heights(verts: np.ndarray, tris: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Top surface z per grid cell by projecting every triangle onto the xy plane (no Blender needed).

    Independent of ray casting, so it still works for steep meshes, and where mathutils is unavailable.
    Triangles with no xy area (vertical walls) cannot hold a heightfield sample and are skipped.
    """
    z = np.full((len(ys), len(xs)), -np.inf)
    dx = xs[1] - xs[0] if len(xs) > 1 else 1.0
    dy = ys[1] - ys[0] if len(ys) > 1 else 1.0
    tol = 1e-9
    for t in tris:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = verts[t]
        det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(det) < 1e-18:
            continue
        i0 = max(int(np.floor((min(x0, x1, x2) - xs[0]) / dx - 1e-9)), 0)
        i1 = min(int(np.ceil((max(x0, x1, x2) - xs[0]) / dx + 1e-9)), len(xs) - 1)
        j0 = max(int(np.floor((min(y0, y1, y2) - ys[0]) / dy - 1e-9)), 0)
        j1 = min(int(np.ceil((max(y0, y1, y2) - ys[0]) / dy + 1e-9)), len(ys) - 1)
        if i1 < i0 or j1 < j0:
            continue
        gx, gy = np.meshgrid(xs[i0:i1 + 1], ys[j0:j1 + 1])
        l0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / det
        l1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / det
        l2 = 1.0 - l0 - l1
        inside = (l0 >= -tol) & (l1 >= -tol) & (l2 >= -tol)
        if inside.any():
            zz = np.where(inside, l0 * z0 + l1 * z1 + l2 * z2, -np.inf)
            sub = z[j0:j1 + 1, i0:i1 + 1]
            np.maximum(sub, zz, out=sub)
    z[~np.isfinite(z)] = np.nan
    return z


def build_heightfield(verts: np.ndarray, tris: np.ndarray, max_res: int, bvh=None) -> Heightfield:
    verts, tris, dropped = _clean_mesh(verts, tris)
    try:
        from mathutils import Vector
    except Exception:                      # no Blender math library: the raster path below still works
        Vector = None
        bvh = None
    if bvh is None and Vector is not None:
        try:
            bvh = make_bvh(verts, tris)
        except Exception:
            bvh = None

    used = verts[np.unique(tris)]                 # only vertices that belong to a kept triangle
    lo, hi = used.min(0), used.max(0)
    ex, ey = float(hi[0] - lo[0]), float(hi[1] - lo[1])
    diag = (f"bbox x={ex:.3g} y={ey:.3g} z={hi[2] - lo[2]:.3g}, {len(tris)} triangles"
            + (f", {dropped} dropped for non-finite vertices" if dropped else ""))
    if max(ex, ey) < 1e-4 or min(ex, ey) < 1e-6 * max(ex, ey):
        raise TerrainSampleError(f"terrain footprint is degenerate (zero width/length): {diag}")
    # no point sampling finer than half the median edge length
    e = np.linalg.norm(verts[tris[:, 0]] - verts[tris[:, 1]], axis=1)
    cell = max(max(ex, ey) / (max_res - 1), float(np.median(e)) / 2, 1e-3)
    nx, ny = int(np.ceil(ex / cell)) + 1, int(np.ceil(ey / cell)) + 1
    xs, ys = np.linspace(lo[0], hi[0], nx), np.linspace(lo[1], hi[1], ny)
    eps = min(1e-6 * max(ex, ey), 0.25 * min(ex, ey))
    span = float(hi[2] - lo[2])
    top = hi[2] + max(1.0, 0.01 * span)

    z = np.full((ny, nx), np.nan)
    if bvh is not None:
        down = Vector((0, 0, -1))
        for j, y in enumerate(ys):
            yy = min(max(y, lo[1] + eps), hi[1] - eps)
            for i, x in enumerate(xs):
                hit = bvh.ray_cast(Vector((min(max(x, lo[0] + eps), hi[0] - eps), yy, top)), down)
                if hit[0] is not None:
                    z[j, i] = hit[0].z
    ray_miss = float(np.isnan(z).mean())
    method = "ray"
    if bvh is None or ray_miss > 0.02:
        # Ray casting missed (or is unavailable): project the triangles directly and fill the gaps.
        zr = _raster_heights(verts, tris, xs, ys)
        if bvh is None:
            z, method = zr, "raster"
        else:
            z = np.where(np.isnan(z), zr, z)
            method = "ray+raster" if np.isnan(zr).mean() < ray_miss else "ray"
    miss = np.isnan(z)
    if miss.all():
        raise TerrainSampleError("terrain mesh could not be sampled (no surface found under the grid; "
                                 f"likely a vertical or folded mesh): {diag}")
    if miss.any():                               # extend nearest surface over empty cells
        idx = ndimage.distance_transform_edt(miss, return_distances=False, return_indices=True)
        z = z[tuple(idx)]

    # multi-layer test on a subsample: more than one up-facing surface at the same xy
    rng = np.random.default_rng(0)
    pick = rng.choice(nx * ny, size=min(nx * ny, 4000), replace=False)
    multi = 0
    for p in (pick if bvh is not None else []):
        j, i = divmod(int(p), nx)
        o = Vector((xs[i], ys[j], top))
        ups = 0
        for _ in range(6):
            hit = bvh.ray_cast(o, down)
            if hit[0] is None:
                break
            if hit[1].z > 0.3:
                ups += 1
            o = Vector((hit[0].x, hit[0].y, hit[0].z - 1e-4))
        multi += ups >= 2
    zmin, zmax = float(z.min()), float(z.max())
    rng_z = zmax - zmin
    flat = rng_z < 1e-3
    data = np.zeros_like(z, np.float32) if flat else ((z - zmin) / rng_z).astype(np.float32)
    base = max(0.5, 0.25 * rng_z)
    return Heightfield(data, (ex / 2, ey / 2, max(rng_z, 1e-3), base),
                       np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, zmin]),
                       flat, zmin, zmax, multi / len(pick), float(cell), float(miss.mean()))


def write_hfield(hf: Heightfield, path) -> None:
    """MuJoCo binary heightfield: int32 nrow, int32 ncol, float32 data (row-major)."""
    with open(path, "wb") as f:
        np.array([hf.data.shape[0], hf.data.shape[1]], np.int32).tofile(f)
        np.ascontiguousarray(hf.data, np.float32).tofile(f)


def tile_mesh(verts, tris, max_faces: int = 6000):
    """Split a big non-heightfield mesh into XY tiles (by triangle centroid)."""
    cen = verts[tris].mean(axis=1)
    n = max(1, int(np.ceil(len(tris) / max_faces)))
    g = int(np.ceil(np.sqrt(n)))
    lo, hi = cen.min(0), cen.max(0)
    ix = np.minimum(((cen[:, 0] - lo[0]) / max(hi[0] - lo[0], 1e-9) * g).astype(int), g - 1)
    iy = np.minimum(((cen[:, 1] - lo[1]) / max(hi[1] - lo[1], 1e-9) * g).astype(int), g - 1)
    tid = ix * g + iy
    return [tris[tid == t] for t in np.unique(tid)]
