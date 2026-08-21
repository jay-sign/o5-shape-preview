"""
Codegen round-trip: IR -> standalone .py -> run in an empty file -> compare to truth.
The generated script imports only bpy/mathutils; blendkit is not on its path.
"""
import os, sys, json, subprocess, runpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy
from blendkit import ir as bkir
from blendkit import codegen as bkcodegen

OUT = os.path.join(HERE, "..", "python_api", "out")
DATA = os.path.join(HERE, "..", "python_api", "buildings", "data")
GEN = os.path.join(OUT, "generated")
os.makedirs(GEN, exist_ok=True)

ir = bkir.read_ir(os.path.join(DATA, "buildings_ir.json"))

# ---- 1. one self-contained script per building, for a readable single graph -------
CASES = {"b1": "Building 1", "b3": "Building 3", "b5": "Building 5",
         "b30": "Building 29"}
paths = {}
for tree, obj in CASES.items():
    facades = sorted({
        w["collection"].replace("fc", "f")
        for w in []  # filled below from the tree itself
    })
    # collections referenced by this tree's Collection Info nodes
    colls = set()
    mats = set()
    for n in ir["node_groups"][tree]["nodes"]:
        for s in n["inputs"]:
            dv = s["default_value"]
            if isinstance(dv, dict) and dv.get("__id__") == "collections":
                colls.add(dv["name"])
            if isinstance(dv, dict) and dv.get("__id__") == "materials":
                mats.add(dv["name"])
    objs = [o for c in colls for o in ir["collections"][c]["objects"]]
    for o in objs:
        for m in ir["objects"][o].get("material_slots") or []:
            if m:
                mats.add(m["name"])
        for m in (ir["objects"][o].get("mesh") or {}).get("materials") or []:
            if m:
                mats.add(m["name"])

    sub = {
        "format": ir["format"],
        "blender_version": ir["blender_version"],
        "node_groups": {tree: ir["node_groups"][tree]},
        "materials": {m: ir["materials"][m] for m in sorted(mats) if m in ir["materials"]},
        "objects": {**{o: ir["objects"][o] for o in objs},
                    obj: ir["objects"][obj]},
        "collections": {c: ir["collections"][c] for c in sorted(colls)},
        "images": ir["images"],
    }
    p = os.path.join(GEN, f"build_{tree}.py")
    bkcodegen.write(sub, p, what=f"{obj} (node group {tree})")
    paths[tree] = p
    print(f"  wrote {os.path.relpath(p, OUT)}  "
          f"{os.path.getsize(p)//1024} KiB  "
          f"colls={sorted(colls)} mats={len(mats)} objs={len(sub['objects'])}")

# ---- 2. whole-project script ------------------------------------------------------
whole = os.path.join(GEN, "build_all_buildings.py")
bkcodegen.write(ir, whole, what="all 29 buildings from Buildings Generator.blend")
print(f"  wrote {os.path.relpath(whole, OUT)}  "
      f"{os.path.getsize(whole)//1024} KiB")

# ---- 3. syntax check -------------------------------------------------------------
import py_compile
for p in list(paths.values()) + [whole]:
    py_compile.compile(p, doraise=True)
print("all generated files compile")

# ---- 4. execute the per-building scripts in an empty file and validate -----------
truth = bkir.read_ir(os.path.join(OUT, "ground_truth.json"))
FLOORS = [1, 2, 3, 5, 8]


def add_realize(ng):
    out = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
    link = next(l for l in ng.links if l.to_node == out)
    src = link.from_socket
    rz = ng.nodes.new("GeometryNodeRealizeInstances")
    ng.links.remove(link)
    ng.links.new(src, rz.inputs[0])
    ng.links.new(rz.outputs[0], out.inputs[0])


def eval_stats(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
    r = {"verts": len(me.vertices), "edges": len(me.edges),
         "polys": len(me.polygons),
         "materials": [m.name if m else None for m in me.materials]}
    if me.vertices:
        cs = [v.co for v in me.vertices]
        r["bbox"] = [[round(min(c[i] for c in cs), 5),
                      round(max(c[i] for c in cs), 5)] for i in range(3)]
    bpy.data.meshes.remove(me)
    return r


print()
print("=" * 92)
print("GENERATED SCRIPT vs ORIGINAL")
print("=" * 92)
fails = []
for tree, bname in CASES.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # the generated script is standalone: only bpy + mathutils
    runpy.run_path(paths[tree], run_name="__main__")
    obj = bpy.data.objects.get(bname)
    if obj is None or not obj.modifiers or obj.modifiers[0].node_group is None:
        fails.append(f"{bname}: not rebuilt by generated script")
        continue
    ng = obj.modifiers[0].node_group
    add_realize(ng)
    ml = ng.nodes.get("Mesh Line")
    row = []
    for f in FLOORS:
        ml.inputs[0].default_value = f
        obj.update_tag()
        bpy.context.view_layer.update()
        got, want = eval_stats(obj), truth[bname]["floors"][str(f)]
        d = [k for k in ("verts", "edges", "polys", "materials")
             if got[k] != want[k]]
        if got.get("bbox") and want.get("bbox"):
            for ax in range(3):
                for lim in range(2):
                    if abs(got["bbox"][ax][lim] - want["bbox"][ax][lim]) > 1e-4:
                        d.append(f"bbox{ax}{lim}")
        if d:
            fails.append(f"{bname} f={f}: {d} got={got} want={want}")
            row.append(f"f{f}:FAIL")
        else:
            row.append(f"f{f}:ok")
    print(f"  {bname:<13} ng={tree:<4} " + " ".join(row))

print()
print(f"{len(fails)} failures")
for f in fails[:20]:
    print("  FAIL", f)
