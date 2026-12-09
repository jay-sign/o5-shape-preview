"""Film a recorded crush simulation (kits/impact/crush.py) with the detailed car model, in Blender Cycles. Runs inside ``bpy``.

Every vertex of the car (body, glass, interior, engine bay) is bound to the simulated structural lattice and follows it. Paint loss,
crumple and shattered glass come from the plastic strain and glass failures the simulation recorded. Nothing is keyed by hand.

    python crush_render.py <sim.npz> <out_dir> [--w 960 --h 540 --samples 8 --frames a:b]
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __package__:
    from . import car_model as cm
    from .crush import resolve_asset
else:
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import car_model as cm                                # noqa: E402
    from crush import resolve_asset                       # noqa: E402

FPS = 24
G = 9.81
GLB = str(resolve_asset("ferrari.glb"))
HDRI = str(resolve_asset("venice_sunset_1k.hdr"))


# ======================================================================================================================
# film timeline and camera
# ======================================================================================================================
def smooth(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def speed_curve(tr):
    s = np.ones_like(tr)
    s = s + (0.15 - 1.0) * smooth((tr + 0.34) / 0.30)
    s = s + (0.55 - 0.15) * smooth((tr - 0.18) / 0.47)
    s = s + (1.0 - 0.55) * smooth((tr - 0.65) / 0.35)
    return s


def timeline(t_fall, t_rec_end, t_start=0.35):
    tau = np.arange(t_start, t_fall + t_rec_end, 0.0005)
    tr = tau - t_fall
    film = np.concatenate([[0], np.cumsum(FPS / speed_curve(tr[:-1]) * np.diff(tau))])
    n = int(film[-1]) + 1
    return np.interp(np.arange(n), film, tau)


def camera_at(tau, t_fall, f, f_cut, roof):
    """Front-left cameras (the car's nose points to +x). A wide shot of the drop, a hard cut, then a slow orbit and pull-back."""
    tr = tau - t_fall
    if tr < -0.30:
        u = f / max(1, f_cut)
        pos = np.array([11.0, -6.2, 1.2]) + u * np.array([-0.9, 0.5, 0.1])
        tgt = np.array([0.0, 0.0, 5.0 - 1.5 * u])
        lens = 26.0
    else:
        k = smooth((tr + 0.30) / 1.0)
        pos = np.array([4.6, -3.9, 0.62]) * (1 - k) + np.array([3.4, -5.3, 0.95]) * k
        pull = smooth((tr - 0.35) / 0.9)
        pos = pos * (1 - pull) + np.array([6.4, -6.8, 2.3]) * pull
        zt = 1.0 * (1 - smooth((tr + 0.1) / 0.4)) + 0.55 * smooth((tr + 0.1) / 0.4)
        tgt = np.array([-0.15, 0.0, zt]) * (1 - pull) + np.array([-0.2, 0.0, 0.6]) * pull
        lens = 34.0 + 6.0 * pull
    return pos, tgt, lens


# ======================================================================================================================
# lattice binding
# ======================================================================================================================
def bind(verts, origin, H, idx):
    p = (verts - origin) / H
    c = np.floor(p).astype(int)
    c = np.clip(c, 0, np.array(idx.shape) - 2)
    f = p - c
    ids, ws = [], []
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                ids.append(idx[c[:, 0] + dx, c[:, 1] + dy, c[:, 2] + dz])
                ws.append((f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2]))
    ids, ws = np.stack(ids, 1), np.stack(ws, 1)
    bad = ids < 0
    if bad.any():                                       # corner without a node: renormalise on the ones that exist
        ws = np.where(bad, 0.0, ws)
        ws = ws / np.maximum(ws.sum(1, keepdims=True), 1e-9)
        ids = np.where(bad, 0, ids)
    return ids.astype(np.int32), ws.astype(np.float32)


def noise3(P, freq=1.0):
    x, y, z = P[:, 0] * freq, P[:, 1] * freq, P[:, 2] * freq
    return (0.55 * np.sin(x * 37.0 + np.sin(y * 29.0 + z * 19.0) * 1.7) * np.cos(z * 31.0 - y * 11.0)
            + 0.30 * np.sin(x * 83.0 + y * 71.0 + z * 59.0) + 0.15 * np.sin(x * 151.0 - y * 127.0 + z * 97.0))


