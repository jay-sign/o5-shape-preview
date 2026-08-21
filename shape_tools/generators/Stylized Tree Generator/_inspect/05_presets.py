"""
Map every preset object's raw modifier overrides onto readable parameter names,
using the node group's own interface.  This is what becomes the preset table.
"""
import json, sys
from collections import OrderedDict

IR = sys.argv[1]
d = json.load(open(IR, encoding="utf-8"))


def interface_of(tree_name):
    """identifier -> (name, socket_type, default) for one node group, in order."""
    ng = d["node_groups"][tree_name]
    out = OrderedDict()
    for it in ng.get("interface", []):
        if it.get("item_type") == "PANEL":
            continue
        if it.get("in_out") != "INPUT":
            continue
        out[it["identifier"]] = (it.get("name"), it.get("socket_type"),
                                 it.get("default_value"))
    return out


def fmt(v):
    if isinstance(v, dict) and "__id__" in v:
        return f"<{v['__id__']}:{v.get('name')}>"
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, list):
        return [round(x, 6) if isinstance(x, float) else x for x in v]
    return v


rows = []
for oname, o in sorted(d["objects"].items()):
    for m in o.get("modifiers", []):
        if m.get("type") != "NODES":
            continue
        tree = (m.get("properties", {}).get("node_group") or {}).get("name")
        if not tree:
            continue
        iface = interface_of(tree) if tree in d["node_groups"] else {}
        ov = m.get("node_group_overrides", {}) or {}
        params = OrderedDict()
        for ident, (nm, stype, dflt) in iface.items():
            if ident not in ov:
                continue
            params[nm or ident] = fmt(ov[ident])
        # anything set that the interface does not explain
        unknown = {k: fmt(v) for k, v in ov.items()
                   if k not in iface and not k.endswith(("_use_attribute",
                                                          "_attribute_name"))}
        rows.append({
            "object": oname, "modifier": m.get("name"), "tree": tree,
            "base_mesh": (o.get("data") or {}).get("name")
                         if isinstance(o.get("data"), dict) else o.get("data"),
            "matrix_world": fmt(o.get("matrix_world")) if o.get("matrix_world") else None,
            "location": fmt(o.get("location")), "scale": fmt(o.get("scale")),
            "rotation_euler": fmt(o.get("rotation_euler")),
            "params": params, "unexplained": unknown,
        })

for r in rows:
    print("=" * 78)
    print(f"{r['object']}   [{r['tree']}]  modifier={r['modifier']!r}")
    print(f"  base mesh: {r['base_mesh']}   loc={r['location']} "
          f"rot={r['rotation_euler']} scale={r['scale']}")
    for k, v in r["params"].items():
        print(f"    {k:24s} = {v}")
    if r["unexplained"]:
        print(f"    !! not in interface: {r['unexplained']}")

with open(sys.argv[2], "w", encoding="utf-8") as fh:
    json.dump(rows, fh, indent=1)
print(f"\nwrote {sys.argv[2]}  ({len(rows)} modifier configs)")
