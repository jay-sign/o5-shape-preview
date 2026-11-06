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


def build_heightfield(verts: np.ndarray, tris: np.ndarray, max_res: int, bvh=None) -> Heightfield:
    from mathutils import Vector

    bvh = bvh or make_bvh(verts, tris)
    lo, hi = verts.min(0), verts.max(0)
    ex, ey = hi[0] - lo[0], hi[1] - lo[1]
    # no point sampling finer than half the median edge length
    e = np.linalg.norm(verts[tris[:, 0]] - verts[tris[:, 1]], axis=1)
    cell = max(max(ex, ey) / (max_res - 1), float(np.median(e)) / 2, 1e-3)
    nx, ny = int(np.ceil(ex / cell)) + 1, int(np.ceil(ey / cell)) + 1
    xs, ys = np.linspace(lo[0], hi[0], nx), np.linspace(lo[1], hi[1], ny)
    eps = 1e-6 * max(ex, ey)
    top, down = hi[2] + 1.0, Vector((0, 0, -1))

    z = np.full((ny, nx), np.nan)
    for j, y in enumerate(ys):
        yy = min(max(y, lo[1] + eps), hi[1] - eps)
        for i, x in enumerate(xs):
            hit = bvh.ray_cast(Vector((min(max(x, lo[0] + eps), hi[0] - eps), yy, top)), down)
            if hit[0] is not None:
                z[j, i] = hit[0].z
    miss = np.isnan(z)
    if miss.all():
        raise ValueError("terrain mesh could not be sampled (no ray hits)")
    if miss.any():                               # extend nearest surface over empty cells
        idx = ndimage.distance_transform_edt(miss, return_distances=False, return_indices=True)
        z = z[tuple(idx)]

    # multi-layer test on a subsample: more than one up-facing surface at the same xy
    rng = np.random.default_rng(0)
    pick = rng.choice(nx * ny, size=min(nx * ny, 4000), replace=False)
    multi = 0
    for p in pick:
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