# ======================================================================================================================
# scene
# ======================================================================================================================
def _n(nt, kind, **kw):
    node = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(node, k, v)
    return node


def principled(nt):
    return next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")


def damage_paint(mat):
    """Red metallic paint with clearcoat that scratches down to bare metal and darkens with the recorded damage."""
    mat.use_nodes = True
    nt = mat.node_tree
    b = principled(nt)
    ad = _n(nt, "ShaderNodeAttribute", attribute_name="dmg")
    ar = _n(nt, "ShaderNodeAttribute", attribute_name="rest")
    noise = _n(nt, "ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 26.0; noise.inputs["Detail"].default_value = 8.0
    nt.links.new(ar.outputs["Vector"], noise.inputs["Vector"])
    m1 = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); m1.inputs[1].default_value = 2.4
    nt.links.new(ad.outputs["Fac"], m1.inputs[0])
    sn = _n(nt, "ShaderNodeMath", operation="SUBTRACT"); sn.inputs[1].default_value = 0.5
    nt.links.new(noise.outputs["Fac"], sn.inputs[0])
    mn = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); mn.inputs[1].default_value = 1.2
    nt.links.new(sn.outputs[0], mn.inputs[0])
    ad2 = _n(nt, "ShaderNodeMath", operation="ADD"); nt.links.new(m1.outputs[0], ad2.inputs[0]); nt.links.new(mn.outputs[0], ad2.inputs[1])
    sb = _n(nt, "ShaderNodeMath", operation="SUBTRACT", use_clamp=True); sb.inputs[1].default_value = 0.30
    nt.links.new(ad2.outputs[0], sb.inputs[0])
    paint = _n(nt, "ShaderNodeRGB"); paint.outputs[0].default_value = (0.42, 0.012, 0.015, 1)
    steel = _n(nt, "ShaderNodeRGB"); steel.outputs[0].default_value = (0.40, 0.40, 0.42, 1)
    mix = _n(nt, "ShaderNodeMix", data_type="RGBA")
    nt.links.new(sb.outputs[0], mix.inputs["Factor"]); nt.links.new(paint.outputs[0], mix.inputs["A"]); nt.links.new(steel.outputs[0], mix.inputs["B"])
    soot = _n(nt, "ShaderNodeMix", data_type="RGBA"); soot.inputs["B"].default_value = (0.01, 0.01, 0.012, 1)
    dd = _n(nt, "ShaderNodeMath", operation="MULTIPLY", use_clamp=True); dd.inputs[1].default_value = 0.55
    nt.links.new(ad.outputs["Fac"], dd.inputs[0])
    nt.links.new(dd.outputs[0], soot.inputs["Factor"]); nt.links.new(mix.outputs["Result"], soot.inputs["A"])
    nt.links.new(soot.outputs["Result"], b.inputs["Base Color"])
    mr = _n(nt, "ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.22; mr.inputs["To Max"].default_value = 0.55
    nt.links.new(sb.outputs[0], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
    inv = _n(nt, "ShaderNodeMath", operation="SUBTRACT"); inv.inputs[0].default_value = 1.0
    nt.links.new(sb.outputs[0], inv.inputs[1]); nt.links.new(inv.outputs[0], b.inputs["Coat Weight"])
    b.inputs["Coat Roughness"].default_value = 0.03
    b.inputs["Metallic"].default_value = 0.65


def shatter_glass(mat):
    """Tinted glass that turns into frosted, cracked glass where the structure around it failed."""
    mat.use_nodes = True
    nt = mat.node_tree
    b = principled(nt)
    ad = _n(nt, "ShaderNodeAttribute", attribute_name="dmg")
    ar = _n(nt, "ShaderNodeAttribute", attribute_name="rest")
    sh = _n(nt, "ShaderNodeMapRange"); sh.inputs["From Min"].default_value = 0.10; sh.inputs["From Max"].default_value = 0.30
    nt.links.new(ad.outputs["Fac"], sh.inputs["Value"])
    vor = _n(nt, "ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE"); vor.inputs["Scale"].default_value = 40.0
    nt.links.new(ar.outputs["Vector"], vor.inputs["Vector"])
    cr_ = _n(nt, "ShaderNodeMapRange"); cr_.inputs["From Max"].default_value = 0.07
    nt.links.new(vor.outputs["Distance"], cr_.inputs["Value"])
    frost = _n(nt, "ShaderNodeMix", data_type="RGBA")
    frost.inputs["A"].default_value = (0.95, 0.97, 1.0, 1); frost.inputs["B"].default_value = (0.30, 0.34, 0.38, 1)
    nt.links.new(cr_.outputs["Result"], frost.inputs["Factor"])
    fin = _n(nt, "ShaderNodeMix", data_type="RGBA"); fin.inputs["A"].default_value = (0.02, 0.025, 0.03, 1)
    nt.links.new(sh.outputs["Result"], fin.inputs["Factor"]); nt.links.new(frost.outputs["Result"], fin.inputs["B"])
    nt.links.new(fin.outputs["Result"], b.inputs["Base Color"])
    ra = _n(nt, "ShaderNodeMapRange"); ra.inputs["To Min"].default_value = 0.30; ra.inputs["To Max"].default_value = 0.92
    nt.links.new(sh.outputs["Result"], ra.inputs["Value"]); nt.links.new(ra.outputs["Result"], b.inputs["Alpha"])
    rg = _n(nt, "ShaderNodeMapRange"); rg.inputs["To Min"].default_value = 0.04; rg.inputs["To Max"].default_value = 0.5
    nt.links.new(sh.outputs["Result"], rg.inputs["Value"]); nt.links.new(rg.outputs["Result"], b.inputs["Roughness"])
    b.inputs["Specular IOR Level"].default_value = 0.9


def solid_material(name, color, rough=0.5, metal=0.0, emit=None):
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = principled(m.node_tree)
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit[0], 1)
        b.inputs["Emission Strength"].default_value = emit[1]
    return m


def block_material():
    import bpy
    m = solid_material("Block", (1.0, 0.45, 0.0), 0.42, 0.15)
    nt = m.node_tree
    b = principled(nt)
    tc = _n(nt, "ShaderNodeTexCoord")
    sp = _n(nt, "ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Generated"], sp.inputs[0])
    a1 = _n(nt, "ShaderNodeMath", operation="ADD"); nt.links.new(sp.outputs["X"], a1.inputs[0]); nt.links.new(sp.outputs["Y"], a1.inputs[1])
    a2 = _n(nt, "ShaderNodeMath", operation="ADD"); nt.links.new(a1.outputs[0], a2.inputs[0]); nt.links.new(sp.outputs["Z"], a2.inputs[1])
    mu = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); mu.inputs[1].default_value = 22.0; nt.links.new(a2.outputs[0], mu.inputs[0])
    sn = _n(nt, "ShaderNodeMath", operation="SINE"); nt.links.new(mu.outputs[0], sn.inputs[0])
    st = _n(nt, "ShaderNodeMath", operation="GREATER_THAN"); st.inputs[1].default_value = 0.0; nt.links.new(sn.outputs[0], st.inputs[0])
    bd = _n(nt, "ShaderNodeMath", operation="LESS_THAN"); bd.inputs[1].default_value = 0.30; nt.links.new(sp.outputs["Z"], bd.inputs[0])
    hz = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); nt.links.new(st.outputs[0], hz.inputs[0]); nt.links.new(bd.outputs[0], hz.inputs[1])
    geo = _n(nt, "ShaderNodeNewGeometry")
    wear = _n(nt, "ShaderNodeMapRange"); wear.inputs["From Min"].default_value = 0.64; wear.inputs["From Max"].default_value = 0.80
    nt.links.new(geo.outputs["Pointiness"], wear.inputs["Value"])
    nz = _n(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 30.0
    wz = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); nt.links.new(wear.outputs["Result"], wz.inputs[0]); nt.links.new(nz.outputs["Fac"], wz.inputs[1])
    c1 = _n(nt, "ShaderNodeMix", data_type="RGBA"); c1.inputs["A"].default_value = (1.0, 0.42, 0.0, 1); c1.inputs["B"].default_value = (0.012, 0.012, 0.012, 1)
    nt.links.new(hz.outputs[0], c1.inputs["Factor"])
    c2 = _n(nt, "ShaderNodeMix", data_type="RGBA"); c2.inputs["B"].default_value = (0.45, 0.45, 0.47, 1)
    nt.links.new(wz.outputs[0], c2.inputs["Factor"]); nt.links.new(c1.outputs["Result"], c2.inputs["A"])
    nt.links.new(c2.outputs["Result"], b.inputs["Base Color"])
    return m


