"""Probe multi-input socket link ordering, original vs rebuilt."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy

print("NodeLink props:", [p.identifier for p in bpy.types.NodeLink.bl_rna.properties
                          if not p.is_readonly or "sort" in p.identifier])
print("all NodeLink   :", [p.identifier for p in bpy.types.NodeLink.bl_rna.properties])
print("NodeSocket multi:", [p.identifier for p in bpy.types.NodeSocket.bl_rna.properties
                            if "multi" in p.identifier or "link" in p.identifier])

BLEND = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=BLEND)

for tname in ("b1", "b5"):
    ng = bpy.data.node_groups[tname]
    join = next(n for n in ng.nodes if n.bl_idname == "GeometryNodeJoinGeometry")
    print(f"\n--- {tname} original")
    print("  tree.links order into Join:",
          [l.from_node.name for l in ng.links if l.to_node == join])
    print("  socket.links order       :",
          [l.from_node.name for l in join.inputs[0].links])
    for l in join.inputs[0].links:
        sid = getattr(l, "multi_input_sort_id", "<none>")
        print(f"      {l.from_node.name:<22} sort_id={sid}")
