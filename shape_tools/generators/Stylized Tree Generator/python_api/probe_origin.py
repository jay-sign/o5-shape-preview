"""
Find the earliest node in a group whose geometry differs between original and rebuild.

:mod:`probe_stages` compares a hand-picked list of stages.  This walks the whole
group: every node with a geometry output is probed on both sides, then a node is
called the *origin* of a difference when it differs and every node feeding it
does not.  That distinguishes "this node is wrong" from "this node inherited a
difference from upstream", which is the only distinction that matters when the
symptom appears hundreds of nodes downstream.

Usage::

    python probe_origin.py [--object NAME] [--tree NAME]
"""
from __future__ import annotations

import argparse
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from probe_stages import _active_output, _count, _geometry_output   # noqa: E402
from validate_against_source import DEFAULT_BLEND, make_visible     # noqa: E402


def probe_all(obj, tree_name: str) -> dict[str, dict]:
    tree = bpy.data.node_groups[tree_name]
    out_node = _active_output(tree)
    out_sock = out_node.inputs[0]
    original = [(l.from_node.name, l.from_socket.identifier) for l in tree.links
                if l.to_socket == out_sock]
    names = [n.name for n in tree.nodes
             if _geometry_output(n) is not None and n is not out_node]

    results: dict[str, dict] = {}
    for name in names:
        node = tree.nodes.get(name)
        src = _geometry_output(node)
        ri = tree.nodes.new("GeometryNodeRealizeInstances")
        p2v = tree.nodes.new("GeometryNodePointsToVertices")
        c2m = tree.nodes.new("GeometryNodeCurveToMesh")
        jg = tree.nodes.new("GeometryNodeJoinGeometry")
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
        for n in (ri, p2v, c2m, jg):
            tree.nodes.remove(n)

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


def geometry_parents(tree_name: str) -> dict[str, set[str]]:
    """node -> nodes feeding one of its geometry inputs."""
    tree = bpy.data.node_groups[tree_name]
    parents: dict[str, set[str]] = {n.name: set() for n in tree.nodes}
    for link in tree.links:
        if link.to_socket.type == "GEOMETRY" or link.from_socket.type == "GEOMETRY":
            parents[link.to_node.name].add(link.from_node.name)
    return parents


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--object", default="STG_presetBirch.001")
    ap.add_argument("--tree", default="Stylized Tree Generator GN")
    args = ap.parse_args([a for a in sys.argv[1:] if not a.startswith("-b")])

    bpy.ops.wm.open_mainfile(filepath=DEFAULT_BLEND)
    obj = bpy.data.objects[args.object]
    make_visible(obj)
    bpy.context.view_layer.update()
    src = probe_all(obj, args.tree)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    import stgtree
    gen = stgtree.Generator.from_preset(args.object)
    gen.build()
    bpy.context.view_layer.update()
    reb = probe_all(gen.object, args.tree)
    parents = geometry_parents(args.tree)

    diff: dict[str, tuple] = {}
    for name, a in src.items():
        b = reb.get(name)
        if b is None:
            continue
        counts = (a["v"], a["e"], a["f"]), (b["v"], b["e"], b["f"])
        if counts[0] != counts[1]:
            diff[name] = ("counts", counts)
            continue
        d = max((abs(x - y) for x, y in zip(a["co"], b["co"])), default=0.0)
        if d > 0.0:
            diff[name] = ("delta", d)

    print(f"object: {args.object}   tree: {args.tree}")
    print(f"{len(src)} geometry nodes probed, {len(diff)} differ\n")
    origins = [n for n in diff if not (parents.get(n, set()) & set(diff))]
    tree = bpy.data.node_groups[args.tree]
    for name in sorted(origins):
        node = tree.nodes[name]
        kind, payload = diff[name]
        frame = node.parent.label if node.parent else "-"
        detail = (f"max delta {payload:.3e}" if kind == "delta"
                  else f"{payload[1]} != {payload[0]}")
        print(f"  ORIGIN  {name:<32} {node.bl_idname.replace('GeometryNode',''):<26} "
              f"frame={frame!r}  {detail}")
        feeders = sorted(parents.get(name, set()))
        print(f"          fed by (all identical): {feeders}")
    if not origins:
        print("  no differences")
    return 0


if __name__ == "__main__":
    sys.exit(main())