def set_world(sc, sun, hdri_path: str | None = None):
    """HDRI sunset for lighting and reflections, rotated so its sun sits where the sun lamp is (or procedural fallback)."""
    import bpy
    target = Path(hdri_path or HDRI)
    if not target.is_file():
        return None, np.array([0.30, -0.85, 0.42])
    img = bpy.data.images.load(str(target))
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    lum = px[..., :3].mean(axis=2)
    iy, ix = np.unravel_index(np.argmax(lum), lum.shape)
    u, v = (ix + 0.5) / w, (iy + 0.5) / h
    lon, lat = (u - 0.5) * 2 * math.pi, (v - 0.5) * math.pi
    d = np.array([-math.cos(lon) * math.cos(lat), math.sin(lon) * math.cos(lat), math.sin(lat)])
    return img, d


def build_scene(sim, args):
    import bpy
    from mathutils import Matrix, Vector
    from shape_tools import stage
    os.environ["O5_SHAPE_BLENDER_ENGINE"] = "CYCLES"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    stage.build_stage("golden_hour", floor="asphalt", physics=False)
    stage.configure_render(sc, "draft", width=args.w, height=args.h, fps=FPS)
    cy = sc.cycles
    cy.device = "CPU"; cy.samples = args.samples; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 5; cy.glossy_bounces = 4; cy.transmission_bounces = 2; cy.diffuse_bounces = 2; cy.transparent_max_bounces = 8
    cy.caustics_reflective = False; cy.caustics_refractive = False; cy.sample_clamp_indirect = 6.0
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.45
    sc.render.filter_size = 1.2
    # ---- light: HDRI sunset, sun lamp aligned with the HDRI's own sun
    sun = next(o for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "SUN")
    img, d = set_world(sc, sun, getattr(args, "hdri", None))
    want = Vector((0.30, -0.85, 0.0)).normalized()                         # azimuth of the sun in the scene: behind-right of the hero camera
    rot = math.atan2(want.y, want.x) - math.atan2(d[1], d[0])
    s_dir = Vector((math.cos(math.atan2(d[1], d[0]) + rot) * math.cos(math.asin(d[2])), math.sin(math.atan2(d[1], d[0]) + rot) * math.cos(math.asin(d[2])), d[2]))
    sun.rotation_euler = (-s_dir).to_track_quat("-Z", "Y").to_euler()
    sun.data.energy = 2.2
    sun.data.color = (1.0, 0.78, 0.55)
    sun.data.angle = math.radians(1.4)
    if img is not None:
        w = sc.world
        w.use_nodes = True
        nt = w.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        env = _n(nt, "ShaderNodeTexEnvironment"); env.image = img
        mp = _n(nt, "ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, -rot)
        tc = _n(nt, "ShaderNodeTexCoord")
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        bg = _n(nt, "ShaderNodeBackground"); bg.inputs["Strength"].default_value = 1.1
        out = _n(nt, "ShaderNodeOutputWorld")
        nt.links.new(env.outputs["Color"], bg.inputs["Color"]); nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    sc.view_settings.exposure = -0.3

    # ---- the car
    objs = cm.load_car(str(getattr(args, "glb", None) or GLB))
    origin, H, idx = sim["origin"], float(sim["H"]), sim["idx"]
    P_ref = sim["nodes"][0]
    parts = {}
    for name, o in objs.items():
        cat = cm.category(name)
        if cat == "wheel":
            continue
        v = cm.vertex_array(o)
        ids, ws = bind(v, origin, H, idx)
        ffd0 = np.einsum("vc,vcd->vd", ws, P_ref[ids])
        entry = dict(obj=o, rest=v, ids=ids, w=ws, ffd0=ffd0, cat=cat)
        if cat in ("body", "glass", "skin"):
            o.data.attributes.new("dmg", "FLOAT", "POINT")
            ar = o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT")
            ar.data.foreach_set("vector", v.ravel())
            nrm = np.empty(len(o.data.vertices) * 3, np.float32)
            o.data.vertex_normals.foreach_get("vector", nrm) if hasattr(o.data, "vertex_normals") else None
            entry["nrm"] = nrm.reshape(-1, 3)
            entry["noise"] = noise3(v, 1.0).astype(np.float32)
        parts[name] = entry
    for name, e in parts.items():
        for slot in e["obj"].material_slots:
            if slot.material and slot.material.name.startswith("Body_Color"):
                slot.material = slot.material.copy()
                damage_paint(slot.material)
            elif slot.material and slot.material.name.startswith("Glass_Gray"):
                slot.material = slot.material.copy()
                shatter_glass(slot.material)
    # wheels: parent every part of a corner to an empty at the wheel centre
    corners, info = cm.wheel_corners(objs)
    wheels = {}
    for key, names in corners.items():
        c = np.array(info[key]["centre"])
        emp = bpy.data.objects.new("W_" + key, None)
        sc.collection.objects.link(emp)
        emp.location = Vector(c.tolist())
        for n in names:
            o = objs[n]
            o.data.transform(Matrix.Translation(Vector((-c).tolist())))
            o.parent = emp
        wheels[key] = emp
    wnodes = sim["wheel_nodes"]
    wmap = {k: int(wnodes[i]) for i, k in enumerate(("fl", "fr", "rl", "rr"))}
    # ---- block
    bs = sim["meta"]["block_size"]
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    block = bpy.context.active_object
    block.name = "Block"; block.scale = bs
    bpy.ops.object.transform_apply(scale=True)
    bev = block.modifiers.new("bevel", "BEVEL"); bev.width, bev.segments, bev.limit_method = 0.04, 3, "ANGLE"
    bpy.ops.object.modifier_apply(modifier="bevel")
    bpy.ops.object.shade_smooth()
    block.data.materials.append(block_material())
    bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.03, location=(0, 0, bs[2] / 2 + 0.07), rotation=(math.pi / 2, 0, 0))
    eye = bpy.context.active_object
    eye.data.materials.append(solid_material("Steel", (0.5, 0.5, 0.52), 0.35, 1.0)); eye.parent = block
    # ---- parking lines + camera
    def box(name, loc, size, mat):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
        o = bpy.context.active_object; o.name = name; o.scale = size; o.data.materials.append(mat)
    line = solid_material("Line", (0.6, 0.6, 0.56), 0.8)
    for sy in (-1.65, 1.65):
        box("Line", (0.0, sy, 0.004), (7.4, 0.11, 0.004), line)
    box("LineEnd", (-3.5, 0.0, 0.004), (0.11, 3.4, 0.004), line)
    cam_d = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
    cam_d.sensor_width = 36.0
    cam_d.dof.use_dof = True; cam_d.dof.aperture_fstop = 2.4
    focus = bpy.data.objects.new("Focus", None); sc.collection.objects.link(focus); cam_d.dof.focus_object = focus
    return dict(bpy=bpy, sc=sc, parts=parts, wheels=wheels, wmap=wmap, block=block, cam=cam, cam_d=cam_d, focus=focus,
                Matrix=Matrix, Vector=Vector)


