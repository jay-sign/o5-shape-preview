"""
Compare a node group stage by stage between the original .blend and the rebuild.

Node *names* survive extraction and rebuild unchanged, so the same probe script
can run on both sides and the numbers line up.  For each named node the probe
temporarily rewires the group's output to that node, evaluates the object, and
counts what came out; then it puts the graph back.

Whatever a stage produces has to be made countable first.  A mesh passes
through; points and curves do not survive ``new_from_object``, so the probe
joins three conversions of the same geometry -- the geometry itself, ``Points to
Vertices``, and ``Curve to Mesh`` -- and counts the union.  Exactly one branch
contributes for any given stage, and since both sides run the same chain the
comparison holds regardless.

Usage::

    python probe_stages.py                    # both sides, diff table
"""
from __future__ import annotations

import argparse
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from validate_against_source import DEFAULT_BLEND, make_visible   # noqa: E402

TREE = "Stylized Tree Generator GN"
OBJECT = "Stylized Tree Generator"

#: (node name, human label) in evaluation order.
STAGES: list[tuple[str, str]] = [
    ("Curve Line",                    "trunk: source line"),
    ("Resample Curve.001",            "trunk resampled (branch candidates)"),
    ("Instance on Points",            "main branches instanced"),
    ("Resample Curve",                "branches resampled (twig candidates)"),
    ("Instance on Points.001",        "secondary branches instanced"),
    ("Join Geometry.002",             "skeleton join"),
    ("Curve to Mesh",                 "trunk+branches skinned"),
    ("Instance on Points.002",        "leaf blocks on tips"),
    ("Join Geometry.001",             "leaf blocks joined"),
    ("Switch",                        "shadows switch"),
    ("Delete Geometry",               "shadows: delete noShadows faces"),
    ("Delete Geometry.002",           "hull: remove artefacts"),
    ("Distribute Points on Faces",    "cover leaf points"),
    ("Instance on Points.003",        "cover leaves instanced"),
    ("Distribute Points on Faces.002", "outer leaf points"),
    ("Instance on Points.004",        "outer leaves instanced"),
    ("Join Geometry.005",             "all leaves joined"),
    ("Switch.001",                    "display blocks switch"),
    ("Join Geometry",                 "final join"),
    ("Realize Instances",             "realized"),
]


def _geometry_output(node):
    for s in node.outputs:
        if s.type == "GEOMETRY":
            return s
    return None


def _active_output(tree):
    for n in tree.nodes:
        if n.bl_idname == "NodeGroupOutput" and n.is_active_output:
            return n
    for n in tree.nodes:
        if n.bl_idname == "NodeGroupOutput":
            return n
    return None


def _count(obj) -> dict:
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
    if me is None:
        return {"v": 0, "e": 0, "f": 0, "co": []}
    try:
        co = [0.0] * (len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        return {"v": len(me.vertices), "e": len(me.edges), "f": len(me.polygons),
                "co": co}
    finally:
        bpy.data.meshes.remove(me)


def probe(obj, tree_name: str, stages) -> dict[str, dict]:
    tree = bpy.data.node_groups[tree_name]
    out_node = _active_output(tree)
    out_sock = out_node.inputs[0]
    original = [(l.from_node.name, l.from_socket.identifier) for l in tree.links
                if l.to_socket == out_sock]

    results: dict[str, dict] = {}
    for name, _label in stages:
        node = tree.nodes.get(name)
        if node is None:
            results[name] = {"missing": True}
            continue
        src = _geometry_output(node)
        if src is None:
            results[name] = {"missing": True}
            continue

        # countable conversions of the probed geometry
        ri = tree.nodes.new("GeometryNodeRealizeInstances")
        p2v = tree.nodes.new("GeometryNodePointsToVertices")
        c2m = tree.nodes.new("GeometryNodeCurveToMesh")
        jg = tree.nodes.new("GeometryNodeJoinGeometry")
        temp = (ri, p2v, c2m, jg)
        for l in list(tree.links):
            if l.to_socket == out_sock:
                tree.links.remove(l)
        tree.links.new(src, ri.inputs[0])
        tree.links.new(ri.outputs[0], p2v.inputs[0])
        tree.links.new(ri.outputs[0], c2m.inputs[0])
        tree.links.new(ri.outputs[0], jg.inputs[0])
        tree.links.new(p2v.outputs[0], jg.inputs[0])
        tree.links.new(c2m.outputs[0], jg.inputs[0])
        tree.links.new(jg.outputs[0], out_sock)
        bpy.context.view_layer.update()
        results[name] = _count(obj)

        for n in temp:
            tree.nodes.remove(n)

    # put the graph back
    for from_name, from_id in original:
        n = tree.nodes.get(from_name)
        if n is None:
            continue
        for s in n.outputs:
            if s.identifier == from_id:
                tree.links.new(s, out_sock)
                break
    bpy.context.view_layer.update()
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--object", default=OBJECT,
                    help="object (or preset label) to probe")
    ap.add_argument("--tree", default=TREE)
    args = ap.parse_args([a for a in sys.argv[1:] if not a.startswith("-b")])

    print(f"Blender {bpy.app.version_string}\nobject: {args.object}\n")

    bpy.ops.wm.open_mainfile(filepath=DEFAULT_BLEND)
    obj = bpy.data.objects[args.object]
    make_visible(obj)
    bpy.context.view_layer.update()
    src = probe(obj, args.tree, STAGES)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    import stgtree
    gen = stgtree.Generator.from_preset(args.object)
    gen.build()
    bpy.context.view_layer.update()
    reb = probe(gen.object, args.tree, STAGES)

    print(f"{'stage':<34} {'source v/e/f':>20} {'rebuilt v/e/f':>20}   {'max delta':>10}")
    print("-" * 92)
    first_bad = None
    for name, label in STAGES:
        a, b = src.get(name, {}), reb.get(name, {})
        if a.get("missing") or b.get("missing"):
            print(f"  {label:<32} {'(no such node)':>20}")
            continue
        fmt = lambda d: f"{d['v']}/{d['e']}/{d['f']}"                 # noqa: E731
        counts_same = (a["v"], a["e"], a["f"]) == (b["v"], b["e"], b["f"])
        delta = (max((abs(x - y) for x, y in zip(a["co"], b["co"])), default=0.0)
                 if counts_same else float("nan"))
        bad = (not counts_same) or delta > 0.0
        if bad and first_bad is None:
            first_bad = label
        print(f"  {label:<32} {fmt(a):>20} {fmt(b):>20}   {delta:10.3e}"
              f"{'' if not bad else '  <--'}")
    print("-" * 92)
    print(f"first divergence: {first_bad or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
