"""Extract the Buildings Generator GN trees and dump readable reports."""
import os, sys, json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy
from blendkit import ir as bkir
from blendkit import report as bkreport

BLEND = sys.argv[-1]
OUT = os.path.join(HERE, "..", "python_api", "out")
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=BLEND)

gn_names = [t.name for t in bpy.data.node_groups if t.bl_idname == "GeometryNodeTree"]
gn_names.sort(key=lambda n: (len(n), n))
print("GN trees:", gn_names)

# full IR for geometry node trees only (fast, no mesh payload)
full = bkir.extract_blend(node_groups=gn_names, materials=[], objects=None,
                          collections=None, include_geometry=False,
                          include_images=True)
bkir.write_ir(full, os.path.join(OUT, "ir_gn_only.json"))
print("wrote ir_gn_only.json")

# readable reports for a few representative trees
reps = ["b1", "b2", "b3", "b4", "b30"]
with open(os.path.join(OUT, "report_gn.txt"), "w", encoding="utf-8") as fh:
    for name in reps:
        if name in full["node_groups"]:
            fh.write(bkreport.format_tree(full["node_groups"][name],
                                          show_locations=True))
            fh.write("\n\n")
print("wrote report_gn.txt")

# dependency map per tree
deps = {}
for name in gn_names:
    d = bkir.tree_dependencies(bpy.data.node_groups[name])
    deps[name] = {k: sorted(v) for k, v in d.items()}
with open(os.path.join(OUT, "gn_dependencies.json"), "w", encoding="utf-8") as fh:
    json.dump(deps, fh, indent=1)
print("wrote gn_dependencies.json")

# node type histogram across all building trees
import collections
hist = collections.Counter()
for name in gn_names:
    for n in full["node_groups"][name]["nodes"]:
        hist[n["bl_idname"]] += 1
print("\nNODE TYPE HISTOGRAM (all %d trees):" % len(gn_names))
for k, v in hist.most_common():
    print(f"  {k:<40} {v}")

# collection contents
print("\nCOLLECTIONS:")
for name, c in sorted(full["collections"].items()):
    print(f"  {name:<12} objects={c['objects']}")
