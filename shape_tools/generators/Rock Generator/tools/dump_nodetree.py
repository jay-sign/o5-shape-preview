"""Dump Blender node trees (and the objects that use them) to a JSON IR.

Usage:
    python dump_nodetree.py <file.blend> <out.json>

The IR is deliberately codegen-friendly and version-tolerant:

  * Nodes are keyed by their .name (unique within a tree) and record every
    node-type-specific RNA property, not a hand-maintained whitelist. That is
    what makes this work on node types the author never saw.
  * Links reference sockets by *index* as well as identifier/name, because many
    nodes have several identically-named sockets (Math has three "Value" inputs)
    and names alone cannot round-trip.
  * Embedded sub-data that lives off-RNA-tree (color ramps, curve mappings,
    zone pairings, group interfaces) gets explicit handling.

Read-only: never writes to the .blend.
"""

import json
import sys

import bpy

# Properties defined on the Node/NodeSocket base classes. We capture these
# separately (or ignore them), so node-specific property discovery can just
# subtract this set and keep working for node types added in future releases.
NODE_BASE_SKIP = {
    "bl_description", "bl_height_default", "bl_height_max", "bl_height_min",
    "bl_icon", "bl_idname", "bl_label", "bl_static_type", "bl_width_default",
    "bl_width_max", "bl_width_min", "color", "dimensions", "height",
    "inputs", "internal_links", "label", "location", "location_absolute",
    "name", "outputs", "parent", "rna_type", "select", "show_options",
    "show_preview", "show_texture", "type", "use_custom_color", "width",
    "width_hidden", "warning_propagation",
}

SOCKET_BASE_SKIP = {
    "bl_idname", "bl_label", "bl_subtype_label", "description", "display_shape",
    "enabled", "hide", "hide_value", "identifier", "is_linked", "is_output",
    "is_multi_input", "is_unavailable", "label", "link_limit", "name", "node",
    "rna_type", "show_expanded", "type", "links", "is_icon_visible",
    "is_inactive", "pin_gizmo", "default_input",
}


def rna_value(owner, prop):
    """Read one RNA property into a JSON-safe value, or None if unreadable."""
    try:
        val = getattr(owner, prop.identifier)
    except Exception:
        return None

    if prop.type == "POINTER":
        if val is None:
            return None
        # Record datablock references by name+type so codegen can re-link them.
        if hasattr(val, "name") and hasattr(val, "bl_rna"):
            return {"__ref__": val.bl_rna.identifier, "name": val.name}
        return None
    if prop.type == "COLLECTION":
        return None  # handled explicitly where it matters
    if getattr(prop, "is_array", False):
        try:
            return [rna_scalar(v) for v in val]
        except Exception:
            return None
    return rna_scalar(val)


def rna_scalar(val):
    if isinstance(val, (bool, int, float, str)) or val is None:
        return val
    if hasattr(val, "__len__") and not isinstance(val, (str, bytes)):
        try:
            return [rna_scalar(v) for v in val]
        except Exception:
            return None
    if hasattr(val, "name"):
        return {"__ref__": type(val).__name__, "name": val.name}
    return None


def dump_props(owner, skip):
    """Every writable, non-default-skipped RNA property of `owner`."""
    out = {}
    for prop in owner.bl_rna.properties:
        pid = prop.identifier
        if pid in skip or prop.is_readonly:
            continue
        v = rna_value(owner, prop)
        if v is not None:
            out[pid] = v
    return out


# Collections that are the node's sockets/links rather than a declared item
# list. Everything else that is a COLLECTION on a node is treated as an item
# list, which is what makes this work for node types added after this was
# written.
_SOCKET_COLLECTIONS = {"inputs", "outputs", "internal_links"}

# Fields worth recording even when RNA marks them read-only: they are
# constructor arguments for the item, not post-hoc settable properties.
_ITEM_CTOR_FIELDS = ("name", "socket_type", "data_type")


