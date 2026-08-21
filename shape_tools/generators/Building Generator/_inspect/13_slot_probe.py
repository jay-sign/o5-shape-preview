"""Which geometry occupies the mystery empty material slot in the original?"""
import os, sys, collections
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
BLEND = os.path.join(HERE, "..", "buildings_generator", "assets",
                     "Buildings Generator.blend")
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(BLEND))


def add_realize(ng):
    if ng.nodes.get("__rz"):
        return
    out = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
    link = next(l for l in ng.links if l.to_node == out)
    src_sock = link.from_socket
    ng.links.remove(link)
    rz = ng.nodes.new("GeometryNodeRealizeInstances")
    rz.name = "__rz"
    ng.links.new(src_sock, rz.inputs[0])
    ng.links.new(rz.outputs[0], out.inputs[0])


for oname in ("Building 1", "Building 5", "Building 7"):
    obj = bpy.data.objects[oname]
    mod = next(m for m in obj.modifiers if m.type == "NODES")
    ng = mod.node_group
    add_realize(ng)
    ng.nodes["Mesh Line"].inputs["Count"].default_value = 2

    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
    mats = [m.name if m else None for m in me.materials]
    per = collections.Counter(p.material_index for p in me.polygons)
    print(f"\n{oname}  graph={ng.name}")
    print(f"  object.material_slots = "
          f"{[s.material.name if s.material else None for s in obj.material_slots]}")
    print(f"  evaluated materials   = {mats}")
    for idx in sorted(per):
        nm = mats[idx] if idx < len(mats) else "<out of range>"
        vs = [me.vertices[v].co for p in me.polygons if p.material_index == idx
              for v in p.vertices]
        bb = [(round(min(v[i] for v in vs), 3), round(max(v[i] for v in vs), 3))
              for i in range(3)]
        print(f"    slot {idx} ({nm!r:>12}): {per[idx]:3d} polys  bbox {bb}")

    for n in ng.nodes:
        if n.bl_idname == "GeometryNodeSetMaterial":
            m = n.inputs["Material"].default_value
            print(f"  Set Material {n.name!r} -> {m.name if m else None}")
    bpy.data.meshes.remove(me)
