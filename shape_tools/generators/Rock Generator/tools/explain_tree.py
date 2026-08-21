"""Render a node tree from the JSON IR as human-readable dataflow.

Usage:
    python explain_tree.py <ir.json> <tree name> [--full]

Prints the group interface, then every node in topological order with its
non-default settings and where each input comes from. This is the view that
makes a 60-node procedural graph actually legible.
"""

import json
import sys
from collections import defaultdict

# Values that are almost always noise in a dump.
BORING = {
    "location", "width", "height", "select", "show_options", "show_preview",
    "show_texture", "use_custom_color", "color", "label", "hide", "mute",
    "warning_propagation", "structure_type",
}


def fmt(v, prec=4):
    if isinstance(v, float):
        return f"{round(v, prec):g}"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, list):
        return "(" + ", ".join(fmt(x, prec) for x in v) + ")"
    if isinstance(v, dict) and "__ref__" in v:
        return f"<{v['__ref__']} {v['name']!r}>"
    if isinstance(v, str):
        return repr(v)
    return str(v)


def topo_order(nodes, links):
    """Kahn's algorithm; leaves cycles (zones) at the end in original order."""
    name_of = [n["name"] for n in nodes]
    indeg = {n: 0 for n in name_of}
    succ = defaultdict(list)
    seen = set()
    for lk in links:
        key = (lk["from_node"], lk["to_node"])
        if key in seen or lk["from_node"] == lk["to_node"]:
            continue
        seen.add(key)
        succ[lk["from_node"]].append(lk["to_node"])
        indeg[lk["to_node"]] += 1
    queue = [n for n in name_of if indeg[n] == 0]
    out = []
    while queue:
        cur = queue.pop(0)
        out.append(cur)
        for nxt in succ[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    out += [n for n in name_of if n not in set(out)]
    return out


def main():
    ir = json.load(open(sys.argv[1], encoding="utf-8"))
    target = sys.argv[2]
    full = "--full" in sys.argv

    trees = {t["name"]: t for t in ir["node_groups"]}
    for m in ir["materials"]:
        if m.get("node_tree"):
            trees["MAT:" + m["name"]] = m["node_tree"]
    for w in ir["worlds"]:
        if w.get("node_tree"):
            trees["WORLD:" + w["name"]] = w["node_tree"]

    if target not in trees:
        print(f"no such tree: {target}")
        print("available:", ", ".join(sorted(trees)))
        return
    tree = trees[target]

    print("=" * 78)
    print(f"TREE {tree['name']!r}  [{tree['bl_idname']}]  "
          f"nodes={len(tree['nodes'])} links={len(tree['links'])}")
    print("=" * 78)

    if tree.get("interface"):
        print("\n--- INTERFACE ---")
        for it in tree["interface"]:
            if it["item_type"] == "PANEL":
                print(f"  PANEL {it['name']!r} closed={it['default_closed']}")
                continue
            bits = [f"{it['in_out']:6s}", f"[{it['socket_type']}]",
                    f"{it['name']!r}", f"id={it['identifier']}"]
            for k in ("default_value", "min_value", "max_value", "subtype"):
                if it.get(k) is not None:
                    bits.append(f"{k}={fmt(it[k])}")
            if it.get("parent"):
                bits.append(f"panel={it['parent']!r}")
            if it.get("hide_in_modifier"):
                bits.append("hide_in_modifier")
            print("  " + " ".join(bits))

    nodes = {n["name"]: n for n in tree["nodes"]}
    # incoming[(node, input index)] -> list of (from_node, from_socket_name)
    incoming = defaultdict(list)
    for lk in tree["links"]:
        incoming[(lk["to_node"], lk["to_index"])].append(
            (lk["from_node"], lk["from_socket_name"], lk["from_index"],
             lk["is_muted"]))
    outgoing = defaultdict(list)
    for lk in tree["links"]:
        outgoing[lk["from_node"]].append(
            (lk["from_socket_name"], lk["to_node"], lk["to_socket_name"]))

    order = topo_order(tree["nodes"], tree["links"])
    frames = {n["name"]: n for n in tree["nodes"]
              if n["bl_idname"] == "NodeFrame"}

    print("\n--- DATAFLOW (topological) ---")
    for idx, nm in enumerate(order):
        n = nodes[nm]
        if n["bl_idname"] == "NodeFrame" and not full:
            continue
        if n["bl_idname"] == "NodeReroute" and not full:
            continue

        head = f"\n[{idx:3d}] {n['bl_idname']}  {nm!r}"
        if n.get("label"):
            head += f"  label={n['label']!r}"
        if n.get("parent"):
            fr = frames.get(n["parent"])
            flabel = (fr.get("label") or fr["name"]) if fr else n["parent"]
            head += f"  frame={flabel!r}"
        if n.get("mute"):
            head += "  [MUTED]"
        print(head)

        if n.get("node_group"):
            print(f"        group -> {n['node_group']!r}")

        props = {k: v for k, v in n.get("props", {}).items()
                 if k not in BORING}
        if props:
            print("        props: " + ", ".join(
                f"{k}={fmt(v)}" for k, v in sorted(props.items())))

        if n.get("color_ramp"):
            cr = n["color_ramp"]
            els = ", ".join(f"{fmt(e['position'])}:{fmt(e['color'], 3)}"
                            for e in cr["elements"])
            print(f"        ramp[{cr['interpolation']}/{cr['color_mode']}]: {els}")

        if n.get("curve_mapping"):
            cm = n["curve_mapping"]
            for ci, cv in enumerate(cm["curves"]):
                pts = ", ".join(
                    f"({fmt(p['location'][0])},{fmt(p['location'][1])}"
                    f":{p['handle_type'][:4]})" for p in cv["points"])
                print(f"        curve[{ci}]: {pts}")

        if n.get("zone_items"):
            for attr, items in n["zone_items"].items():
                for it in items:
                    print(f"        {attr}: {it}")

        for s in n["inputs"]:
            src = incoming.get((nm, s["index"]))
            if src:
                for (fnode, fsock, fidx, muted) in src:
                    tag = " [muted link]" if muted else ""
                    print(f"        in  {s['index']}:{s['name']:22s} <- "
                          f"{fnode!r}.{fsock}{tag}")
            elif "default_value" in s and s["default_value"] is not None:
                if not s["enabled"] and not full:
                    continue
                print(f"        in  {s['index']}:{s['name']:22s} =  "
                      f"{fmt(s['default_value'])}")

        outs = outgoing.get(nm, [])
        if outs:
            grouped = defaultdict(list)
            for (fs, tn, ts) in outs:
                grouped[fs].append(f"{tn!r}.{ts}")
            for fs, dests in grouped.items():
                print(f"        out {fs:24s} -> {', '.join(dests)}")


if __name__ == "__main__":
    main()