def dump_item_collections(node):
    """Discover and dump every declared item list on a node.

    Zones (Repeat/Simulation/ForEach), Index Switch, Menu Switch, Bake,
    Capture Attribute, Viewer and File Output all define their variable
    sockets through a collection of *items* rather than through the socket
    list itself. Rebuilding a node without replaying that collection leaves
    it with the wrong sockets, so links into it cannot be made.

    Discovery is by RNA introspection rather than a hardcoded list of
    attribute names, so node types this code has never seen still round-trip.
    """
    out = {}
    for prop in node.bl_rna.properties:
        pid = prop.identifier
        if prop.type != "COLLECTION" or pid in _SOCKET_COLLECTIONS:
            continue
        coll = getattr(node, pid, None)
        if coll is None or not hasattr(coll, "__len__") or not len(coll):
            continue
        items = []
        for it in coll:
            d = {}
            for field in _ITEM_CTOR_FIELDS:
                if hasattr(it, field):
                    d[field] = rna_scalar(getattr(it, field))
            d.update(dump_props(it, set(_ITEM_CTOR_FIELDS) | {"rna_type"}))
            items.append({k: v for k, v in d.items() if v is not None})
        if items:
            out[pid] = items
    return out


def dump_socket(sock, index):
    d = {
        "index": index,
        "identifier": sock.identifier,
        "name": sock.name,
        "bl_idname": sock.bl_idname,
        "type": sock.type,
        "enabled": sock.enabled,
        "hide": sock.hide,
        "hide_value": sock.hide_value,
        "is_multi_input": getattr(sock, "is_multi_input", False),
    }
    if hasattr(sock, "default_value"):
        d["default_value"] = rna_scalar(sock.default_value)
    extra = dump_props(sock, SOCKET_BASE_SKIP | {"default_value"})
    if extra:
        d["props"] = extra
    return d


def dump_color_ramp(ramp):
    return {
        "color_mode": ramp.color_mode,
        "interpolation": ramp.interpolation,
        "hue_interpolation": ramp.hue_interpolation,
        "elements": [
            {"position": e.position, "color": list(e.color), "alpha": e.alpha}
            for e in ramp.elements
        ],
    }


def dump_curve_mapping(mapping):
    d = {
        "extend": mapping.extend,
        "tone": getattr(mapping, "tone", None),
        "black_level": list(getattr(mapping, "black_level", [])) or None,
        "white_level": list(getattr(mapping, "white_level", [])) or None,
        "clip_min_x": mapping.clip_min_x, "clip_min_y": mapping.clip_min_y,
        "clip_max_x": mapping.clip_max_x, "clip_max_y": mapping.clip_max_y,
        "use_clip": mapping.use_clip,
        "curves": [],
    }
    for curve in mapping.curves:
        d["curves"].append({
            "extend": getattr(curve, "extend", None),
            "points": [
                {"location": list(p.location), "handle_type": p.handle_type}
                for p in curve.points
            ],
        })
    return d


def dump_node(node):
    d = {
        "name": node.name,
        "bl_idname": node.bl_idname,
        "label": node.label,
        "location": list(node.location),
        "width": node.width,
        "height": node.height,
        "hide": node.hide,
        "mute": node.mute,
        "parent": node.parent.name if node.parent else None,
        "use_custom_color": node.use_custom_color,
        "color": list(node.color),
        "props": dump_props(node, NODE_BASE_SKIP),
        "inputs": [dump_socket(s, i) for i, s in enumerate(node.inputs)],
        "outputs": [dump_socket(s, i) for i, s in enumerate(node.outputs)],
    }

    # Referenced node group. Group *nodes* expose this as `node_tree`
    # (`node_group` is the modifier's attribute, not the node's).
    ng = getattr(node, "node_tree", None)
    if ng is not None and hasattr(ng, "name"):
        d["node_group"] = ng.name

    # Embedded, non-RNA-discoverable sub-data.
    if hasattr(node, "color_ramp") and node.color_ramp:
        d["color_ramp"] = dump_color_ramp(node.color_ramp)
    if hasattr(node, "mapping") and node.mapping is not None \
            and hasattr(node.mapping, "curves"):
        d["curve_mapping"] = dump_curve_mapping(node.mapping)

    # Zone pairing (Repeat / Simulation / ForEach).
    paired = getattr(node, "paired_output", None)
    if paired is not None:
        d["paired_output"] = paired.name

    # Declared item lists (zone items, index/menu switch, bake, viewer, ...).
    items = dump_item_collections(node)
    if items:
        d["item_collections"] = items

    return d


