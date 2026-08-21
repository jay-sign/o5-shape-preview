"""Export a Geometry Nodes dependency closure into a portable JSON specification.

This script is intentionally generic: give it any Geometry Nodes group name and
it records that group plus every nested Geometry Nodes group needed to recreate
the network with bpy.  It never writes to the source .blend.

Example:
  blender -b source.blend --python export_gn_workflow.py -- Albero workflow.json
"""

from __future__ import annotations

import bpy
import json
import sys


SKIP_PROPERTIES = {
    "rna_type", "name", "label", "location", "width", "height", "mute", "hide",
    "parent", "inputs", "outputs", "internal_links", "select", "dimensions",
    "color", "use_custom_color",
}


def encode(value):
    """Encode a simple RNA value or a reference to an ID datablock."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bpy.types.ID):
        return {"$ref": {"collection": value.bl_rna.identifier, "name": value.name}}
    if hasattr(value, "to_list"):
        return value.to_list()
    if hasattr(value, "__len__") and not isinstance(value, str):
        try:
            return [encode(item) for item in value]
        except (TypeError, RuntimeError):
            pass
    raise TypeError(f"Unsupported RNA value: {type(value)!r}")


def writable_properties(node):
    """Only retain scalar/array RNA properties which can be restored by setattr."""
    properties = {}
    for prop in node.bl_rna.properties:
        if prop.identifier in SKIP_PROPERTIES or prop.is_readonly or prop.type == "COLLECTION":
            continue
        try:
            value = getattr(node, prop.identifier)
            if prop.type == "POINTER":
                if isinstance(value, bpy.types.ID):
                    properties[prop.identifier] = encode(value)
            else:
                properties[prop.identifier] = encode(value)
        except (AttributeError, TypeError, RuntimeError):
            continue
    return properties


def curve_mapping(node):
    """Record RGB/Vector curve mapping point positions when a node owns one."""
    mapping = getattr(node, "mapping", None)
    if mapping is None:
        return None
    try:
        return {
            "extend": mapping.extend,
            "curves": [
                [
                    {"location": list(point.location), "handle_type": point.handle_type}
                    for point in curve.points
                ]
                for curve in mapping.curves
            ],
        }
    except (AttributeError, TypeError, RuntimeError):
        return None


def socket_spec(socket):
    result = {"identifier": socket.identifier}
    if hasattr(socket, "default_value"):
        try:
            result["default"] = encode(socket.default_value)
        except TypeError:
            pass
    return result


def interface_spec(tree):
    items = []
    for item in tree.interface.items_tree:
        if item.item_type != "SOCKET":
            continue
        result = {
            "name": item.name,
            "identifier": item.identifier,
            "in_out": item.in_out,
            "socket_type": item.socket_type,
            "description": item.description,
        }
        for attribute in ("default_value", "min_value", "max_value", "attribute_domain", "hide_value", "hide_in_modifier"):
            if hasattr(item, attribute):
                try:
                    result[attribute] = encode(getattr(item, attribute))
                except TypeError:
                    pass
        items.append(result)
    return items


def node_spec(node):
    result = {
        "name": node.name,
        "bl_idname": node.bl_idname,
        "label": node.label,
        "location": list(node.location),
        "width": node.width,
        "height": node.height,
        "mute": node.mute,
        "hide": node.hide,
        "use_custom_color": node.use_custom_color,
        "color": list(node.color),
        "parent": node.parent.name if node.parent else None,
        "properties": writable_properties(node),
        "inputs": [socket_spec(socket) for socket in node.inputs],
        "mapping": curve_mapping(node),
    }
    # Capture Attribute's dynamically created value sockets are collection data,
    # not scalar RNA properties, so preserve them explicitly.
    if hasattr(node, "capture_items"):
        result["capture_items"] = [
            {"name": item.name, "data_type": item.data_type} for item in node.capture_items
        ]
    return result


def tree_spec(tree):
    return {
        "name": tree.name,
        "bl_idname": tree.bl_idname,
        "color_tag": tree.color_tag,
        "description": tree.description,
        "interface": interface_spec(tree),
        "nodes": [node_spec(node) for node in tree.nodes],
        "links": [
            {
                "from_node": link.from_node.name,
                "from_socket": link.from_socket.identifier,
                "to_node": link.to_node.name,
                "to_socket": link.to_socket.identifier,
            }
            for link in tree.links
        ],
    }


def dependency_closure(root):
    """Return inner groups first, so their interfaces exist before group nodes."""
    result = []
    seen = set()

    def visit(tree):
        if tree.name in seen:
            return
        seen.add(tree.name)
        for node in tree.nodes:
            child = getattr(node, "node_tree", None)
            if child and child.bl_idname == "GeometryNodeTree":
                visit(child)
        result.append(tree)

    visit(root)
    return result


def presets_for(root):
    """Find public wrapper groups that expose a saved configuration of root."""
    presets = {}
    for tree in bpy.data.node_groups:
        if tree.bl_idname != "GeometryNodeTree" or tree == root:
            continue
        for node in tree.nodes:
            if getattr(node, "node_tree", None) != root:
                continue
            values = {}
            for socket in node.inputs:
                if socket.is_linked or not hasattr(socket, "default_value"):
                    continue
                try:
                    values[socket.identifier] = encode(socket.default_value)
                except TypeError:
                    continue
            presets[tree.name] = {"values": values}
            break
    return presets


def main():
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    group_name = args[0] if args else "Albero"
    output_path = args[1] if len(args) > 1 else f"{group_name}_workflow.json"
    root = bpy.data.node_groups.get(group_name)
    if root is None or root.bl_idname != "GeometryNodeTree":
        raise ValueError(f"Geometry Nodes group not found: {group_name!r}")
    trees = dependency_closure(root)
    payload = {
        "format": "bpy-geometry-nodes-workflow/v1",
        "blender_version": bpy.app.version_string,
        "root_group": root.name,
        "trees": [tree_spec(tree) for tree in trees],
        "presets": presets_for(root),
    }
    with open(output_path, "w", encoding="utf-8") as output:
        json.dump(payload, output, indent=2, ensure_ascii=False)
    print(f"Exported {len(trees)} node groups to {output_path}")


if __name__ == "__main__":
    main()
