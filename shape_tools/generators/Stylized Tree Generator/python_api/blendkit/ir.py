"""
blendkit.ir -- version-tolerant extraction of Blender node graphs into a JSON IR.

The IR is deliberately *structural* rather than *semantic*: it records every node,
every non-default RNA property, every socket default value and every link, plus the
node-group interface.  Nothing here is specific to any one .blend, so the same
extractor works on Geometry Nodes, Shader, Compositor and World trees.

Design notes
------------
*   Node properties are discovered by walking ``node.bl_rna.properties`` and
    subtracting the properties that already exist on the ``bpy.types.Node`` base
    class.  That means new/unknown node types are captured automatically without
    needing a per-node-type table.
*   ID pointers (objects, collections, materials, images, node groups) are stored
    as ``{"__id__": "<collection>", "name": "<name>"}`` references so the graph can
    be rebuilt against re-created datablocks instead of the original file.
*   Sockets are keyed by ``identifier`` (stable across Blender versions) and also
    carry their index, so a rebuild can fall back to index matching when an
    identifier was renamed between versions.
*   Special editable sub-data that is not a plain RNA property -- colour ramps,
    curve mappings -- is serialised explicitly because it cannot be round-tripped
    any other way.
"""

from __future__ import annotations

import json
from typing import Any

import bpy
import mathutils

# --------------------------------------------------------------------------------------
# constants
# --------------------------------------------------------------------------------------

#: RNA properties that live on the Node base class. They are handled explicitly
#: (name/label/location/...) or are irrelevant to a rebuild (select, dimensions...).
_NODE_BASE_SKIP = {
    "rna_type", "type", "location", "location_absolute", "width", "width_hidden",
    "height", "dimensions", "name", "label", "inputs", "outputs", "internal_links",
    "parent", "use_custom_color", "color", "select", "show_options", "show_preview",
    "hide", "mute", "show_texture", "bl_idname", "bl_label", "bl_description",
    "bl_icon", "bl_static_type", "bl_width_default", "bl_width_min", "bl_width_max",
    "bl_height_default", "bl_height_min", "bl_height_max", "warning_propagation",
    "is_active_output",
}

#: bpy.data collection name for each ID type we expect to point at.
_ID_COLLECTION = {
    "Object": "objects",
    "Collection": "collections",
    "Material": "materials",
    "Image": "images",
    "Texture": "textures",
    "GeometryNodeTree": "node_groups",
    "ShaderNodeTree": "node_groups",
    "CompositorNodeTree": "node_groups",
    "TextureNodeTree": "node_groups",
    "NodeTree": "node_groups",
    "Mesh": "meshes",
    "Curve": "curves",
    "Text": "texts",
    "Scene": "scenes",
    "World": "worlds",
    "ParticleSettings": "particles",
}


def _id_ref(datablock) -> dict | None:
    """Return a portable reference to an ID datablock."""
    if datablock is None:
        return None
    # walk the class hierarchy so subclasses (GeometryNodeTree -> NodeTree) resolve
    for klass in type(datablock).__mro__:
        if klass.__name__ in _ID_COLLECTION:
            return {"__id__": _ID_COLLECTION[klass.__name__], "name": datablock.name,
                    "type": klass.__name__}
    return {"__id__": "unknown", "name": getattr(datablock, "name", None),
            "type": type(datablock).__name__}


def _jsonify(value) -> Any:
    """Convert an arbitrary RNA value into something json.dump can eat."""
    if isinstance(value, (bool, int, float, str, type(None))):
        return value
    if isinstance(value, (mathutils.Vector, mathutils.Color, mathutils.Euler)):
        return list(value)
    if isinstance(value, mathutils.Quaternion):
        return [value.w, value.x, value.y, value.z]
    if isinstance(value, mathutils.Matrix):
        return [list(row) for row in value]
    if isinstance(value, bpy.types.ID):
        return _id_ref(value)
    if isinstance(value, set):
        return sorted(value)
    try:  # bpy_prop_array and friends
        return [_jsonify(v) for v in value]
    except TypeError:
        return repr(value)


# --------------------------------------------------------------------------------------
# node property extraction
# --------------------------------------------------------------------------------------

