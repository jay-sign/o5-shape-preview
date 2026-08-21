"""
Section-aware parameter map.

The file predates Blender's interface panels, so the author marked sections with
unnamed String sockets whose default_value is the section title ('TRUNK',
'BRANCHES', ...).  Walking the interface in order and switching section on each
of those recovers unique, readable keys -- necessary because 9 parameter names
are reused across sections ('Width' is both trunk and branch width).
"""
import json, re, sys
from collections import OrderedDict

IR = sys.argv[1]
d = json.load(open(IR, encoding="utf-8"))

SECTION_TYPES = {"NodeSocketString"}


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return re.sub(r"_+", "_", s)


def sections_of(tree_name):
    """
    -> OrderedDict identifier -> dict(section, name, key, socket_type,
                                      default, min, max, description)
    Section-header string sockets are reported with section=None, is_header=True.
    """
    ng = d["node_groups"][tree_name]
    out, current = OrderedDict(), "global"
    for it in ng.get("interface", []):
        if it.get("item_type") == "PANEL" or it.get("in_out") != "INPUT":
            continue
        st = it.get("socket_type")
        nm = it.get("name") or ""
        if st in SECTION_TYPES and not nm:
            current = slug(it.get("default_value"))
            out[it["identifier"]] = {"is_header": True, "section": None,
                                     "name": it.get("default_value"),
                                     "key": None, "socket_type": st}
            continue
        if st == "NodeSocketGeometry":
            continue
        out[it["identifier"]] = {
            "is_header": False, "section": current, "name": nm,
            "key": f"{current}.{slug(nm)}" if current != "global" else slug(nm),
            "socket_type": st, "default": it.get("default_value"),
            "min": it.get("min_value"), "max": it.get("max_value"),
            "subtype": it.get("subtype"),
            "description": it.get("description") or "",
        }
    return out


def fmt(v):
    if isinstance(v, dict) and "__id__" in v:
        return f"<{v['__id__']}:{v.get('name')}>"
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, list):
        return [round(x, 6) if isinstance(x, float) else x for x in v]
    return v


TREES = ["Stylized Tree Generator GN", "Stylized Tree Block GN", "Scatter STG",
         "Add Wind Leaves"]
schema = {}
for t in TREES:
    if t not in d["node_groups"]:
        continue
    schema[t] = sections_of(t)
    print("=" * 78)
    print(t)
    print("=" * 78)
    dupes = {}
    for ident, info in schema[t].items():
        if info["is_header"]:
            print(f"  --- section {info['name']!r}")
            continue
        dupes.setdefault(info["name"], []).append(ident)
        rng = ""
        if info["min"] is not None or info["max"] is not None:
            lo = info["min"]
            hi = info["max"]
            def s(x):
                if x is None:
                    return "-"
                if isinstance(x, float) and abs(x) > 1e30:
                    return "inf" if x > 0 else "-inf"
                return f"{x:g}" if isinstance(x, (int, float)) else str(x)
            rng = f"  [{s(lo)} .. {s(hi)}]"
        print(f"    {ident:11s} {info['key']:34s} {info['socket_type'][12:]:9s}"
              f" default={fmt(info['default'])}{rng}")
    collide = {k: v for k, v in dupes.items() if len(v) > 1}
    if collide:
        print(f"  NOTE names reused across sections: "
              + ", ".join(f"{k!r}x{len(v)}" for k, v in collide.items()))

# ---- presets, now with unambiguous keys ----
presets = {}
for oname, o in sorted(d["objects"].items()):
    for m in o.get("modifiers", []):
        if m.get("type") != "NODES":
            continue
        tree = (m.get("properties", {}).get("node_group") or {}).get("name")
        if tree not in schema:
            continue
        iface = schema[tree]
        ov = m.get("node_group_overrides", {}) or {}
        params, defaults_used = OrderedDict(), []
        for ident, info in iface.items():
            if info["is_header"]:
                continue
            if ident in ov:
                params[info["key"]] = fmt(ov[ident])
            else:
                defaults_used.append(info["key"])
        presets[oname] = {
            "tree": tree, "modifier": m.get("name"),
            "base_mesh": (o.get("data") or {}).get("name")
                         if isinstance(o.get("data"), dict) else o.get("data"),
            "location": fmt(o.get("location")),
            "rotation_euler": fmt(o.get("rotation_euler")),
            "scale": fmt(o.get("scale")),
            "params": params, "left_at_default": defaults_used,
        }

print("\n\n" + "=" * 78)
print("PRESETS (unambiguous keys; only overridden values shown)")
print("=" * 78)
for name, p in presets.items():
    print(f"\n--- {name}   [{p['tree']}]  base={p['base_mesh']}")
    print(f"    loc={p['location']} scale={p['scale']}")
    for k, v in p["params"].items():
        print(f"      {k:34s} = {v}")
    if p["left_at_default"]:
        print(f"      (default) {', '.join(p['left_at_default'])}")

out = {"schema": {t: {i: v for i, v in s.items()} for t, s in schema.items()},
       "presets": presets}
with open(sys.argv[2], "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1)
print(f"\nwrote {sys.argv[2]}")
