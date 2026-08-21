"""
Validate the CLEAN API (buildings.generator + buildings.direct) against the
ground truth measured from the original .blend.

This is the independent cross-check.  ground_truth.json was produced by loading
the original file, injecting Realize Instances, and measuring the evaluated mesh
at 1/2/3/5/8 floors.  Neither buildings.generator (a hand-written parametric node
graph) nor buildings.direct (pure Python linear algebra) replays the IR, so
agreement here means the workflow was genuinely understood, not just copied.

    "../../.venv/Scripts/python.exe" _inspect/12_clean_api_test.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy

OUT = os.path.join(HERE, "..", "python_api", "out")
with open(os.path.join(OUT, "ground_truth.json"), encoding="utf-8") as fh:
    TRUTH = json.load(fh)

TOL = 2e-4
failures, checked = [], 0


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def measure(obj):
    """Evaluate obj -> (verts, edges, polys, bbox, material names).

    bbox matches the ground-truth layout: ((minx, maxx), (miny, maxy), (minz, maxz)).
    """
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, depsgraph=dg)
    mw = obj.matrix_world
    if me.vertices:
        pts = [mw @ v.co for v in me.vertices]
        bbox = tuple((min(p[i] for p in pts), max(p[i] for p in pts))
                     for i in range(3))
    else:
        bbox = ((0, 0), (0, 0), (0, 0))
    out = (len(me.vertices), len(me.edges), len(me.polygons), bbox,
           [m.name if m else None for m in me.materials])
    bpy.data.meshes.remove(me)
    return out


def bbox_delta(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(3) for j in range(2))


FLOOR_SETS = {b: sorted(int(k) for k in r["floors"]) for b, r in TRUTH.items()}
print(f"ground truth: {len(TRUTH)} buildings x "
      f"{sorted({f for v in FLOOR_SETS.values() for f in v})} floors")

# ------------------------------------------- 1. both backends vs. measured truth
for backend in ("gn", "direct"):
    nf = 0
    for bname, rec in TRUTH.items():
        reset()
        from buildings import BuildingGenerator

        for floors in FLOOR_SETS[bname]:
            exp = rec["floors"][str(floors)]
            gen = BuildingGenerator.from_preset(bname, floors=floors,
                                                with_materials=False)
            obj = (gen.build(name=f"{bname}_{floors}", realize=True)
                   if backend == "gn" else
                   gen.build_mesh(name=f"{bname}_{floors}"))
            v, e, p, bbox, _ = measure(obj)
            checked += 1

            why = []
            if v != exp["verts"]:
                why.append(f"verts {v}!={exp['verts']}")
            if p != exp["polys"]:
                why.append(f"polys {p}!={exp['polys']}")
            if backend == "gn" and e != exp["edges"]:
                why.append(f"edges {e}!={exp['edges']}")
            d = bbox_delta(bbox, exp["bbox"])
            if d > TOL:
                why.append(f"bbox off by {d:.6f}")
            if why:
                nf += 1
                failures.append(f"[{backend}] {bname} f={floors}: " + "; ".join(why))
            bpy.data.objects.remove(obj, do_unlink=True)
    print(f"  {backend:6s}: {nf} mismatches / {len(TRUTH) * 5} cases")

# ------------------------------------------------- 2. material slot order & names
reset()
from buildings import BuildingGenerator

slot_fail = 0
for bname, rec in TRUTH.items():
    exp = rec["floors"]["2"].get("materials")
    if exp is None:
        continue
    for backend in ("gn", "direct"):
        gen = BuildingGenerator.from_preset(bname, floors=2)
        obj = (gen.build(name=f"s_{bname}", realize=True) if backend == "gn"
               else gen.build_mesh(name=f"s_{bname}"))
        got = measure(obj)[4] if backend == "gn" else \
            [m.name if m else None for m in obj.data.materials]
        if got != exp:
            slot_fail += 1
            failures.append(f"[slots/{backend}] {bname}: {got} != {exp}")
        bpy.data.objects.remove(obj, do_unlink=True)
print(f"  slots : {slot_fail} mismatches / {2 * len(TRUTH)} cases")

# --------------------------------------------- 3. the two backends agree exactly
reset()
from buildings import BuildingGenerator

xfail = 0
for bname in list(TRUTH):
    for floors in (1, 4, 11):
        gen = BuildingGenerator.from_preset(bname, floors=floors,
                                            with_materials=False)
        a = gen.build(name=f"a_{bname}", realize=True)
        b = gen.build_mesh(name=f"b_{bname}")
        va, _, pa, ba, _ = measure(a)
        vb, _, pb, bb, _ = measure(b)
        if (va, pa) != (vb, pb) or bbox_delta(ba, bb) > TOL:
            xfail += 1
            failures.append(f"[cross] {bname} f={floors}: gn=({va},{pa}) "
                            f"direct=({vb},{pb}) bbox {bbox_delta(ba, bb):.6f}")
        bpy.data.objects.remove(a, do_unlink=True)
        bpy.data.objects.remove(b, do_unlink=True)
print(f"  cross : {xfail} mismatches / {3 * len(TRUTH)} cases")

# -------------------------------------- 4. off-preset shapes the original cannot do
reset()
from buildings import BuildingGenerator

gen_fail = 0
print("  generated footprints beyond the original's fixed 1x1 / 2x1:")
for w, d, f in ((1, 1, 1), (2, 1, 3), (4, 3, 20), (6, 6, 2), (3, 5, 40)):
    gen = BuildingGenerator.box(width=w, depth=d, floors=f, with_materials=False)
    want_v, want_f = gen.predicted_counts()
    obj = gen.build(name=f"box{w}x{d}", realize=True)
    mesh = gen.build_mesh(name=f"boxm{w}x{d}")
    v, _, p, bbox, _ = measure(obj)
    v2, _, p2, bbox2, _ = measure(mesh)
    fp = (round(bbox[0][1] - bbox[0][0], 4), round(bbox[1][1] - bbox[1][0], 4))
    top = round(bbox[2][1], 4)
    ok = (v == v2 == want_v and p == p2 == want_f
          and bbox_delta(bbox, bbox2) <= TOL
          and fp == (float(w), float(d)) and abs(top - f) < 1e-4)
    if not ok:
        gen_fail += 1
        failures.append(f"[box] {w}x{d}x{f}: gn=({v},{p}) direct=({v2},{p2}) "
                        f"want=({want_v},{want_f}) fp={fp} top={top}")
    else:
        print(f"    {w}x{d}, {f:2d} floors: {v:5d} verts {p:5d} faces "
              f"footprint {fp[0]:.0f}x{fp[1]:.0f} top z={top:g}")
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.objects.remove(mesh, do_unlink=True)
print(f"  box   : {gen_fail} mismatches / 5 cases")

# ------------------------------- 5. Panel.normalized() lands at base_z = 0 cleanly
reset()
from buildings import BuildingGenerator, facades

norm_fail = 0
for pname in ("f1", "f2", "f14", "f28"):
    panel = facades.get(pname).normalized()
    gen = BuildingGenerator.box(width=2, depth=2, floors=3, panel=panel,
                                with_materials=False)
    gen.slab = None                     # walls only, so z reflects the panels
    obj = gen.build_mesh(name=f"norm_{pname}")
    _, _, _, bbox, _ = measure(obj)
    h = panel.storey_height
    lo, hi = bbox[2]
    if abs(lo) > 1e-3 or abs(hi - (2.0 + h)) > 1e-3:
        norm_fail += 1
        failures.append(f"[norm] {pname}: z [{lo:.5f}, {hi:.5f}], "
                        f"expected [0, {2.0 + h:.5f}]")
    bpy.data.objects.remove(obj, do_unlink=True)
print(f"  norm  : {norm_fail} mismatches / 4 cases")

# --------------------------------------- 6. Floors really is a live modifier input
reset()
from buildings import BuildingGenerator

param_fail = 0
gen = BuildingGenerator.from_preset("Building 5", floors=3, with_materials=False)
obj = gen.build(name="param", realize=True)
seen = []
for floors in (1, 2, 7, 25, 3):
    BuildingGenerator.set_floors(obj, floors)
    got_param = BuildingGenerator.get_floors(obj)
    v, _, p, _, _ = measure(obj)
    exp_v, exp_p = BuildingGenerator.from_preset(
        "Building 5", floors=floors).predicted_counts()
    seen.append((floors, v, p))
    if got_param != floors or (v, p) != (exp_v, exp_p):
        param_fail += 1
        failures.append(f"[param] floors={floors}: param={got_param} "
                        f"got ({v},{p}) want ({exp_v},{exp_p})")
print(f"  param : {param_fail} mismatches / 5 cases  "
      f"one object re-evaluated: " +
      ", ".join(f"{f}f->{v}v" for f, v, _ in seen))

# ------------------------------------------------- 7. every material builds clean
reset()
from buildings import materials

built = materials.build_all()
bad = [n for n, m in built.items()
       if m.node_tree is None or len(m.node_tree.nodes) < 4
       or not any(n_.bl_idname == "ShaderNodeBsdfPrincipled"
                  for n_ in m.node_tree.nodes)]
print(f"  mats  : built {len(built)}, {len(bad)} incomplete")
if bad:
    failures.append(f"[mats] incomplete: {bad}")

print("=" * 72)
print(f"{checked} geometry comparisons against measured truth, "
      f"{len(failures)} failures")
for f in failures[:40]:
    print("  FAIL", f)
if len(failures) > 40:
    print(f"  ... and {len(failures) - 40} more")
print("CLEAN API OK" if not failures else "CLEAN API MISMATCH")