def _extract_node_props(node) -> dict:
    """Every RNA property of *node* that is not on the Node base class."""
    props: dict[str, Any] = {}
    for prop in node.bl_rna.properties:
        pid = prop.identifier
        if pid in _NODE_BASE_SKIP:
            continue
        if prop.is_readonly and prop.type != "POINTER":
            continue
        try:
            value = getattr(node, pid)
        except Exception:
            continue
        if prop.type == "POINTER":
            if isinstance(value, bpy.types.ID) or value is None:
                if value is not None:
                    props[pid] = _id_ref(value)
            # non-ID pointers (colour ramp, curve mapping) handled in _extract_node_data
            continue
        if prop.type == "COLLECTION":
            continue                    # see _extract_node_items
        props[pid] = _jsonify(value)
    return props


#: Node collections that are not dynamic item lists: the sockets and the internal
#: links of a group node, all rebuilt by other means.
_NODE_COLLECTION_SKIP = {"inputs", "outputs", "internal_links"}


def _extract_node_items(node) -> dict:
    """
    A node's dynamic socket lists, if it has any.

    Blender 4.x keeps the variable parts of certain nodes in their own
    collections rather than in RNA properties -- ``capture_items`` on Capture
    Attribute, ``state_items`` on Simulation Output, ``repeat_items``,
    ``bake_items``, ``index_switch_items``, ``enum_items``, the three
    ``*_items`` of For Each Geometry Element.  Those collections *are* the
    node's variable sockets, so a node rebuilt without them comes out with too
    few sockets, and the links that should have reached the missing ones land on
    the wrong socket or vanish.

    They are all found the same way, without a hardcoded list: a COLLECTION
    property whose type has a ``new`` function is a list the user can extend, so
    it is a list a rebuild has to restore.  Each item is recorded as its
    writable properties, which is enough to recreate it.
    """
    items: dict[str, list[dict]] = {}
    for prop in node.bl_rna.properties:
        if prop.type != "COLLECTION" or prop.identifier in _NODE_COLLECTION_SKIP:
            continue
        col = getattr(node, prop.identifier, None)
        srna = getattr(col, "bl_rna", None)
        if srna is None or "new" not in srna.functions:
            continue                    # fixed length: nothing to restore
        items[prop.identifier] = [
            {p.identifier: _jsonify(getattr(item, p.identifier))
             for p in item.bl_rna.properties if not p.is_readonly}
            for item in col
        ]
    return items


def _extract_color_ramp(ramp) -> dict:
    return {
        "color_mode": ramp.color_mode,
        "interpolation": ramp.interpolation,
        "hue_interpolation": ramp.hue_interpolation,
        "elements": [{"position": e.position, "color": list(e.color),
                      "alpha": e.alpha} for e in ramp.elements],
    }


def _extract_curve_mapping(mapping) -> dict:
    return {
        "extend": mapping.extend,
        "tone": getattr(mapping, "tone", None),
        "clip_min_x": mapping.clip_min_x, "clip_min_y": mapping.clip_min_y,
        "clip_max_x": mapping.clip_max_x, "clip_max_y": mapping.clip_max_y,
        "use_clip": mapping.use_clip,
        "curves": [
            [{"location": list(p.location), "handle_type": p.handle_type}
             for p in curve.points]
            for curve in mapping.curves
        ],
    }


def _extract_node_data(node) -> dict:
    """Sub-data that is not a plain RNA property and needs bespoke handling."""
    data: dict[str, Any] = {}
    ramp = getattr(node, "color_ramp", None)
    if ramp is not None:
        data["color_ramp"] = _extract_color_ramp(ramp)
    mapping = getattr(node, "mapping", None)
    if isinstance(mapping, bpy.types.CurveMapping):
        data["curve_mapping"] = _extract_curve_mapping(mapping)
    if isinstance(node, bpy.types.ShaderNodeTexImage):
        data["image_user"] = {
            "frame_duration": node.image_user.frame_duration,
            "frame_start": node.image_user.frame_start,
            "frame_offset": node.image_user.frame_offset,
            "use_auto_refresh": node.image_user.use_auto_refresh,
            "use_cyclic": node.image_user.use_cyclic,
        }
    # Zone input nodes (Simulation, Repeat, For Each Element) mirror their sockets
    # from the matching output node.  The link is a read-only pointer, so it is
    # recorded by name and restored with pair_with_output().
    paired = getattr(node, "paired_output", None)
    if paired is not None:
        data["paired_output"] = paired.name
    return data


# --------------------------------------------------------------------------------------
# sockets
# --------------------------------------------------------------------------------------

def _socket_default(sock):
    """Serialise a socket's default_value, or None when it has none (geometry etc.)."""
    if not hasattr(sock, "default_value"):
        return None
    try:
        return _jsonify(sock.default_value)
    except Exception:
        return None