def dump_interface(tree):
    """Blender 4.x+ tree interface: panels + sockets, in tree order."""
    if not hasattr(tree, "interface"):
        return None
    out = []
    for item in tree.interface.items_tree:
        if item.item_type == "PANEL":
            out.append({
                "item_type": "PANEL",
                "name": item.name,
                "description": item.description,
                "default_closed": item.default_closed,
                "index": item.index,
                "parent": item.parent.name if item.parent
                          and item.parent.name else None,
            })
            continue
        d = {
            "item_type": "SOCKET",
            "name": item.name,
            "identifier": item.identifier,
            "in_out": item.in_out,
            "socket_type": item.socket_type,
            "description": item.description,
            "index": item.index,
            "parent": item.parent.name if item.parent
                      and item.parent.name else None,
            "hide_value": getattr(item, "hide_value", False),
            "hide_in_modifier": getattr(item, "hide_in_modifier", False),
            "force_non_field": getattr(item, "force_non_field", False),
        }
        for attr in ("default_value", "min_value", "max_value", "subtype",
                     "default_attribute_name", "attribute_domain",
                     "default_input", "structure_type", "layer_selection_field",
                     "dimensions"):
            if hasattr(item, attr):
                d[attr] = rna_scalar(getattr(item, attr))
        out.append(d)
    return out


def dump_tree(tree):
    d = {
        "name": tree.name,
        "bl_idname": tree.bl_idname,
        "users": tree.users,
        "is_embedded": tree.is_embedded_data,
        "interface": dump_interface(tree),
        "nodes": [dump_node(n) for n in tree.nodes],
        "links": [],
    }
    if hasattr(tree, "is_modifier"):
        d["is_modifier"] = tree.is_modifier
    if hasattr(tree, "is_tool"):
        d["is_tool"] = tree.is_tool

    for link in tree.links:
        fn, tn = link.from_node, link.to_node
        d["links"].append({
            "from_node": fn.name,
            "from_socket": link.from_socket.identifier,
            "from_socket_name": link.from_socket.name,
            "from_index": list(fn.outputs).index(link.from_socket),
            "to_node": tn.name,
            "to_socket": link.to_socket.identifier,
            "to_socket_name": link.to_socket.name,
            "to_index": list(tn.inputs).index(link.to_socket),
            "is_muted": link.is_muted,
            "multi_input_sort_id": getattr(link, "multi_input_sort_id", None),
        })
    return d


def dump_modifier(md):
    d = {
        "name": md.name,
        "type": md.type,
        "show_viewport": md.show_viewport,
        "show_render": md.show_render,
        "props": dump_props(md, {
            "name", "type", "rna_type", "is_active", "is_override_data",
            "execution_time", "bl_rna",
        }),
    }
    if md.type == "NODES":
        d["node_group"] = md.node_group.name if md.node_group else None
        # Modifier inputs live in IDProperties keyed by socket identifier.
        vals = {}
        try:
            for key in md.keys():
                if key.startswith("_"):
                    continue
                vals[key] = rna_scalar(md[key])
        except Exception:
            pass
        d["input_values"] = vals
    return d


def dump_object(ob):
    d = {
        "name": ob.name,
        "type": ob.type,
        "location": list(ob.location),
        "rotation_euler": list(ob.rotation_euler),
        "rotation_mode": ob.rotation_mode,
        "scale": list(ob.scale),
        "data_name": ob.data.name if ob.data else None,
        "materials": [ms.material.name if ms.material else None
                      for ms in ob.material_slots],
        "modifiers": [dump_modifier(md) for md in ob.modifiers],
        "constraints": [
            {"name": c.name, "type": c.type,
             "props": dump_props(c, {"name", "type", "rna_type", "is_valid",
                                     "error_location", "error_rotation",
                                     "bl_rna", "is_override_data"})}
            for c in ob.constraints
        ],
        "parent": ob.parent.name if ob.parent else None,
    }
    if ob.type == "MESH" and ob.data:
        me = ob.data
        d["mesh"] = {
            "vertices": len(me.vertices),
            "edges": len(me.edges),
            "polygons": len(me.polygons),
            "verts": [list(v.co) for v in me.vertices] if len(me.vertices) <= 64 else None,
            "polys": [list(p.vertices) for p in me.polygons] if len(me.polygons) <= 64 else None,
            "attributes": [
                {"name": a.name, "domain": a.domain, "data_type": a.data_type}
                for a in me.attributes
            ],
        }
    return d


