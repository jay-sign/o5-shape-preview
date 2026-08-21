"""
Validate the pure-Python rebuild against the ground truth measured from the
original .blend.  Starts from an EMPTY file -- nothing is appended or linked.
"""
import os, sys, json, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy
from blendkit import ir as bkir
from blendkit import rebuild as bkrebuild

OUT = os.path.join(HERE, "..", "python_api", "out")
DATA = os.path.join(HERE, "..", "python_api", "buildings", "data")

# ------------------------------------------------------------------ empty scene
bpy.ops.wm.read_factory_settings(use_empty=True)
print("start: objects=%d node_groups=%d materials=%d"
      % (len(bpy.data.objects), len(bpy.data.node_groups), len(bpy.data.materials)))

ir = bkir.read_ir(os.path.join(DATA, "buildings_ir.json"))
report = bkrebuild.rebuild_all(ir)
print(report.summary())

# group warnings by kind so the list is readable
kinds = collections.Counter()
for w in report.warnings:
    if "placeholder" in w:
        kinds["image placeholder"] += 1
    elif "unresolved" in w:
        kinds["unresolved pointer"] += 1
    elif "enum" in w:
        kinds["enum mismatch"] += 1
    elif "could not set" in w:
        kinds["property set failed"] += 1
    elif "socket missing" in w or "link" in w:
        kinds["link/socket"] += 1
    else:
        kinds["other"] += 1
print("\nwarning kinds:")
for k, v in kinds.most_common():
    print(f"  {k:<24} {v}")
non_image = [w for w in report.warnings if "placeholder" not in w]
print(f"\nnon-image warnings: {len(non_image)}")
for w in non_image[:40]:
    print("   ", w)

with open(os.path.join(OUT, "rebuild_warnings.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(report.warnings))

# ------------------------------------------------------------------ ground truth
def add_realize(ng):
    out = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
    link = next(l for l in ng.links if l.to_node == out)
    src_sock = link.from_socket          # grab before the link is invalidated
    rz = ng.nodes.new("GeometryNodeRealizeInstances")
    rz.name = "__truth_realize"
    ng.links.remove(link)
    ng.links.new(src_sock, rz.inputs[0])
    ng.links.new(rz.outputs[0], out.inputs[0])
    return rz


def eval_stats(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, depsgraph=dg)
    n_v, n_p, n_e = len(me.vertices), len(me.polygons), len(me.edges)
    bb = None
    if n_v:
        cs = [v.co for v in me.vertices]
        bb = [[round(min(c[i] for c in cs), 5), round(max(c[i] for c in cs), 5)]
              for i in range(3)]
    mm = [m.name if m else None for m in me.materials]
    uv = [l.name for l in me.uv_layers]
    attrs = sorted(a.name for a in me.attributes if not a.name.startswith("."))
    bpy.data.meshes.remove(me)
    return {"verts": n_v, "edges": n_e, "polys": n_p, "bbox": bb,
            "materials": mm, "uv_layers": uv, "attributes": attrs}


truth = bkir.read_ir(os.path.join(OUT, "ground_truth.json"))
FLOORS = [1, 2, 3, 5, 8]

print()
print("=" * 100)
print("REBUILT vs ORIGINAL")
print("=" * 100)

fails = []
checked = 0
for bname in sorted(truth, key=lambda n: int(n.split()[-1])):
    obj = bpy.data.objects.get(bname)
    if obj is None or not obj.modifiers:
        fails.append(f"{bname}: object or modifier missing in rebuild")
        continue
    ng = obj.modifiers[0].node_group
    if ng is None:
        fails.append(f"{bname}: modifier has no node group")
        continue
    if ng.name != truth[bname]["node_group"]:
        fails.append(f"{bname}: node group {ng.name} != {truth[bname]['node_group']}")
    add_realize(ng)
    ml = ng.nodes.get("Mesh Line")
    row = []
    for f in FLOORS:
        ml.inputs[0].default_value = f
        obj.update_tag()
        bpy.context.view_layer.update()
        got = eval_stats(obj)
        want = truth[bname]["floors"][str(f)]
        checked += 1
        diffs = []
        if got["verts"] != want["verts"]:
            diffs.append(f"verts {got['verts']}!={want['verts']}")
        if got["polys"] != want["polys"]:
            diffs.append(f"polys {got['polys']}!={want['polys']}")
        if got["edges"] != want["edges"]:
            diffs.append(f"edges {got['edges']}!={want['edges']}")
        if got["materials"] != want["materials"]:
            diffs.append(f"mats {got['materials']}!={want['materials']}")
        if got["bbox"] and want["bbox"]:
            for ax in range(3):
                for lim in range(2):
                    if abs(got["bbox"][ax][lim] - want["bbox"][ax][lim]) > 1e-4:
                        diffs.append(f"bbox[{ax}][{lim}] "
                                     f"{got['bbox'][ax][lim]}!={want['bbox'][ax][lim]}")
        if diffs:
            fails.append(f"{bname} floors={f}: " + "; ".join(diffs))
            row.append(f"f{f}:FAIL")
        else:
            row.append(f"f{f}:ok")
    print(f"  {bname:<14} ng={ng.name:<5} " + " ".join(row))

print()
print(f"checked {checked} cases, {len(fails)} failures")
for f in fails[:60]:
    print("  FAIL", f)

bpy.ops.wm.save_as_mainfile(
    filepath=os.path.join(OUT, "rebuilt_from_python.blend"))
print("\nsaved", os.path.join(OUT, "rebuilt_from_python.blend"))
