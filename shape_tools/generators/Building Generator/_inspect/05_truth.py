"""Ground truth via a temporarily injected Realize Instances node."""
import os, sys, json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

import bpy

BLEND = sys.argv[-1]
OUT = os.path.join(HERE, "..", "python_api", "out")
bpy.ops.wm.open_mainfile(filepath=BLEND)


def add_realize(ng):
    """Insert Realize Instances between Join Geometry and Group Output."""
    out = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
    link = next(l for l in ng.links if l.to_node == out)
    src_node, src_sock = link.from_node, link.from_socket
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


FLOORS = [1, 2, 3, 5, 8]
truth = {}
buildings = sorted((o for o in bpy.data.objects if o.name.startswith("Building")),
                   key=lambda o: int(o.name.split()[-1]))

for o in buildings:
    ng = o.modifiers[0].node_group
    add_realize(ng)
    ml = ng.nodes.get("Mesh Line")
    rec = {"node_group": ng.name, "floors": {}}
    for f in FLOORS:
        ml.inputs[0].default_value = f
        o.update_tag()
        bpy.context.view_layer.update()
        rec["floors"][f] = eval_stats(o)
    truth[o.name] = rec
    a, b, c = rec["floors"][1], rec["floors"][3], rec["floors"][8]
    print(f"  {o.name:<14} ng={ng.name:<5} f1={a['verts']:>5}v/{a['polys']:>4}p  "
          f"f3={b['verts']:>5}v/{b['polys']:>4}p  f8={c['verts']:>5}v/{c['polys']:>4}p  "
          f"mats={b['materials']} uv={b['uv_layers']} attrs={b['attributes']}")

with open(os.path.join(OUT, "ground_truth.json"), "w", encoding="utf-8") as fh:
    json.dump(truth, fh, indent=1)
print("\nwrote ground_truth.json")

for name in ("Building 1", "Building 2", "Building 4"):
    print(f"\n{name}:")
    for f in FLOORS:
        r = truth[name]["floors"][f]
        print(f"   floors={f}: {r['verts']:>5}v {r['edges']:>5}e {r['polys']:>4}p "
              f"bbox={r['bbox']}")
