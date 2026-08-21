"""Inspect materials + evaluate ground-truth geometry from the original file."""
import os, sys, json, math, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy
from blendkit import ir as bkir
from blendkit import report as bkreport

BLEND = sys.argv[-1]
OUT = os.path.join(HERE, "..", "python_api", "out")
bpy.ops.wm.open_mainfile(filepath=BLEND)

# ---------------------------------------------------------------- materials
mats = ["window1", "w2", "w3", "w6", "w12"]
full = bkir.extract_blend(node_groups=[], materials=mats, objects=[], collections=[],
                          include_geometry=False, include_images=False)
with open(os.path.join(OUT, "report_materials.txt"), "w", encoding="utf-8") as fh:
    for m in mats:
        if m in full["materials"] and "node_tree" in full["materials"][m]:
            fh.write(bkreport.format_tree(full["materials"][m]["node_tree"]))
            fh.write("\n\n")
print("wrote report_materials.txt")

print("=" * 90)
print("MATERIAL NODE TYPES (all 29)")
print("=" * 90)
hist = collections.Counter()
for m in bpy.data.materials:
    if m.node_tree:
        for n in m.node_tree.nodes:
            hist[n.bl_idname] += 1
for k, v in hist.most_common():
    print(f"  {k:<38} {v}")

print()
print("=" * 90)
print("MATERIAL -> IMAGE MAP")
print("=" * 90)
matmap = {}
for m in sorted(bpy.data.materials, key=lambda x: x.name):
    if not m.node_tree:
        continue
    imgs = []
    for n in m.node_tree.nodes:
        if n.bl_idname == "ShaderNodeTexImage" and n.image:
            targets = []
            for l in m.node_tree.links:
                if l.from_node == n:
                    targets.append(f"{l.to_node.name}.{l.to_socket.name}")
            imgs.append({"image": n.image.name,
                         "colorspace": n.image.colorspace_settings.name,
                         "interpolation": n.interpolation, "extension": n.extension,
                         "projection": n.projection, "targets": targets})
    attrs = [n.attribute_name for n in m.node_tree.nodes
             if n.bl_idname == "ShaderNodeAttribute"]
    uvmaps = [n.uv_map for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeUVMap"]
    matmap[m.name] = {"images": imgs, "attribute_nodes": attrs, "uvmap_nodes": uvmaps}
    print(f"  {m.name:<10} attrs={attrs} uv={uvmaps}")
    for i in imgs:
        print(f"        {i['image']:<42} cs={i['colorspace']:<10} -> {i['targets']}")
with open(os.path.join(OUT, "material_images.json"), "w", encoding="utf-8") as fh:
    json.dump(matmap, fh, indent=1)

# ---------------------------------------------------------------- ground truth
print()
print("=" * 90)
print("GROUND TRUTH: evaluated geometry of original Building objects")
print("=" * 90)


def eval_stats(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, depsgraph=dg)
    n_v, n_p, n_e = len(me.vertices), len(me.polygons), len(me.edges)
    if n_v:
        cs = [v.co for v in me.vertices]
        bb = [[min(c[i] for c in cs), max(c[i] for c in cs)] for i in range(3)]
    else:
        bb = None
    mm = [m.name if m else None for m in me.materials]
    bpy.data.meshes.remove(me)
    return n_v, n_e, n_p, bb, mm


truth = {}
for o in sorted(bpy.data.objects, key=lambda o: o.name):
    if not o.name.startswith("Building"):
        continue
    ng = o.modifiers[0].node_group
    ml = ng.nodes.get("Mesh Line")
    rec = {"node_group": ng.name, "floors": {}}
    for floors in (1, 2, 3, 5, 8):
        ml.inputs[0].default_value = floors
        o.update_tag()
        bpy.context.view_layer.update()
        v, e, p, bb, mm = eval_stats(o)
        rec["floors"][floors] = {
            "verts": v, "edges": e, "polys": p,
            "bbox": [[round(x, 5) for x in ax] for ax in bb] if bb else None,
            "materials": mm}
    truth[o.name] = rec
    f3 = rec["floors"][3]
    print(f"  {o.name:<14} ng={ng.name:<5} "
          f"f1={rec['floors'][1]['verts']}v/{rec['floors'][1]['polys']}p  "
          f"f3={f3['verts']}v/{f3['polys']}p  "
          f"f8={rec['floors'][8]['verts']}v/{rec['floors'][8]['polys']}p  "
          f"mats={f3['materials']}")

with open(os.path.join(OUT, "ground_truth.json"), "w", encoding="utf-8") as fh:
    json.dump(truth, fh, indent=1)
print("\nwrote ground_truth.json")

print()
print("Building 1 @ floors=3 bbox:", truth["Building 1"]["floors"][3]["bbox"])
print("Building 2 @ floors=3 bbox:", truth["Building 2"]["floors"][3]["bbox"])
print("Building 4 @ floors=3 bbox:", truth["Building 4"]["floors"][3]["bbox"])