def _extract_socket(sock, index: int) -> dict:
    out = {
        "index": index,
        "identifier": sock.identifier,
        "name": sock.name,
        "bl_idname": sock.bl_idname,
        "type": sock.type,
        "enabled": sock.enabled,
        "hide": sock.hide,
        "hide_value": sock.hide_value,
        "is_linked": sock.is_linked,
        "default_value": _socket_default(sock),
    }
    # multi-input sockets (Join Geometry, Geometry Nodes 'Geometry' inputs) matter for
    # link ordering on rebuild
    if getattr(sock, "is_multi_input", False):
        out["is_multi_input"] = True
    return out


# --------------------------------------------------------------------------------------
# tree interface (group inputs / outputs)
# --------------------------------------------------------------------------------------

def _extract_interface(tree) -> list[dict]:
    """
    Group interface, normalised across Blender versions.

    Blender >= 4.0 exposes ``tree.interface.items_tree``; 3.x exposed
    ``tree.inputs`` / ``tree.outputs``.  Both are flattened to one list of dicts
    with an ``in_out`` field.
    """
    items: list[dict] = []
    iface = getattr(tree, "interface", None)
    if iface is not None and hasattr(iface, "items_tree"):
        for item in iface.items_tree:
            if item.item_type == "PANEL":
                items.append({
                    "item_type": "PANEL", "name": item.name,
                    "description": getattr(item, "description", ""),
                    "default_closed": getattr(item, "default_closed", False),
                    "index": item.index,
                })
                continue
            entry = {
                "item_type": "SOCKET",
                "in_out": item.in_out,
                "name": item.name,
                "identifier": item.identifier,
                "socket_type": item.socket_type,
                "description": item.description,
                "index": item.index,
                "parent_panel": item.parent.name if getattr(item, "parent", None)
                                and item.parent.name else None,
            }
            for attr in ("default_value", "min_value", "max_value", "subtype",
                         "default_attribute_name", "attribute_domain",
                         "hide_value", "hide_in_modifier", "force_non_field",
                         "default_input", "structure_type", "layer_selection_field"):
                if hasattr(item, attr):
                    try:
                        entry[attr] = _jsonify(getattr(item, attr))
                    except Exception:
                        pass
            items.append(entry)
        return items

    # Blender 3.x fallback
    for in_out, coll in (("INPUT", getattr(tree, "inputs", [])),
                         ("OUTPUT", getattr(tree, "outputs", []))):
        for i, sock in enumerate(coll):
            entry = {
                "item_type": "SOCKET", "in_out": in_out, "name": sock.name,
                "identifier": sock.identifier, "socket_type": sock.bl_idname,
                "description": getattr(sock, "description", ""), "index": i,
                "parent_panel": None,
            }
            for attr in ("default_value", "min_value", "max_value",
                         "hide_value", "hide_in_modifier",
                         "default_attribute_name", "attribute_domain"):
                if hasattr(sock, attr):
                    entry[attr] = _jsonify(getattr(sock, attr))
            items.append(entry)
    return items


# --------------------------------------------------------------------------------------
# whole trees
# --------------------------------------------------------------------------------------

def extract_node_tree(tree) -> dict:
    """Serialise one node tree (group, material tree, world tree...) to a dict."""
    nodes = []
    for node in tree.nodes:
        nodes.append({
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
            "properties": _extract_node_props(node),
            "items": _extract_node_items(node),
            "data": _extract_node_data(node),
            "inputs": [_extract_socket(s, i) for i, s in enumerate(node.inputs)],
            "outputs": [_extract_socket(s, i) for i, s in enumerate(node.outputs)],
        })

    links = []
    for link in tree.links:
        # to_socket index is needed to disambiguate multi-input sockets
        try:
            to_index = list(link.to_node.inputs).index(link.to_socket)
        except ValueError:
            to_index = -1
        try:
            from_index = list(link.from_node.outputs).index(link.from_socket)
        except ValueError:
            from_index = -1
        links.append({
            "from_node": link.from_node.name,
            "from_socket": link.from_socket.identifier,
            "from_index": from_index,
            "to_node": link.to_node.name,
            "to_socket": link.to_socket.identifier,
            "to_index": to_index,
            "is_muted": link.is_muted,
            # Multi-input sockets (Join Geometry, Mix, ...) evaluate their links in
            # descending sort_id.  The attribute is read-only in bpy, but it is handed
            # out in link-creation order, so recording it lets the rebuilder recover
            # the original order by creating links ascending.  Order is observable: it
            # decides the material slot order of the realized mesh.
            "multi_input_sort_id": getattr(link, "multi_input_sort_id", 0),
        })

    return {
        "name": tree.name,
        "bl_idname": tree.bl_idname,
        "interface": _extract_interface(tree),
        "nodes": nodes,
        "links": links,
    }


