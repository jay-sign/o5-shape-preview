"""
Trace a node tree as pseudo-code: walk back from the output, print each node
with its resolved inputs (literal default, or <- source node.socket).
Reroutes are collapsed so the real producer shows up.
"""
import json, sys
from collections import defaultdict

IR = sys.argv[1]
TREE = sys.argv[2]
ONLY = sys.argv[3] if len(sys.argv) > 3 else None

d = json.load(open(IR, encoding="utf-8"))
ng = d["node_groups"].get(TREE) or d["materials"][TREE]["node_tree"]
nodes = {n["name"]: n for n in ng["nodes"]}

# links: (to_node, to_socket_identifier) -> [(from_node, from_socket), ...]
incoming = defaultdict(list)
_sort_id = {}
for l in ng["links"]:
    key = (l["to_node"], l.get("to_socket"))
    src = (l["from_node"], l.get("from_socket"))
    incoming[key].append(src)
    _sort_id[(key[0], key[1], src)] = l.get("multi_input_sort_id", 0)

# any-socket incoming, for reroute collapse
in_by_node = defaultdict(list)
for l in ng["links"]:
    in_by_node[l["to_node"]].append((l["from_node"], l.get("from_socket")))


def resolve_all(nname, sock):
    """All real producers driving this input, reroutes collapsed, in wire order."""
    srcs = sorted(incoming.get((nname, sock), []),
                  key=lambda s: _sort_id.get((nname, sock, s), 0))
    out = []
    for src in srcs:
        seen = set()
        cur = src
        while nodes.get(cur[0], {}).get("bl_idname") == "NodeReroute":
            if cur[0] in seen:
                break
            seen.add(cur[0])
            up = in_by_node.get(cur[0])
            if not up:
                break
            cur = up[0]
        out.append(cur)
    return out


def resolve(nname, sock):
    got = resolve_all(nname, sock)
    return got[0] if got else None


def fmt(v):
    if isinstance(v, float):
        return f"{v:.6g}"
    if isinstance(v, list):
        return "(" + ", ".join(fmt(x) for x in v) + ")"
    if isinstance(v, dict) and "__id__" in v:
        return f"{v['__id__']}[{v.get('name')!r}]"
    return repr(v)


PROPS_SKIP = {"name", "bl_idname", "location", "width", "height", "parent",
              "label", "inputs", "outputs", "color", "use_custom_color",
              "select", "mute", "hide", "warning_propagation",
              "location_absolute"}


def describe(nname, depth, visiting, out):
    if nname in visiting:
        out.append("  " * depth + f"^ {nname} (cycle)")
        return
    n = nodes[nname]
    if n["bl_idname"] == "NodeReroute":
        return
    props = {k: v for k, v in n.items()
             if k not in PROPS_SKIP and v not in (None, "", [], {})}
    ptxt = " ".join(f"{k}={fmt(v)}" for k, v in sorted(props.items()))
    lbl = f" «{n['label']}»" if n.get("label") else ""
    frame = ""
    p = n.get("parent")
    chain = []
    while p:
        chain.append(nodes[p].get("label") or p)
        p = nodes[p].get("parent")
    if chain:
        frame = "   /" + "/".join(reversed(chain))
    out.append("  " * depth +
               f"{n['bl_idname']} {nname!r}{lbl}  {ptxt}{frame}")

    for s in n.get("inputs", []):
        sid = s["identifier"]
        srcs = resolve_all(nname, sid)
        nm = s.get("name") or sid
        tag = nm if nm == sid else f"{nm}[{sid}]"
        if len(srcs) > 1:
            for i, src in enumerate(srcs):
                out.append("  " * depth +
                           f"  .{tag}[{i}] <- {src[0]!r}:{src[1]}")
        elif srcs:
            out.append("  " * depth + f"  .{tag} <- {srcs[0][0]!r}:{srcs[0][1]}")
        elif "default_value" in s:
            out.append("  " * depth + f"  .{tag} = {fmt(s['default_value'])}")


order, seen = [], set()


def walk(nname):
    if nname in seen:
        return
    seen.add(nname)
    for src in in_by_node.get(nname, []):
        walk(src[0])
    order.append(nname)


roots = [n["name"] for n in ng["nodes"]
         if n["bl_idname"] in ("NodeGroupOutput",)]
for r in roots:
    walk(r)
# include anything unreached too (dangling branches matter)
for n in ng["nodes"]:
    walk(n["name"])

out = []
for nname in order:
    if ONLY:
        n = nodes[nname]
        chain = []
        p = n.get("parent")
        while p:
            chain.append((nodes[p].get("label") or p).upper())
            p = nodes[p].get("parent")
        if ONLY.upper() not in " ".join(chain) and ONLY.upper() not in nname.upper():
            continue
    describe(nname, 0, set(), out)
print(f"### {TREE}  ({len(nodes)} nodes) — dataflow order"
      + (f", filtered to {ONLY!r}" if ONLY else ""))
print("\n".join(out))
