"""Full IR extraction: GN trees + facade meshes + materials + collections."""
import os, sys, json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy
from blendkit import ir as bkir

BLEND = sys.argv[-1]
DATA = os.path.join(HERE, "..", "python_api", "buildings", "data")
os.makedirs(DATA, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=BLEND)

gn = [t.name for t in bpy.data.node_groups if t.bl_idname == "GeometryNodeTree"]
facades = [o.name for o in bpy.data.objects
           if o.type == "MESH" and o.name.startswith("f") and o.name[1:].isdigit()]
buildings = [o.name for o in bpy.data.objects if o.name.startswith("Building")]

full = bkir.extract_blend(
    node_groups=gn,
    materials=None,                 # all 29 + Dots Stroke
    objects=facades + buildings,
    collections=None,
    include_geometry=True,
    include_images=True,
)

path = os.path.join(DATA, "buildings_ir.json")
bkir.write_ir(full, path)
print("wrote", path, os.path.getsize(path) // 1024, "KiB")
print("  node_groups:", len(full["node_groups"]))
print("  materials  :", len(full["materials"]))
print("  objects    :", len(full["objects"]))
print("  collections:", len(full["collections"]))
print("  images     :", len(full["images"]))

# sanity: facade mesh payloads
for n in ("f1", "f2", "f3"):
    m = full["objects"][n]["mesh"]
    print(f"  {n}: {m['vertex_count']}v {m['polygon_count']}p "
          f"uv_layers={list(m['uv_layers'])} mats={[x['name'] if x else None for x in m['materials']]}")
    print(f"      verts={[round(v,4) for v in m['vertices']]}")
    print(f"      loops={m['loops']} loop_totals={m['loop_totals']}")
    if m["uv_layers"]:
        k = list(m["uv_layers"])[0]
        print(f"      uv[{k}]={[round(v,4) for v in m['uv_layers'][k]]}")
    print(f"      matrix_world={full['objects'][n]['matrix_world']}")
