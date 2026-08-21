"""Trace reroute chains and dead-end nodes in an IR tree.

Usage:
    python trace_reroutes.py <ir.json> <tree name>

Reroutes are pure pass-through, so a graph reads very differently once they
are collapsed. Also lists nodes whose outputs go nowhere (dead code) and
muted nodes (whose pass-through semantics are easy to misread).
"""

import json
import sys
from collections import defaultdict


def main():
    ir = json.load(open(sys.argv[1], encoding="utf-8"))
    target = sys.argv[2]
    trees = {t["name"]: t for t in ir["node_groups"]}
    for m in ir["materials"]:
        if m.get("node_tree"):
            trees["MAT:" + m["name"]] = m["node_tree"]
    tree = trees[target]

    nodes = {n["name"]: n for n in tree["nodes"]}
    src = {}          # (node, in_index) -> (from_node, from_socket_name)
    fanout = defaultdict(list)
    for lk in tree["links"]:
        src.setdefault((lk["to_node"], lk["to_index"]), []).append(
            (lk["from_node"], lk["from_socket_name"]))
        fanout[lk["from_node"]].append((lk["to_node"], lk["to_socket_name"]))

    def resolve(node, idx=0, depth=0):
        """Walk back through reroutes to the first real producer."""
        got = src.get((node, idx))
        if not got:
            return None
        fnode, fsock = got[0]
        if nodes[fnode]["bl_idname"] == "NodeReroute" and depth < 64:
            return resolve(fnode, 0, depth + 1)
        return (fnode, fsock)

    print(f"=== REROUTE CHAINS in {target!r} ===")
    for n in tree["nodes"]:
        if n["bl_idname"] != "NodeReroute":
            continue
        origin = resolve(n["name"], 0)
        dests = fanout.get(n["name"], [])
        # Only show reroutes that feed a non-reroute consumer.
        real = [(d, s) for (d, s) in dests
                if nodes[d]["bl_idname"] != "NodeReroute"]
        print(f"  {n['name']:16s} <- {origin}")
        for d, s in real:
            print(f"{'':20s} -> {d!r}.{s}")

    print(f"\n=== COLLAPSED INPUTS (reroutes resolved) ===")
    for n in tree["nodes"]:
        if n["bl_idname"] in ("NodeReroute", "NodeFrame"):
            continue
        lines = []
        for s in n["inputs"]:
            got = src.get((n["name"], s["index"]))
            if not got:
                continue
            for (fnode, fsock) in got:
                if nodes[fnode]["bl_idname"] == "NodeReroute":
                    r = resolve(fnode, 0)
                    lines.append(f"      {s['name']:22s} <= {r[0]!r}.{r[1]}"
                                 f"   (via {fnode})" if r else
                                 f"      {s['name']:22s} <= UNCONNECTED"
                                 f" (via {fnode})")
        if lines:
            print(f"  {n['bl_idname']} {n['name']!r}")
            print("\n".join(lines))

    print(f"\n=== DEAD ENDS (no consumers) ===")
    for n in tree["nodes"]:
        if n["bl_idname"] in ("NodeFrame", "NodeGroupOutput"):
            continue
        if not fanout.get(n["name"]):
            print(f"  {n['bl_idname']} {n['name']!r}")

    print(f"\n=== MUTED ===")
    for n in tree["nodes"]:
        if n.get("mute"):
            print(f"  {n['bl_idname']} {n['name']!r}")


if __name__ == "__main__":
    main()