# ======================================================================================================================
def state_at(sim, t_rec):
    t, meta = sim["t"], sim["meta"]
    if t_rec <= 0:
        tf = meta["t_fall"]                                  # free fall from rest: it arrives at the roof with v0 = g * t_fall
        c = np.array(meta["c0"]) + np.array([0, 0, G * tf * (-t_rec) - 0.5 * G * t_rec ** 2])
        return sim["nodes"][0], np.zeros_like(sim["dmg"][0], dtype=np.float32), c, sim["block_R"][0], sim["tire_pen"][0]
    i = min(max(int(np.searchsorted(t, t_rec) - 1), 0), len(t) - 2)
    a = (t_rec - t[i]) / (t[i + 1] - t[i])
    nodes = (1 - a) * sim["nodes"][i] + a * sim["nodes"][i + 1]
    dmg = (1 - a) * sim["dmg"][i].astype(np.float32) + a * sim["dmg"][i + 1].astype(np.float32)
    c = (1 - a) * sim["block_c"][i] + a * sim["block_c"][i + 1]
    R = sim["block_R"][i] if a < 0.5 else sim["block_R"][i + 1]
    pen = (1 - a) * sim["tire_pen"][i] + a * sim["tire_pen"][i + 1]
    return nodes, dmg, c, R, pen