def tree_dependencies(tree) -> dict[str, set]:
    """
    Which external datablocks does *tree* reference?

    Returns a dict of ``{bpy.data collection name: {names}}``.  Used to work out
    what has to exist before a rebuilt tree will evaluate correctly.
    """
    deps: dict[str, set] = {}

    def note(ref):
        if ref and ref.get("__id__") and ref.get("name"):
            deps.setdefault(ref["__id__"], set()).add(ref["name"])

    for node in tree.nodes:
        for prop in node.bl_rna.properties:
            if prop.type != "POINTER":
                continue
            try:
                value = getattr(node, prop.identifier)
            except Exception:
                continue
            if isinstance(value, bpy.types.ID):
                note(_id_ref(value))
        for sock in list(node.inputs) + list(node.outputs):
            value = getattr(sock, "default_value", None)
            if isinstance(value, bpy.types.ID):
                note(_id_ref(value))
    return deps


# --------------------------------------------------------------------------------------
# objects, modifiers, meshes
# --------------------------------------------------------------------------------------

_MOD_SKIP = {
    "rna_type", "name", "type", "is_active", "is_override_data", "show_expanded",
    "execution_time", "bl_rna", "persistent_uid",
}


def extract_modifier(mod) -> dict:
    """Serialise a modifier including Geometry-Nodes input overrides."""
    out: dict[str, Any] = {"name": mod.name, "type": mod.type, "properties": {}}
    for prop in mod.bl_rna.properties:
        pid = prop.identifier
        if pid in _MOD_SKIP:
            continue
        if prop.is_readonly and prop.type != "POINTER":
            continue
        try:
            value = getattr(mod, pid)
        except Exception:
            continue
        if prop.type == "POINTER":
            if isinstance(value, bpy.types.ID):
                out["properties"][pid] = _id_ref(value)
            continue
        if prop.type == "COLLECTION":
            continue
        out["properties"][pid] = _jsonify(value)

    # Geometry Nodes modifiers store per-object socket overrides as IDProperties
    # keyed by socket identifier ("Input_2", "Socket_3", ...).
    if mod.type == "NODES":
        overrides: dict[str, Any] = {}
        try:
            for key in mod.keys():
                if key.startswith("_"):
                    continue
                value = mod[key]
                if isinstance(value, bpy.types.ID):
                    overrides[key] = _id_ref(value)
                else:
                    overrides[key] = _jsonify(value)
        except Exception:
            pass
        out["node_group_overrides"] = overrides
    return out


def extract_mesh(mesh, include_geometry: bool = True) -> dict:
    """
    Serialise a mesh datablock.

    Geometry-Nodes workflows frequently instance hand-modelled base meshes; those
    cannot be regenerated procedurally, so we capture the raw vertex/edge/face
    arrays to make the recreation self-contained.
    """
    out: dict[str, Any] = {
        "name": mesh.name,
        "vertex_count": len(mesh.vertices),
        "edge_count": len(mesh.edges),
        "polygon_count": len(mesh.polygons),
        "materials": [_id_ref(m) if m else None for m in mesh.materials],
    }
    if not include_geometry:
        return out

    # Vertex data is stored at full precision on purpose.  Rounding to six decimals
    # looks harmless -- it is well under a millimetre -- but a base mesh feeds a
    # procedural graph, and everything downstream (noise sampled at a position,
    # distributed points, merge-by-distance thresholds) amplifies the difference, so
    # the result stops being bit-comparable to the original.  These are float32 on
    # both sides, so writing them back is exact.
    out["vertices"] = [c for v in mesh.vertices for c in v.co]
    out["edges"] = [i for e in mesh.edges for i in e.vertices]
    out["loop_starts"] = [p.loop_start for p in mesh.polygons]
    out["loop_totals"] = [p.loop_total for p in mesh.polygons]
    out["loops"] = [l.vertex_index for l in mesh.loops]
    out["polygon_materials"] = [p.material_index for p in mesh.polygons]
    out["shade_smooth"] = [p.use_smooth for p in mesh.polygons]

    uv_layers = {}
    for layer in mesh.uv_layers:
        uv_layers[layer.name] = [c for d in layer.uv for c in d.vector] \
            if hasattr(layer, "uv") else \
            [c for d in layer.data for c in d.uv]
    out["uv_layers"] = uv_layers

    # Custom attributes created by the original author (used by GN as fields).
    # A UV map is *also* a FLOAT2 corner attribute, so it turns up here as well as
    # in uv_layers; recording it twice makes the rebuild create the layer and then a
    # second, colliding attribute called UVMap.001.
    attrs = {}
    for attr in getattr(mesh, "attributes", []):
        if attr.name.startswith(".") or attr.name in ("position",):
            continue
        if attr.name in uv_layers:
            continue
        try:
            values = []
            for item in attr.data:
                for candidate in ("value", "vector", "color"):
                    if hasattr(item, candidate):
                        values.append(_jsonify(getattr(item, candidate)))
                        break
            attrs[attr.name] = {"domain": attr.domain, "data_type": attr.data_type,
                                "values": values}
        except Exception:
            pass
    out["attributes"] = attrs
    return out


