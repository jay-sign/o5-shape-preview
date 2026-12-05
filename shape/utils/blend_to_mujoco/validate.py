"""Post-conversion checks: does the MuJoCo collision surface match the .blend surface?"""
from __future__ import annotations

from pathlib import Path

import numpy as np

_COLLISION_GROUP = np.array([0, 0, 0, 1, 0, 0], np.uint8)


def validate_model(xml_path: Path, ref_verts: np.ndarray, ref_tris: np.ndarray,
                   n_grid: int = 40, n_drops: int = 12, sim_seconds: float = 4.0) -> dict:
    import mujoco
    from mathutils import Vector

    from .terrain import make_bvh

    out: dict = {}
    model = mujoco.MjModel.from_xml_path(str(xml_path))
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    out["model"] = dict(bodies=model.nbody, geoms=model.ngeom, meshes=model.nmesh,
                        hfields=model.nhfield, timestep=model.opt.timestep)

    lo, hi = ref_verts.min(0), ref_verts.max(0)
    ext = float(max(hi[0] - lo[0], hi[1] - lo[1]))
    bvh = make_bvh(ref_verts, ref_tris)
    top = float(hi[2]) + 1.0
    xs = np.linspace(lo[0], hi[0], n_grid + 2)[1:-1]
    ys = np.linspace(lo[1], hi[1], n_grid + 2)[1:-1]

    # 1) surface fidelity: same downward ray against the .blend surface and the MuJoCo collision geoms
    errs, missing, extra = [], 0, 0
    gid = np.zeros(1, np.int32)
    for y in ys:
        for x in xs:
            ref = bvh.ray_cast(Vector((x, y, top)), Vector((0, 0, -1)))[0]
            d = mujoco.mj_ray(model, data, np.array([x, y, top]), np.array([0., 0, -1]),
                              _COLLISION_GROUP, 1, -1, gid)
            if ref is None and d < 0:
                continue
            if ref is None:
                extra += 1
            elif d < 0:
                missing += 1
            else:
                errs.append(abs((top - d) - ref.z))
    errs = np.array(errs) if errs else np.zeros(1)
    tol = max(0.05, 0.002 * ext)
    out["fidelity"] = dict(samples=int(len(errs)), tolerance_m=round(tol, 3),
                           within_tolerance=round(float(np.mean(errs <= tol)), 4),
                           mean_err_m=round(float(errs.mean()), 4),
                           p95_err_m=round(float(np.percentile(errs, 95)), 4),
                           max_err_m=round(float(errs.max()), 4),
                           collision_missing=missing, collision_extra=extra)

    # 2) dynamic probe: drop spheres, make sure nothing falls through or explodes
    import mujoco as mj
    spec = mj.MjSpec.from_file(str(xml_path))
    r = float(np.clip(0.002 * ext, 0.05, 0.5))
    rng = np.random.default_rng(0)
    starts = []
    attempts = 0
    max_attempts = max(50, n_drops * 20)
    while len(starts) < n_drops and attempts < max_attempts:
        attempts += 1
        x, y = rng.uniform(lo[0] + 0.05 * ext, hi[0] - 0.05 * ext), rng.uniform(lo[1] + 0.05 * ext, hi[1] - 0.05 * ext)
        ref = bvh.ray_cast(Vector((x, y, top)), Vector((0, 0, -1)))[0]
        if ref is not None:
            starts.append((x, y, ref.z))
    if not starts:
        out["drop_test"] = dict(probes=0, radius_m=round(r, 3), fell_through=0, nan=False, max_speed_at_end=0.0,
                                warning="no surface hits sampled within probe attempt limit")
        out["passed"] = False
        return out
    for k, (x, y, z) in enumerate(starts):
        b = spec.worldbody.add_body(name=f"__probe{k}", pos=[x, y, z + r + 0.5])
        b.add_freejoint()
        b.add_geom(type=mj.mjtGeom.mjGEOM_SPHERE, size=[r, 0, 0], mass=1.0, group=5)
    pm = spec.compile()
    pd = mj.MjData(pm)
    for _ in range(int(sim_seconds / pm.opt.timestep)):
        mj.mj_step(pm, pd)
    zs = np.array([pd.xpos[pm.body(f"__probe{k}").id][2] for k in range(len(starts))])
    speeds = np.array([np.linalg.norm(pd.cvel[pm.body(f"__probe{k}").id][3:]) for k in range(len(starts))])
    floor = float(lo[2]) - r - 0.05
    out["drop_test"] = dict(probes=len(starts), radius_m=round(r, 3),
                            fell_through=int(np.sum(zs < floor)),
                            nan=bool(np.isnan(zs).any()),
                            max_speed_at_end=round(float(np.nanmax(speeds)), 3))
    ok = (out["fidelity"]["within_tolerance"] >= 0.9 and len(starts) > 0 and out["drop_test"]["fell_through"] == 0
          and not out["drop_test"]["nan"])
    out["passed"] = bool(ok)
    return out
