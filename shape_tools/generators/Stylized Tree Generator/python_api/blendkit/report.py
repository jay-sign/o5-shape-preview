"""Pretty-print a blendkit IR node tree as readable pseudo-code for analysis."""

from __future__ import annotations

_SKIP_ALWAYS = {"is_active_output"}


def _fmt(value, maxlen: int = 72) -> str:
    if isinstance(value, dict) and "__id__" in value:
        return f"<{value['type']}:{value['name']}>"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, list):
        if value and all(isinstance(v, float) for v in value):
            return "(" + ", ".join(f"{v:g}" for v in value) + ")"
        text = repr(value)
        return text if len(text) <= maxlen else text[:maxlen] + "...]"
    text = repr(value)
    return text if len(text) <= maxlen else text[:maxlen] + "..."


def format_tree(tree: dict, *, show_locations: bool = False,
                show_unlinked_defaults: bool = True) -> str:
    """Render one IR tree dict into an indented text report."""
    out: list[str] = []
    add = out.append

    add("=" * 78)
    add(f"TREE {tree['name']!r}   ({tree['bl_idname']})")
    add(f"  nodes={len(tree['nodes'])}  links={len(tree['links'])}")
    add("=" * 78)

    iface = tree.get("interface") or []
    if iface:
        add("INTERFACE:")
        for item in iface:
            if item.get("item_type") == "PANEL":
                add(f"  [panel] {item['name']!r}")
                continue
            bits = [f"{item['in_out']:<6}", f"{item['name']!r:<26}",
                    item.get("socket_type", "?")]
            if item.get("default_value") is not None:
                bits.append(f"default={_fmt(item['default_value'])}")
            if item.get("min_value") is not None:
                bits.append(f"min={_fmt(item['min_value'])}")
            if item.get("max_value") is not None:
                bits.append(f"max={_fmt(item['max_value'])}")
            bits.append(f"id={item.get('identifier')}")
            add("  " + "  ".join(str(b) for b in bits))
        add("")

    # index links by target so each node can show where its inputs come from
    incoming: dict[str, list[dict]] = {}
    for link in tree["links"]:
        incoming.setdefault(link["to_node"], []).append(link)
    outgoing: dict[str, list[dict]] = {}
    for link in tree["links"]:
        outgoing.setdefault(link["from_node"], []).append(link)

    add("NODES:")
    for node in tree["nodes"]:
        header = f"  {node['name']!r}  [{node['bl_idname']}]"
        if node["label"]:
            header += f"  label={node['label']!r}"
        if node["mute"]:
            header += "  MUTED"
        if node["parent"]:
            header += f"  frame={node['parent']!r}"
        if show_locations:
            header += f"  at=({node['location'][0]:.0f},{node['location'][1]:.0f})"
        add(header)

        props = {k: v for k, v in node["properties"].items() if k not in _SKIP_ALWAYS}
        if props:
            add("      props: " + ", ".join(f"{k}={_fmt(v)}" for k, v in props.items()))

        for key, value in node.get("data", {}).items():
            if key == "color_ramp":
                stops = ", ".join(
                    f"{e['position']:g}->{_fmt(e['color'])}" for e in value["elements"])
                add(f"      color_ramp[{value['interpolation']}]: {stops}")
            elif key == "curve_mapping":
                for ci, curve in enumerate(value["curves"]):
                    pts = ", ".join(f"({p['location'][0]:g},{p['location'][1]:g})"
                                    for p in curve)
                    add(f"      curve[{ci}]: {pts}")
            else:
                add(f"      {key}: {_fmt(value)}")

        node_in = {l["to_index"]: l for l in incoming.get(node["name"], [])}
        multi: dict[int, list[dict]] = {}
        for l in incoming.get(node["name"], []):
            multi.setdefault(l["to_index"], []).append(l)

        for sock in node["inputs"]:
            idx = sock["index"]
            links = multi.get(idx, [])
            if links:
                for l in links:
                    add(f"      in[{idx}] {sock['name']!r:<22} <- "
                        f"{l['from_node']!r}.{l['from_socket']}")
            elif show_unlinked_defaults and sock["default_value"] is not None:
                if not sock["enabled"]:
                    continue
                add(f"      in[{idx}] {sock['name']!r:<22} =  "
                    f"{_fmt(sock['default_value'])}")

        for sock in node["outputs"]:
            targets = [l for l in outgoing.get(node["name"], [])
                       if l["from_index"] == sock["index"]]
            for l in targets:
                add(f"      out[{sock['index']}] {sock['name']!r:<21} -> "
                    f"{l['to_node']!r}.{l['to_socket']}")
    return "\n".join(out)


def format_ir_summary(ir: dict) -> str:
    """One-screen overview of an IR file."""
    out = [f"IR {ir.get('format')}  source blender {tuple(ir.get('source_version', []))}"]
    for kind in ("node_groups", "materials", "objects", "collections", "images"):
        entries = ir.get(kind) or {}
        out.append(f"  {kind:<14} {len(entries)}")
    return "\n".join(out)
