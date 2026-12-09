"""Load the detailed car (glTF) into Blender and put it in the simulation frame (x forward, y left, z up, metres).

Shared by the scan step (physics needs the geometry) and the renderer (it deforms exactly these vertices).
Model: "Ferrari 458 Italia" by vicent091036 (CC-BY 4.0), as shipped in the three.js examples.
"""
from __future__ import annotations

import math
import re

import numpy as np

DEFORM_SKIP = re.compile(r"^(tire|rim_|wheel(\.|$)|nuts|centre|brake(\.|$))")
WHEEL_PARTS = re.compile(r"^(tire|rim_|wheel(\.|$)|nuts|centre|brake(\.|$))")


def category(name: str) -> str:
    n = name.lower()
    if n == "body":
        return "body"
    if n == "glass":
        return "glass"
    if n in ("chrome", "plastic_gray", "yellow_trim", "grills", "wipers", "lights", "lights_red", "leds", "brakes", "blue"):
        return "skin"
    if n in ("metal",):
        return "metal"
    if WHEEL_PARTS.match(n):
        return "wheel"
    return "interior"


def load_car(glb_path: str):
    """Import the glb, bake world transforms and the frame change into the vertices. Returns {name: object}."""
    import bpy
    from mathutils import Matrix
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    fresh = [o for o in bpy.context.scene.objects if o not in before]
    Rz = Matrix.Rotation(-math.pi / 2, 4, "Z")           # model forward (+Y) -> sim forward (+X)
    out = {}
    for o in fresh:
        if o.type != "MESH":
            continue
        mw = o.matrix_world.copy()
        o.parent = None
        o.data = o.data.copy()
        o.data.transform(Rz @ mw)
        o.matrix_world = Matrix.Identity(4)
        out[o.name] = o
    for o in fresh:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    return out


def vertex_array(obj) -> np.ndarray:
    n = len(obj.data.vertices)
    a = np.empty(n * 3, np.float32)
    obj.data.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def wheel_corners(objs: dict):
    """Group wheel parts by corner; returns {corner: [names]} and each corner's wheel centre and tyre radius."""
    corners = {}
    for name, o in objs.items():
        if category(name) != "wheel":
            continue
        v = vertex_array(o)
        c = v.mean(axis=0)
        key = ("f" if c[0] > 0 else "r") + ("l" if c[1] > 0 else "r")
        corners.setdefault(key, []).append(name)
    info = {}
    for key, names in corners.items():
        tires = [n for n in names if n.startswith("tire")]
        v = vertex_array(objs[tires[0]])
        mn, mx = v.min(0), v.max(0)
        info[key] = dict(centre=((mn + mx) / 2).tolist(), radius=float((mx[2] - mn[2]) / 2), width=float(mx[1] - mn[1]) if False else float(max(mx[1] - mn[1], mx[0] - mn[0])))
    return corners, info