def look_at(cam, pos, tgt, Vector):
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("sim"); ap.add_argument("out")
    ap.add_argument("--w", type=int, default=960); ap.add_argument("--h", type=int, default=540)
    ap.add_argument("--samples", type=int, default=8); ap.add_argument("--frames", default="")
    ap.add_argument("--plan", action="store_true")
    args = ap.parse_args()
    z = np.load(args.sim, allow_pickle=True)
    meta = json.loads(str(z["meta"]))
    sim = {k: z[k] for k in z.files if k != "meta"}
    sim["meta"] = meta
    sim["H"] = float(z["H"])
    t_fall = meta["t_fall"]
    taus = timeline(t_fall, min(meta["t_end"], 1.0))
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    f_cut = int(np.searchsorted(taus, t_fall - 0.30))
    json.dump(dict(taus=taus.tolist(), t_fall=t_fall, f_cut=f_cut, fps=FPS), open(out / "timeline.json", "w"))
    if args.plan:
        print("frames", len(taus), "cut at", f_cut)
        return
    S = build_scene(sim, args)
    import bpy
    sc, Vector, Matrix = S["sc"], S["Vector"], S["Matrix"]
    parts, P_ref = S["parts"], sim["nodes"][0]
    a, b = (args.frames.split(":") + [""])[:2] if args.frames else ("0", "")
    f0, f1 = int(a or 0), (int(b) if b else len(taus))
    block = S["block"]
    for f in range(len(taus)):
        _, _, c, R, _ = state_at(sim, taus[f] - t_fall)
        block.location = Vector(c.tolist()); block.rotation_mode = "QUATERNION"
        block.rotation_quaternion = Matrix(R.tolist()).to_quaternion()
        block.keyframe_insert("location", frame=f + 1); block.keyframe_insert("rotation_quaternion", frame=f + 1)
    hx = np.array(meta["block_size"]) / 2 + 0.006
    for f in range(f0, f1):
        path = out / f"f_{f:04d}.png"
        if path.exists():
            continue
        t0 = time.time()
        tau = taus[f]; tr = tau - t_fall
        nodes, dmg, c, R, pen = state_at(sim, tr)
        sc.frame_set(f + 1)
        for name, e in parts.items():
            V = e["rest"] + (np.einsum("vc,vcd->vd", e["w"], nodes[e["ids"]]) - e["ffd0"])
            if "noise" in e:
                dv = np.clip(1.8 * np.einsum("vc,vc->v", e["w"], dmg[e["ids"]]), 0, 1)
                V = V + e["nrm"] * (dv ** 1.0 * 0.065 * e["noise"])[:, None]
                e["obj"].data.attributes["dmg"].data.foreach_set("value", dv.astype(np.float32))
            q = (V - c) @ R
            ins = (np.abs(q) < hx).all(axis=1)
            if ins.any():
                qi = q[ins]
                dpq = hx - np.abs(qi)
                dpq[qi[:, 2] > 0, 2] = 1e3
                ax = dpq.argmin(axis=1)
                r_ = np.arange(len(qi))
                qi[r_, ax] = np.sign(qi[r_, ax] + 1e-12) * hx[ax]
                V[ins] = c + qi @ R.T
            V[:, 2] = np.maximum(V[:, 2], 0.01)
            e["obj"].data.vertices.foreach_set("co", V.astype(np.float32).ravel())
            e["obj"].data.update()
        for key, emp in S["wheels"].items():
            p = nodes[S["wmap"][key]]
            i = ("fl", "fr", "rl", "rr").index(key)
            sq = float(pen[i]) / 0.358
            emp.location = Vector(p.tolist())
            emp.scale = (1 + 0.5 * sq, 1 + 0.5 * sq, 1 - sq)
        pos, tgt, lens = camera_at(tau, t_fall, f, f_cut, meta["roof_top_before_m"])
        look_at(S["cam"], pos, tgt, Vector)
        S["cam_d"].lens = lens
        S["focus"].location = Vector(tgt)
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        print(f"frame {f} tau={tau:.3f} {time.time() - t0:.1f}s", flush=True)


