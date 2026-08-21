"""Structural map of a node tree: frames (author's own sections) + dataflow spine."""
import json, sys
from collections import defaultdict

IR = sys.argv[1]
TREE = sys.argv[2]
d = json.load(open(IR, encoding="utf-8"))
ng = d["node_groups"].get(TREE) or d["materials"][TREE]["node_tree"]
nodes = {n["name"]: n for n in ng["nodes"]}

# ---- frame membership ----
kids = defaultdict(list)
for n in ng["nodes"]:
    kids[n.get("parent")].append(n["name"])

frames = [n for n in ng["nodes"] if n["bl_idname"] == "NodeFrame"]
print(f"### {TREE}: {len(frames)} frames, {len(nodes)} nodes, {len(ng['links'])} links\n")


def show(fname, depth=0):
    f = nodes[fname]
    pad = "  " * depth
    label = f.get("label") or "(unlabelled)"
    members = kids.get(fname, [])
    inner_frames = [m for m in members if nodes[m]["bl_idname"] == "NodeFrame"]
    plain = [m for m in members if nodes[m]["bl_idname"] != "NodeFrame"]
    print(f"{pad}[FRAME] {label!r}  ({len(members)} children)")
    for m in inner_frames:
        show(m, depth + 1)
    for m in sorted(plain, key=lambda x: nodes[x].get("location", [0, 0])[0]):
        nn = nodes[m]
        if nn["bl_idname"] == "NodeReroute":
            continue
        lbl = f"  label={nn['label']!r}" if nn.get("label") else ""
        print(f"{pad}    {nn['bl_idname']:36s} {m!r}{lbl}")


for f in frames:
    if not f.get("parent"):
        show(f["name"])

orphans = [m for m in kids.get(None, [])
           if nodes[m]["bl_idname"] not in ("NodeFrame", "NodeReroute")]
print(f"\n[NO FRAME] {len(orphans)} nodes")
for m in sorted(orphans, key=lambda x: nodes[x].get("location", [0, 0])[0]):
    nn = nodes[m]
    lbl = f"  label={nn['label']!r}" if nn.get("label") else ""
    print(f"    {nn['bl_idname']:36s} {m!r}{lbl}")