_SCENE_RENDER_KEYS = (
    "engine", "resolution_x", "resolution_y", "resolution_percentage",
    "fps", "fps_base", "film_transparent", "use_motion_blur",
    "filter_size", "pixel_aspect_x", "pixel_aspect_y",
)

_VIEW_LAYER_SKIP = {
    "name", "rna_type", "objects", "depsgraph", "active_layer_collection",
    "layer_collection", "material_override", "world_override", "lightgroups",
    "freestyle_settings", "aovs", "eevee", "cycles", "samples",
}


def dump_scene(sc):
    """Scene-level render state.

    This is not decoration: a ``Render Layers`` node's socket list is derived
    from the engine and the view layer's enabled passes (Cycles denoising adds
    a "Noisy Image" output), so the compositor cannot be rebuilt faithfully
    without it.
    """
    d = {
        "name": sc.name,
        "frame_start": sc.frame_start,
        "frame_end": sc.frame_end,
        "world": sc.world.name if sc.world else None,
        "render": {k: rna_scalar(getattr(sc.render, k))
                   for k in _SCENE_RENDER_KEYS if hasattr(sc.render, k)},
        # Kept for backward compatibility with the earlier report format.
        "engine": sc.render.engine,
        "fps": sc.render.fps,
        "resolution": [sc.render.resolution_x, sc.render.resolution_y,
                       sc.render.resolution_percentage],
    }
    for engine_attr in ("cycles", "eevee"):
        sub = getattr(sc, engine_attr, None)
        if sub is not None:
            d[engine_attr] = dump_props(sub, {"rna_type", "name"})
    d["view_layers"] = [
        {"name": vl.name, "props": dump_props(vl, _VIEW_LAYER_SKIP),
         "cycles": dump_props(vl.cycles, {"rna_type", "name"})
                   if getattr(vl, "cycles", None) is not None else None}
        for vl in sc.view_layers
    ]
    # Compositor tree: Scene.node_tree pre-5.0, compositing_node_group in 5.0+.
    comp = getattr(sc, "compositing_node_group", None) \
        or getattr(sc, "node_tree", None)
    if comp is not None:
        d["compositor_group"] = comp.name
    return d


def main():
    src, out = sys.argv[1], sys.argv[2]
    bpy.ops.wm.open_mainfile(filepath=src, load_ui=False)

    data = {
        "source": src,
        "blend_version": list(bpy.data.version),
        "bpy_version": bpy.app.version_string,
        "node_groups": [dump_tree(t) for t in bpy.data.node_groups],
        "materials": [],
        "objects": [dump_object(o) for o in bpy.data.objects],
        "worlds": [],
        "scenes": [],
    }
    for mat in bpy.data.materials:
        m = {"name": mat.name, "users": mat.users,
             "props": dump_props(mat, {
                 "name", "rna_type", "bl_rna", "node_tree", "original",
                 "users", "use_nodes", "is_grease_pencil", "texture_paint_images",
                 "texture_paint_slots", "grease_pencil", "cycles",
             })}
        if mat.node_tree:
            m["node_tree"] = dump_tree(mat.node_tree)
        data["materials"].append(m)
    for w in bpy.data.worlds:
        wd = {"name": w.name, "users": w.users}
        if w.node_tree:
            wd["node_tree"] = dump_tree(w.node_tree)
        data["worlds"].append(wd)
    for sc in bpy.data.scenes:
        data["scenes"].append(dump_scene(sc))

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    print(f"wrote {out}")
    for t in data["node_groups"]:
        print(f"  group {t['name']!r}: {len(t['nodes'])} nodes, "
              f"{len(t['links'])} links")


if __name__ == "__main__":
    main()