def render_crush_frames(sim_path: str | Path, out_dir: str | Path, w: int = 640, h: int = 360, samples: int = 4,
                        max_frames: int = 0, glb: str | Path | None = None, hdri: str | Path | None = None, progress=None) -> Path:
    """Render deformed mesh & shattering glass frames using Blender Cycles/EEVEE inside the current Python process."""
    import types
    sim_path = Path(sim_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    z = np.load(str(sim_path), allow_pickle=True)
    meta = json.loads(str(z["meta"]))
    sim = {k: z[k] for k in z.files if k != "meta"}
    sim["meta"] = meta
    sim["H"] = float(z["H"])
    t_fall = meta["t_fall"]
    taus = timeline(t_fall, min(meta["t_end"], 1.0))
    if max_frames and max_frames > 0 and len(taus) > max_frames:
        idx_sub = np.linspace(0, len(taus) - 1, max_frames, dtype=int)
        taus = taus[idx_sub]
    f_cut = int(np.searchsorted(taus, t_fall - 0.30))
    (out / "timeline.json").write_text(json.dumps(dict(taus=taus.tolist(), t_fall=t_fall, f_cut=f_cut, fps=FPS)), encoding="utf-8")
    args = types.SimpleNamespace(w=int(w), h=int(h), samples=int(samples),
                                 glb=str(glb or resolve_asset("ferrari.glb")),
                                 hdri=str(hdri or resolve_asset("venice_sunset_1k.hdr")))
    S = build_scene(sim, args)
    sc, Vector, Matrix = S["sc"], S["Vector"], S["Matrix"]
    parts = S["parts"]
    block = S["block"]
    for f in range(len(taus)):
        _, _, c, R, _ = state_at(sim, taus[f] - t_fall)
        block.location = Vector(c.tolist()); block.rotation_mode = "QUATERNION"
        block.rotation_quaternion = Matrix(R.tolist()).to_quaternion()
        block.keyframe_insert("location", frame=f + 1); block.keyframe_insert("rotation_quaternion", frame=f + 1)
    hx = np.array(meta["block_size"]) / 2 + 0.006
    for f in range(len(taus)):
        path = out / f"f_{f:04d}.png"
        if progress and f % 4 == 0:
            progress(f / max(1, len(taus)))
        tau = taus[f]; tr = tau - t_fall
        nodes, dmg, c, R, pen = state_at(sim, tr)
        sc.frame_set(f + 1)
        for name, e in parts.items():
            V = e["rest"] + (np.einsum("vc,vcd->vd", e["w"], nodes[e["ids"]]) - e["ffd0"])
            if "noise" in e:
                dv = np.clip(1.8 * np.einsum("vc,vc->v", e["w"], dmg[e["ids"]]), 0, 1)
                V = V + e["nrm"] * (dv ** 1.0 * 0.065 * e["noise"])[:, None]
                e["obj"].data.attributes["dmg"].data.foreach_set("value", dv.astype(np.float32))
            q = (V - c) @ R
            ins = (np.abs(q) < hx).all(axis=1)
            if ins.any():
                qi = q[ins]
                dpq = hx - np.abs(qi)
                dpq[qi[:, 2] > 0, 2] = 1e3
                ax = dpq.argmin(axis=1)
                r_ = np.arange(len(qi))
                qi[r_, ax] = np.sign(qi[r_, ax] + 1e-12) * hx[ax]
                V[ins] = c + qi @ R.T
            V[:, 2] = np.maximum(V[:, 2], 0.01)
            e["obj"].data.vertices.foreach_set("co", V.astype(np.float32).ravel())
            e["obj"].data.update()
        for key, emp in S["wheels"].items():
            p = nodes[S["wmap"][key]]
            i = ("fl", "fr", "rl", "rr").index(key)
            sq = float(pen[i]) / 0.358
            emp.location = Vector(p.tolist())
            emp.scale = (1 + 0.5 * sq, 1 + 0.5 * sq, 1 - sq)
        pos, tgt, lens = camera_at(tau, t_fall, f, f_cut, meta["roof_top_before_m"])
        look_at(S["cam"], pos, tgt, Vector)
        S["cam_d"].lens = lens
        S["focus"].location = Vector(tgt)
        sc.render.filepath = str(path)
        S["bpy"].ops.render.render(write_still=True)
    return out


if __name__ == "__main__":
    main()
