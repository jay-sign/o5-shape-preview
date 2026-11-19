"""Blender side: read a .blend with the `bpy` module and turn it into plain numpy data.

Everything here runs in-process through `import bpy` (the pip wheel); no Blender
application is needed. What you see in the viewport is what you get: modifiers,
geometry nodes, curves, collection instances, parenting and unit scale are all
evaluated by Blender's dependency graph before we read anything.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from .scene import (CameraData, Instance, LightData, Material, MeshData,
                    SceneData)
from .util import safe_name

_MESHLIKE = {"MESH", "CURVE", "SURFACE", "META", "FONT"}


def _srgb(c: float) -> float:
    c = max(0.0, min(1.0, float(c)))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _find_image_node(socket, depth: int = 0):
    """Walk upstream from a socket looking for an image texture node."""
    if depth > 4 or not socket.is_linked:
        return None
    node = socket.links[0].from_node
    if node.type == "TEX_IMAGE" and node.image is not None:
        return node.image
    for s in node.inputs:
        found = _find_image_node(s, depth + 1)
        if found is not None:
            return found
    return None


def _export_image(img, tex_dir: Path) -> str | None:
    """Write a Blender image out as PNG (MuJoCo only reads PNG textures)."""
    import bpy
    from PIL import Image

    tex_dir.mkdir(parents=True, exist_ok=True)
    dst = tex_dir / (safe_name(img.name) + ".png")
    src = Path(bpy.path.abspath(img.filepath)) if img.filepath else None
    try:
        if src and src.is_file() and not img.packed_file:
            Image.open(src).convert("RGBA").save(dst)
            return str(dst)
    except Exception:
        pass
    try:  # packed / generated image: let Blender write its raw buffer
        old_fp, old_fmt = img.filepath_raw, img.file_format
        img.filepath_raw, img.file_format = str(dst), "PNG"
        img.save()
        img.filepath_raw, img.file_format = old_fp, old_fmt
        return str(dst)
    except Exception:
        return None


def _read_material(mat, tex_dir: Path) -> Material:
    rgba = [*mat.diffuse_color[:3], 1.0]
    tex, rough, metal = None, 0.5, 0.0
    if mat.use_nodes and mat.node_tree:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            bc = bsdf.inputs["Base Color"]
            rgba = [*bc.default_value[:3], float(bsdf.inputs["Alpha"].default_value)]
            rough = float(bsdf.inputs["Roughness"].default_value)
            metal = float(bsdf.inputs["Metallic"].default_value)
            img = _find_image_node(bc)
            if img is not None:
                tex = _export_image(img, tex_dir)
                if tex:
                    rgba[:3] = [1.0, 1.0, 1.0]   # let the texture carry the colour
    r, g, b, a = rgba
    if tex is None:
        r, g, b = _srgb(r), _srgb(g), _srgb(b)   # Blender stores linear colour
    return Material(mat.name, (r, g, b, a), tex, rough, metal)


def _mesh_arrays(ob, scale: np.ndarray, unit: float, mat_lookup) -> MeshData | None:
    me = ob.to_mesh()
    try:
        if len(me.polygons) == 0:
            return None
        me.calc_loop_triangles()
        nv, nt, nl = len(me.vertices), len(me.loop_triangles), len(me.loops)
        co = np.empty(nv * 3)
        me.vertices.foreach_get("co", co)
        tv = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tv)
        tl = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("loops", tl)
        tm = np.empty(nt, np.int32)
        me.loop_triangles.foreach_get("material_index", tm)

        nrm = np.empty(nl * 3)
        me.corner_normals.foreach_get("vector", nrm)
        nrm = nrm.reshape(-1, 3)

        uv = None
        layer = me.uv_layers.active
        if layer is not None:
            buf = np.empty(nl * 2)
            try:
                layer.uv.foreach_get("vector", buf)
            except Exception:
                layer.data.foreach_get("uv", buf)
            uv = buf.reshape(-1, 2)

        s = scale * unit
        verts = co.reshape(-1, 3) * s
        tv, tl = tv.reshape(-1, 3), tl.reshape(-1, 3)
        n = nrm / np.where(np.abs(scale) < 1e-12, 1.0, scale)       # inverse-transpose
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        if np.prod(np.sign(scale)) < 0:                              # mirrored: flip winding
            tv, tl = tv[:, ::-1], tl[:, ::-1]
        bad = ~np.isfinite(verts).all(axis=1)                         # NaN/inf vertices poison collision and MJCF
        if bad.any():
            keep = ~bad[tv].any(axis=1)
            if not keep.any():
                return None
            tv, tl, tm = tv[keep], tl[keep], tm[keep]
            verts = np.where(bad[:, None], 0.0, verts)
        mats = [m for m in me.materials]
        remap = np.array([mat_lookup(m) if m else -1 for m in mats] + [-1], np.int32)
        tm = remap[np.clip(tm, 0, len(mats))] if len(mats) else np.full(len(tm), -1, np.int32)
        return MeshData(
            key="", verts=verts, tris=np.ascontiguousarray(tv),
            corner_uv=uv[tl].astype(np.float32) if uv is not None else None,
            corner_normals=n[tl].astype(np.float32), tri_material=tm)
    finally:
        ob.to_mesh_clear()


def extract_scene(blend_path: str | Path, tex_dir: Path) -> SceneData:
    import bpy

    blend_path = Path(blend_path)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False)
    scene = bpy.context.scene
    unit = float(scene.unit_settings.scale_length) or 1.0
    dg = bpy.context.evaluated_depsgraph_get()

    materials: list[Material] = []
    mat_index: dict[str, int] = {}

    def mat_lookup(m) -> int:
        if m.name not in mat_index:
            mat_index[m.name] = len(materials)
            materials.append(_read_material(m, tex_dir))
        return mat_index[m.name]

    meshes: dict[str, MeshData] = {}
    instances: list[Instance] = []
    lights, cameras, skipped = [], [], []
    seen_names: dict[str, int] = {}

    def unique(name: str) -> str:
        seen_names[name] = seen_names.get(name, 0) + 1
        return name if seen_names[name] == 1 else f"{name}.{seen_names[name]}"

    for inst in dg.object_instances:
        ob = inst.object
        owner = (inst.parent if inst.is_instance and inst.parent else ob).original
        try:
            if owner.hide_get() or owner.hide_viewport:
                continue
        except Exception:
            pass
        mw = inst.matrix_world
        loc, rot, sca = mw.decompose()
        loc = np.array(loc) * unit
        quat = np.array([rot.w, rot.x, rot.y, rot.z])

        if ob.type in _MESHLIKE:
            name = unique(ob.original.name if not inst.is_instance else f"{owner.name}.{ob.original.name}")
            scale = np.array(sca)
            has_mods = len(getattr(ob, "modifiers", [])) > 0 and not inst.is_instance
            base = ob.original.name if has_mods else ob.data.original.name
            key = f"{safe_name(base)}__{scale[0]:.4f}_{scale[1]:.4f}_{scale[2]:.4f}"
            if key not in meshes:
                md = _mesh_arrays(ob, scale, unit, mat_lookup)
                if md is None:
                    skipped.append((name, "no faces after evaluation"))
                    continue
                md.key = key
                meshes[key] = md
            props = {k: _plain(owner[k]) for k in owner.keys() if str(k).startswith("mj_")}
            rb = None
            if owner.rigid_body is not None and not inst.is_instance:
                r = owner.rigid_body
                rb = dict(type=r.type, mass=float(r.mass), friction=float(r.friction),
                          shape=r.collision_shape, enabled=bool(r.enabled),
                          kinematic=bool(r.kinematic))
            instances.append(Instance(name, key, loc, quat, props, rb))

        elif ob.type == "LIGHT" and not inst.is_instance:
            ld = ob.data
            kind = {"SUN": "sun", "SPOT": "spot"}.get(ld.type, "point")
            d = np.array(mw.to_3x3() @ __import__("mathutils").Vector((0, 0, -1)))
            lights.append(LightData(safe_name(ob.name), kind, loc, d / np.linalg.norm(d),
                                    tuple(float(c) for c in ld.color),
                                    float(np.degrees(getattr(ld, "spot_size", 1.5) / 2))))
        elif ob.type == "CAMERA" and not inst.is_instance:
            cameras.append(CameraData(safe_name(ob.name), loc, quat,
                                      float(np.degrees(ob.data.angle_y))))
        elif ob.type == "ARMATURE":
            skipped.append((ob.name, "armatures are not converted (use URDF/MJCF for articulated robots)"))

    world_rgb = None
    w = scene.world
    if w is not None:
        try:
            bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
            world_rgb = tuple(_srgb(c) for c in bg.inputs["Color"].default_value[:3])
        except Exception:
            world_rgb = tuple(_srgb(c) for c in w.color)

    return SceneData(blend_path.name, unit, meshes, instances, materials, lights, cameras,
                     world_rgb, skipped)


def _plain(v):
    try:
        return v.to_list()
    except AttributeError:
        return v.to_dict() if hasattr(v, "to_dict") else v
