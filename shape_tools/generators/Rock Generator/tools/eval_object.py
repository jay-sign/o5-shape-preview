"""Evaluate objects' modifier stacks and report geometry + attribute stats.

Usage:
    python eval_object.py <file.blend> [object name ...] [--render] [--json out.json]

This is the ground-truth harness: it fully evaluates geometry nodes through the
depsgraph and summarises the result in a way that can be diffed against a
reconstruction (counts, bbox, centroid, a position checksum, and per-attribute
min/max/mean).

Note `--render`: GeometryNodeIsViewport flips behaviour between viewport and
render depsgraph evaluation, so both modes are worth capturing.
"""

import hashlib
import json
import struct
import sys

import bpy


def attr_stats(me):
    out = {}
    for a in me.attributes:
        if a.name.startswith("."):
            continue
        vals = []
        try:
            if a.data_type in ("FLOAT",):
                vals = [d.value for d in a.data]
            elif a.data_type in ("FLOAT_VECTOR",):
                vals = [tuple(d.vector) for d in a.data]
            elif a.data_type in ("FLOAT_COLOR", "BYTE_COLOR"):
                vals = [tuple(d.color) for d in a.data]
            elif a.data_type in ("FLOAT2",):
                vals = [tuple(d.vector) for d in a.data]
            elif a.data_type in ("BOOLEAN",):
                vals = [bool(d.value) for d in a.data]
            elif a.data_type in ("INT", "INT8", "INT32_2D"):
                vals = [d.value for d in a.data]
        except Exception as exc:
            out[a.name] = {"error": str(exc)}
            continue

        d = {"domain": a.domain, "data_type": a.data_type, "count": len(vals)}
        if not vals:
            out[a.name] = d
            continue
        if isinstance(vals[0], tuple):
            ncomp = len(vals[0])
            for c in range(ncomp):
                col = [v[c] for v in vals]
                d[f"c{c}"] = {"min": round(min(col), 6),
                              "max": round(max(col), 6),
                              "mean": round(sum(col) / len(col), 6)}
        elif isinstance(vals[0], bool):
            d["true_count"] = sum(vals)
        else:
            d["min"] = round(min(vals), 6)
            d["max"] = round(max(vals), 6)
            d["mean"] = round(sum(vals) / len(vals), 6)
        out[a.name] = d
    return out


def add_realize_modifier(ob):
    """Append a Realize Instances modifier.

    Geometry-nodes *instances* are invisible to Object.to_mesh(), so any tree
    ending in Instance on Points measures as if it produced nothing. Realizing
    first is the only way to get honest counts.
    """
    ng = bpy.data.node_groups.new("TEMP_Realize", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT",
                            socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT",
                            socket_type="NodeSocketGeometry")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    rz = ng.nodes.new("GeometryNodeRealizeInstances")
    ng.links.new(gi.outputs[0], rz.inputs[0])
    ng.links.new(rz.outputs[0], go.inputs[0])
    md = ob.modifiers.new("TEMP_Realize", "NODES")
    md.node_group = ng
    return md


def geo_stats(ob, depsgraph):
    ev = ob.evaluated_get(depsgraph)
    try:
        me = ev.to_mesh()
    except Exception as exc:
        return {"error": f"to_mesh failed: {exc}"}
    if me is None:
        return {"error": "no mesh"}

    n = len(me.vertices)
    co = [tuple(v.co) for v in me.vertices]
    d = {
        "vertices": n,
        "edges": len(me.edges),
        "polygons": len(me.polygons),
        "materials": [m.name if m else None for m in me.materials],
    }
    if n:
        xs, ys, zs = zip(*co)
        d["bbox_min"] = [round(min(xs), 6), round(min(ys), 6), round(min(zs), 6)]
        d["bbox_max"] = [round(max(xs), 6), round(max(ys), 6), round(max(zs), 6)]
        d["centroid"] = [round(sum(xs) / n, 6), round(sum(ys) / n, 6),
                         round(sum(zs) / n, 6)]
        # Order-sensitive checksum: catches any positional drift.
        h = hashlib.sha256()
        for c in co:
            h.update(struct.pack("<3f", *(round(x, 5) for x in c)))
        d["pos_sha256"] = h.hexdigest()[:16]
        # Order-insensitive checksum: matches even if vertex order differs.
        h2 = hashlib.sha256()
        for c in sorted(tuple(round(x, 4) for x in p) for p in co):
            h2.update(struct.pack("<3f", *c))
        d["pos_sorted_sha256"] = h2.hexdigest()[:16]
    d["attributes"] = attr_stats(me)
    ev.to_mesh_clear()
    return d


def main():
    argv = sys.argv[1:]
    render = "--render" in argv
    realize = "--realize" in argv
    argv = [a for a in argv if a not in ("--render", "--realize")]
    out_json = None
    if "--json" in argv:
        i = argv.index("--json")
        out_json = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]

    path, names = argv[0], argv[1:]
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)

    targets = names or [o.name for o in bpy.data.objects if o.type == "MESH"]

    if render:
        for ob in bpy.data.objects:
            for md in ob.modifiers:
                md.show_viewport = md.show_render
    if realize:
        for nm in targets:
            ob = bpy.data.objects.get(nm)
            if ob is not None and ob.type == "MESH":
                add_realize_modifier(ob)

    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()

    mode = ("render" if render else "viewport") + ("+realize" if realize else "")
    result = {"source": path, "mode": mode, "objects": {}}
    for nm in targets:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            print(f"  !! no object {nm!r}")
            continue
        st = geo_stats(ob, depsgraph)
        result["objects"][nm] = st
        print(f"\n=== {nm} ({ob.type}) [{mode}] ===")
        for k, v in st.items():
            if k == "attributes":
                print("  attributes:")
                for an, av in v.items():
                    print(f"    {an}: {av}")
            else:
                print(f"  {k}: {v}")

    if out_json:
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1)
        print(f"\nwrote {out_json}")


if __name__ == "__main__":
    main()
