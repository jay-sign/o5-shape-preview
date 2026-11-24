"""Export a MuJoCo world (``world.xml``) to a binary glTF (``scene.glb``) so a physics-only world can be viewed and shared.

The scene is the model at its initial pose: one node per geom, named after the geom (or its body), coloured from the
geom's rgba or material. Planes become a thin slab of the plane's size (or ``PLANE_EXTENT`` when it is infinite).
Only paths are used so kernels and child processes can import this module; needs mujoco, numpy and trimesh.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

PLANE_EXTENT = 50.0
PLANE_THICKNESS = 0.02


def _geom_mesh(mujoco, model, i):
    import trimesh
    t = model.geom_type[i]
    s = model.geom_size[i]
    G = mujoco.mjtGeom
    if t == G.mjGEOM_PLANE:
        sx = s[0] if s[0] > 0 else PLANE_EXTENT
        sy = s[1] if s[1] > 0 else PLANE_EXTENT
        m = trimesh.creation.box(extents=(2 * sx, 2 * sy, PLANE_THICKNESS))
        m.apply_translation((0, 0, -PLANE_THICKNESS / 2))
        return m
    if t == G.mjGEOM_SPHERE:
        return trimesh.creation.icosphere(subdivisions=3, radius=float(s[0]))
    if t == G.mjGEOM_CAPSULE:
        return trimesh.creation.capsule(height=float(2 * s[1]), radius=float(s[0]))
    if t == G.mjGEOM_CYLINDER:
        return trimesh.creation.cylinder(radius=float(s[0]), height=float(2 * s[1]))
    if t == G.mjGEOM_BOX:
        return trimesh.creation.box(extents=(2 * s[0], 2 * s[1], 2 * s[2]))
    if t == G.mjGEOM_ELLIPSOID:
        m = trimesh.creation.icosphere(subdivisions=3, radius=1.0)
        m.apply_scale(s[:3])
        return m
    if t == G.mjGEOM_MESH:
        mid = int(model.geom_dataid[i])
        v0, vn = int(model.mesh_vertadr[mid]), int(model.mesh_vertnum[mid])
        f0, fn = int(model.mesh_faceadr[mid]), int(model.mesh_facenum[mid])
        return trimesh.Trimesh(vertices=model.mesh_vert[v0:v0 + vn].copy(), faces=model.mesh_face[f0:f0 + fn].copy(), process=False)
    if t == G.mjGEOM_HFIELD:
        hid = int(model.geom_dataid[i])
        nr, nc = int(model.hfield_nrow[hid]), int(model.hfield_ncol[hid])
        rx, ry, rz, base = model.hfield_size[hid]
        data = model.hfield_data[int(model.hfield_adr[hid]):int(model.hfield_adr[hid]) + nr * nc].reshape(nr, nc)
        xs, ys = np.linspace(-rx, rx, nc), np.linspace(-ry, ry, nr)
        X, Y = np.meshgrid(xs, ys)
        v = np.column_stack([X.ravel(), Y.ravel(), (data * rz).ravel()])
        idx = np.arange(nr * nc).reshape(nr, nc)
        a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
        return trimesh.Trimesh(vertices=v, faces=np.concatenate([np.column_stack([a, b, c]), np.column_stack([b, d, c])]), process=False)
    return None                                           # SDF and other exotic types are skipped


def export(xml_path: str | Path, glb_path: str | Path) -> dict:
    """Write the glb. Returns ``{"geoms": exported, "skipped": [names]}``; raises ValueError when nothing could be exported."""
    import mujoco
    import trimesh
    model = mujoco.MjModel.from_xml_path(str(xml_path))
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    scene = trimesh.Scene()
    done, skipped = 0, []
    for i in range(model.ngeom):
        name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, i) or f"{mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, int(model.geom_bodyid[i])) or 'world'}_geom{i}"
        if model.geom_group[i] > 2:                       # groups 3+ are collision-only by convention
            continue
        mesh = _geom_mesh(mujoco, model, i)
        if mesh is None:
            skipped.append(name)
            continue
        rgba = np.array(model.geom_rgba[i], float)
        if model.geom_matid[i] >= 0:
            mat = np.array(model.mat_rgba[int(model.geom_matid[i])], float)
            if np.allclose(rgba, [0.5, 0.5, 0.5, 1.0]):
                rgba = mat
        mesh.visual = trimesh.visual.ColorVisuals(mesh=mesh, face_colors=(np.clip(rgba, 0, 1) * 255).astype(np.uint8))
        T = np.eye(4)
        T[:3, :3] = data.geom_xmat[i].reshape(3, 3)
        T[:3, 3] = data.geom_xpos[i]
        scene.add_geometry(mesh, node_name=name, geom_name=name, transform=T)
        done += 1
    if not done:
        raise ValueError("the physics model has no visible geoms to export")
    out = Path(glb_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(scene.export(file_type="glb"))
    return {"geoms": done, "skipped": skipped}