def extract_object(obj, include_geometry: bool = True) -> dict:
    """Serialise an object: transform, modifier stack, material slots, mesh data."""
    out: dict[str, Any] = {
        "name": obj.name,
        "type": obj.type,
        "location": list(obj.location),
        "rotation_euler": list(obj.rotation_euler),
        "rotation_mode": obj.rotation_mode,
        "scale": list(obj.scale),
        "parent": obj.parent.name if obj.parent else None,
        "matrix_world": [list(r) for r in obj.matrix_world],
        "data": _id_ref(obj.data),
        "material_slots": [_id_ref(s.material) if s.material else None
                           for s in obj.material_slots],
        "modifiers": [extract_modifier(m) for m in obj.modifiers],
        "collections": [c.name for c in obj.users_collection],
        "visible_camera": getattr(obj, "visible_camera", True),
        "hide_viewport": obj.hide_viewport,
        "hide_render": obj.hide_render,
    }
    if obj.type == "MESH" and obj.data is not None:
        out["mesh"] = extract_mesh(obj.data, include_geometry=include_geometry)
    return out


def extract_collection(coll) -> dict:
    return {
        "name": coll.name,
        "objects": [o.name for o in coll.objects],
        "children": [c.name for c in coll.children],
        "instance_offset": list(coll.instance_offset),
    }


# --------------------------------------------------------------------------------------
# top-level entry point
# --------------------------------------------------------------------------------------

def extract_blend(
    *,
    objects: list[str] | None = None,
    node_groups: list[str] | None = None,
    materials: list[str] | None = None,
    collections: list[str] | None = None,
    include_geometry: bool = True,
    include_images: bool = True,
) -> dict:
    """
    Extract the currently-open .blend into an IR dict.

    ``None`` for any selector means "everything of that kind".  Pass explicit lists
    to keep the IR small when you only care about part of a large file.
    """
    D = bpy.data

    def pick(coll, names):
        return list(coll) if names is None else [coll[n] for n in names if n in coll]

    ir: dict[str, Any] = {
        "format": "blendkit-ir/1",
        "blender_version": list(bpy.app.version),
        "source_version": list(D.version),
        "filepath": D.filepath,
        "node_groups": {},
        "materials": {},
        "objects": {},
        "collections": {},
        "images": {},
        "worlds": {},
    }

    for tree in pick(D.node_groups, node_groups):
        ir["node_groups"][tree.name] = extract_node_tree(tree)

    for mat in pick(D.materials, materials):
        entry = {
            "name": mat.name,
            "use_nodes": bool(mat.node_tree),
            "blend_method": getattr(mat, "blend_method", None),
            "use_backface_culling": getattr(mat, "use_backface_culling", False),
            "diffuse_color": list(mat.diffuse_color),
            "metallic": mat.metallic,
            "roughness": mat.roughness,
        }
        if mat.node_tree:
            entry["node_tree"] = extract_node_tree(mat.node_tree)
        ir["materials"][mat.name] = entry

    for obj in pick(D.objects, objects):
        ir["objects"][obj.name] = extract_object(obj, include_geometry=include_geometry)

    for coll in pick(D.collections, collections):
        ir["collections"][coll.name] = extract_collection(coll)

    if include_images:
        for img in D.images:
            ir["images"][img.name] = {
                "name": img.name,
                "filepath": img.filepath,
                "source": img.source,
                "size": list(img.size),
                "colorspace": img.colorspace_settings.name,
                "alpha_mode": img.alpha_mode,
                "is_packed": bool(img.packed_file),
            }

    return ir


def write_ir(ir: dict, path: str, *, indent: int | None = 1) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(ir, fh, indent=indent, sort_keys=False)


def read_ir(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
