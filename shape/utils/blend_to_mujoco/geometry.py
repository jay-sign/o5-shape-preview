"""Collision geometry: pick the cheapest shape that is accurate enough.

Cascade (first accurate-enough wins):
    thin sheet -> thin box
    sphere -> box -> cylinder -> single convex hull -> CoACD convex decomposition

"Accurate enough" is measured on surface samples: a primitive is accepted only if the
sampled surface of the mesh actually lies on the primitive's surface.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
import trimesh
from scipy.spatial import ConvexHull, QhullError

from .util import mat_to_quat


@dataclass
class CollisionGeom:
    kind: str                       # box | sphere | cylinder | mesh
    pos: np.ndarray                 # object-local
    quat: np.ndarray                # wxyz, object-local
    size: tuple = ()                # MuJoCo size params for primitives
    verts: np.ndarray | None = None
    faces: np.ndarray | None = None
    volume: float = 0.0


@dataclass
class CollisionPlan:
    method: str                     # none|thin-box|sphere|box|cylinder|hull|decompose
    geoms: list = field(default_factory=list)
    info: dict = field(default_factory=dict)


QUALITY = {
    #            hfield res, coacd threshold, max hulls, mcts iters, max faces into coacd
    "fast":     dict(hres=128, threshold=0.10, max_hulls=8,  mcts=40,  faces=4000,  pre=40),
    "balanced": dict(hres=384, threshold=0.05, max_hulls=16, mcts=80,  faces=8000,  pre=60),
    "precise":  dict(hres=768, threshold=0.03, max_hulls=32, mcts=150, faces=15000, pre=80),
}


def clean_mesh(verts, tris) -> trimesh.Trimesh | None:
    m = trimesh.Trimesh(vertices=np.asarray(verts, float), faces=np.asarray(tris), process=False)
    m.merge_vertices()
    m.update_faces(m.nondegenerate_faces())
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    if len(m.faces) == 0:
        return None
    try:
        if m.is_watertight:
            vol = float(m.volume)
            if np.isfinite(vol) and vol < 0:
                m.invert()
    except Exception:
        pass
    return m


def _samples(m: trimesh.Trimesh, n: int = 4000) -> np.ndarray:
    try:
        pts, _ = trimesh.sample.sample_surface(m, n, seed=0)
    except TypeError:
        np.random.seed(0)
        pts, _ = trimesh.sample.sample_surface(m, n)
    return np.vstack([pts, m.vertices[:2000]])


def _inside_depth(points: np.ndarray, eq: np.ndarray) -> np.ndarray:
    """Depth of points inside the convex polytope given by hull equations (<0 = outside)."""
    out = np.full(len(points), np.inf)
    for i in range(0, len(eq), 512):
        e = eq[i:i + 512]
        out = np.minimum(out, (-(points @ e[:, :3].T + e[:, 3])).min(axis=1))
    return out


def _obb(m):
    T, ext = trimesh.bounds.oriented_bounds(m)
    Tinv = np.linalg.inv(T)
    R, c = Tinv[:3, :3].copy(), Tinv[:3, 3]
    if np.linalg.det(R) < 0:
        R[:, 2] *= -1
    return R, c, np.asarray(ext, float)


def _box_geom(R, c, ext, min_half=0.0) -> CollisionGeom:
    half = np.maximum(ext / 2, min_half)
    return CollisionGeom("box", c, mat_to_quat(R), tuple(half), volume=float(8 * np.prod(half)))


def fit_box(m, pts, diag, force=False):
    R, c, ext = _obb(m)
    if ext.min() < 0.01:                                   # a sheet, not a solid
        return _box_geom(R, c, ext, 0.01), "thin-box"
    pl = (pts - c) @ R
    depth = (ext / 2 - np.abs(pl)).min(axis=1)
    on_surface = np.mean(np.abs(depth) < 0.015 * diag)
    area_ratio = m.area / (2 * (ext[0] * ext[1] + ext[1] * ext[2] + ext[0] * ext[2]))
    vol_ok = m.is_watertight and m.volume / np.prod(ext) >= 0.92
    ok = vol_ok or (on_surface >= 0.97 and 0.8 <= area_ratio <= 1.25)
    return (_box_geom(R, c, ext), "box") if (ok or force) else (None, None)


def fit_sphere(m, pts, force=False):
    A = np.c_[2 * pts, np.ones(len(pts))]
    sol = np.linalg.lstsq(A, (pts ** 2).sum(1), rcond=None)[0]
    c = sol[:3]
    r2 = sol[3] + c @ c
    if r2 <= 0:
        return None
    r = float(np.sqrt(r2))
    res = np.abs(np.linalg.norm(pts - c, axis=1) - r)
    ok = np.mean(res < 0.02 * r) >= 0.97 and 0.8 <= m.area / (4 * np.pi * r * r) <= 1.25
    if ok or force:
        return CollisionGeom("sphere", c, np.array([1., 0, 0, 0]), (r,), volume=4 / 3 * np.pi * r ** 3)
    return None


def fit_cylinder(m, pts, diag, force=False):
    R, c, ext = _obb(m)
    tol = 0.015 * diag
    best = None
    for k in range(3):
        i, j = [a for a in range(3) if a != k]
        if abs(ext[i] - ext[j]) > 0.06 * max(ext[i], ext[j]) and not force:
            continue
        h, rad = ext[k], (ext[i] + ext[j]) / 4
        pl = (pts - c) @ R
        rho = np.hypot(pl[:, i], pl[:, j])
        side = np.abs(rho - rad) < tol
        cap = (np.abs(np.abs(pl[:, k]) - h / 2) < tol) & (rho <= rad + tol)
        score = np.mean(side | cap)
        area_ratio = m.area / (2 * np.pi * rad * rad + 2 * np.pi * rad * h)
        if (score >= 0.97 and 0.8 <= area_ratio <= 1.25) or force:
            if best is None or score > best[0]:
                best = (score, k, rad, h)
    if best is None:
        return None
    _, k, rad, h = best
    # MuJoCo cylinders extend along local z: rotate the OBB frame so axis k becomes z
    perm = {0: [1, 2, 0], 1: [2, 0, 1], 2: [0, 1, 2]}[k]
    Rz = R[:, perm]
    return CollisionGeom("cylinder", c, mat_to_quat(Rz), (rad, h / 2),
                         volume=float(np.pi * rad * rad * h))


def decompose(m: trimesh.Trimesh, q: dict) -> tuple[list[CollisionGeom], dict]:
    try:
        import coacd
    except ImportError:
        return [], {"fallback": "coacd not installed; falling back to convex hull"}

    # Guard: CoACD's native C++ MCTS crashes with Access Violation on degenerate, flat, or tiny meshes
    diag = float(np.linalg.norm(m.extents))
    min_ext = float(m.extents.min())
    if len(m.faces) < 60 or diag < 0.05 or min_ext < 1e-4:
        return [], {"fallback": "mesh too small, thin, or simple for coacd; falling back to convex hull"}

    coacd.set_log_level("error")
    work = m
    if len(work.faces) > q["faces"]:
        try:
            work = work.simplify_quadric_decimation(face_count=q["faces"])
        except Exception:
            pass
    res = None
    try:
        res = coacd.run_coacd(
            coacd.Mesh(np.asarray(work.vertices, float), np.asarray(work.faces, np.int32)),
            threshold=q["threshold"], max_convex_hull=q["max_hulls"], preprocess_mode="off",
            preprocess_resolution=min(q.get("pre", 40), 40), mcts_iterations=q["mcts"], max_ch_vertex=64,
            merge=True, seed=0)
    except Exception:
        res = None

    if not res:
        try:
            res = coacd.run_coacd(
                coacd.Mesh(np.asarray(work.vertices, float), np.asarray(work.faces, np.int32)),
                threshold=q["threshold"], max_convex_hull=q["max_hulls"], preprocess_mode="auto",
                preprocess_resolution=min(q.get("pre", 40), 40), mcts_iterations=min(q["mcts"], 40), max_ch_vertex=64,
                merge=True, seed=0)
        except Exception:
            return [], {"fallback": "coacd decomposition failed; falling back to convex hull"}

    if not res:
        return [], {"fallback": "coacd produced no hulls; falling back to convex hull"}
    geoms, eqs = [], []
    for v, f in res:
        try:
            hull = trimesh.convex.convex_hull(np.asarray(v))
        except Exception:
            continue
        try:
            h_vol = float(hull.volume)
        except Exception:
            h_vol = 0.0
        if not np.isfinite(h_vol) or h_vol < 1e-9 or len(hull.faces) < 4:
            continue
        geoms.append(CollisionGeom("mesh", np.zeros(3), np.array([1., 0, 0, 0]),
                                   verts=np.asarray(hull.vertices), faces=np.asarray(hull.faces),
                                   volume=h_vol))
        try:
            eqs.append(ConvexHull(hull.vertices).equations)
        except QhullError:
            pass
    pts = _samples(m, 3000)
    tol = 0.01 * float(np.linalg.norm(m.extents))
    covered = np.zeros(len(pts), bool)
    for e in eqs:
        covered |= _inside_depth(pts, e) > -tol
    return geoms, dict(hulls=len(geoms), coverage=float(covered.mean()),
                       simplified_to=len(work.faces))


def plan_collision(verts, tris, hint: str = "auto", quality: str = "balanced") -> CollisionPlan:
    """Choose collision geometry for a mesh given in its own (object-local, metric) frame."""
    t0 = time.time()
    q = QUALITY[quality]
    m = clean_mesh(verts, tris)
    if m is None:
        return CollisionPlan("none", info=dict(reason="empty mesh"))
    plan = _plan(m, hint, q, allow_split=(hint == "auto"))
    plan.info.update(faces=len(m.faces), watertight=bool(m.is_watertight),
                     size=[round(float(x), 3) for x in m.extents], seconds=round(time.time() - t0, 2))
    return plan


def _hull_geom(hull) -> CollisionGeom:
    vol = 0.0
    try:
        vol = float(hull.volume)
        if not np.isfinite(vol):
            vol = 0.0
    except Exception:
        vol = 0.0
    return CollisionGeom("mesh", np.zeros(3), np.array([1., 0, 0, 0]),
                         verts=np.asarray(hull.vertices), faces=np.asarray(hull.faces),
                         volume=vol)


def _plan(m: trimesh.Trimesh, hint: str, q: dict, allow_split: bool) -> CollisionPlan:
    if hint == "none":
        return CollisionPlan("none", [])
    diag = float(np.linalg.norm(m.extents))
    pts = _samples(m)
    if hint in ("auto", "box") and (hint == "box" or _is_sheet(m)):
        g, how = fit_box(m, pts, diag, force=(hint == "box"))
        if g is not None:
            return CollisionPlan(how, [g])
    if hint in ("auto", "sphere"):
        g = fit_sphere(m, pts, force=(hint == "sphere"))
        if g is not None:
            return CollisionPlan("sphere", [g])
    if hint in ("auto", "box"):
        g, how = fit_box(m, pts, diag)
        if g is not None:
            return CollisionPlan(how, [g])
    if hint in ("auto", "cylinder"):
        g = fit_cylinder(m, pts, diag, force=(hint == "cylinder"))
        if g is not None:
            return CollisionPlan("cylinder", [g])
    if hint in ("auto", "hull"):
        try:
            hull = m.convex_hull
            eq = ConvexHull(m.vertices).equations
            vol_ratio = 0.0
            try:
                if m.is_watertight and hull.volume > 1e-9:
                    vol_ratio = float(m.volume) / float(hull.volume)
            except Exception:
                pass
            convex = (m.is_watertight and vol_ratio >= 0.92) or \
                np.mean(np.abs(_inside_depth(pts, eq)) < 0.01 * diag) >= 0.97
            if convex or hint == "hull":
                return CollisionPlan("hull", [_hull_geom(hull)])
        except (QhullError, Exception):
            g, how = fit_box(m, pts, diag, force=True)
            return CollisionPlan(how, [g])
    if allow_split:
        parts = m.split(only_watertight=False)
        if len(parts) > 1:
            return _plan_compound(parts, diag, q)
    geoms, extra = decompose(m, q)
    if not geoms:                                   # decomposition failed: fall back to the hull
        extra["fallback"] = "decomposition produced nothing; used convex hull"
        try:
            hull = m.convex_hull
            if len(hull.faces) >= 4:
                return CollisionPlan("hull", [_hull_geom(hull)], extra)
        except Exception:
            pass
        g, how = fit_box(m, pts, diag, force=True)
        return CollisionPlan(how, [g] if g else [], extra)
    return CollisionPlan("decompose", geoms, extra)


def _plan_compound(parts, whole_diag: float, q: dict, min_rel: float = 0.005, max_parts: int = 400):
    """Separate pieces are planned one by one: a house of box-shaped walls becomes a few boxes."""
    parts = sorted(parts, key=lambda p: -float(np.linalg.norm(p.extents)))
    keep = [p for p in parts if np.linalg.norm(p.extents) >= min_rel * whole_diag][:max_parts]
    geoms, methods = [], {}
    for p in keep:
        if float(np.linalg.norm(p.extents)) < 0.005 or len(p.faces) < 4:
            continue
        sub = _plan(p, "auto", q, allow_split=False)
        geoms.extend(sub.geoms)
        methods[sub.method] = methods.get(sub.method, 0) + 1
    return CollisionPlan("compound", geoms, dict(components=len(parts), kept=len(keep),
                                                 ignored_tiny=len(parts) - len(keep), parts=methods))


def _is_sheet(m) -> bool:
    return float(m.extents.min()) < 0.01
