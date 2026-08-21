"""Diagnose the Rock_GN input-mesh difference between .blend and rebuild.

The evaluated rock differs from the source in 434 of 24578 vertices even though
counts, bbox and every node-tree structure match. The tree itself is proven
correct (the scatter path runs it 32x and matches bit-for-bit), so the
divergence has to come from the *input* object: its mesh, its attributes, or its
modifier stack. This dumps both sides in full and diffs them.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "python_api")))

import bpy  # noqa: E402

BLEND = os.path.abspath(os.path.join(HERE, "..", "blender", "Rock_GN.blend"))


def probe(ob):
    """Everything about an input mesh object that could steer evaluation."""
    me = ob.data
    return {
        "object": {
            "location": [round(v, 6) for v in ob.location],
            "rotation_euler": [round(v, 6) for v in ob.rotation_euler],
            "scale": [round(v, 6) for v in ob.scale],
            "matrix_world": [round(v, 6) for row in ob.matrix_world for v in row],
        },
        "counts": {"verts": len(me.vertices), "edges": len(me.edges),
                   "loops": len(me.loops), "polys": len(me.polygons)},
        "verts": [[round(c, 6) for c in v.co] for v in me.vertices],
        "edges": [list(e.vertices) for e in me.edges],
        "edge_flags": [[e.use_edge_sharp, e.use_seam, round(e.crease_value, 4)
                        if hasattr(e, "crease_value") else 0.0]
                       for e in me.edges],
        "polys": [[list(p.vertices), p.use_smooth, p.material_index]
                  for p in me.polygons],
        "loop_verts": [l.vertex_index for l in me.loops],
        "uv_layers": {uv.name: [[round(c, 6) for c in d.vector] for d in uv.uv]
                      for uv in me.uv_layers},
        "attributes": sorted(
            f"{a.name}:{a.domain}:{a.data_type}" for a in me.attributes),
        "vertex_groups": [vg.name for vg in ob.vertex_groups],
        "materials": [ms.material.name if ms.material else None
                      for ms in ob.material_slots],
        "shade_smooth_default": getattr(me, "use_auto_smooth", None),
        "modifiers": [{
            "name": m.name, "type": m.type,
            "show_viewport": m.show_viewport, "show_render": m.show_render,
            "group": getattr(getattr(m, "node_group", None), "name", None),
            "keys": {k: (list(m[k]) if hasattr(m[k], "__len__")
                         and not isinstance(m[k], str) else m[k])
                     for k in m.keys()} if m.type == "NODES" else {},
        } for m in ob.modifiers],
    }


def main():
    bpy.ops.wm.open_mainfile(filepath=BLEND, load_ui=False)
    src = probe(bpy.data.objects["Rock_GN"])

    from rock_generator import api
    bpy.ops.wm.read_homefile(use_empty=True)
    api.ensure_library()
    got = probe(api.create_rock())

    out = {}
    for key in src:
        if src[key] != got[key]:
            out[key] = {"blend": src[key], "rebuild": got[key]}

    print("=" * 78)
    print("INPUT MESH DIFF: Rock_GN")
    print("=" * 78)
    if not out:
        print("identical")
    for key, pair in out.items():
        print(f"\n--- {key}")
        a, b = pair["blend"], pair["rebuild"]
        if key == "edges":
            print(f"  blend  : {a}")
            print(f"  rebuild: {b}")
            print(f"  same set: {sorted(map(sorted, a)) == sorted(map(sorted, b))}")
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                if x != y:
                    print(f"  [{i}] {x}  !=  {y}")
        else:
            print(f"  blend  : {json.dumps(a)[:900]}")
            print(f"  rebuild: {json.dumps(b)[:900]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
