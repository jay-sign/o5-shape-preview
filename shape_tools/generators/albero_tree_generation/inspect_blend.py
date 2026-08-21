"""Export a structured, read-only description of a Blender project.

Run with:
  blender --background project.blend --python inspect_blend.py -- report.json
"""

from __future__ import annotations

import bpy
import json
import sys


def safe(value):
    """Convert common RNA values to JSON-friendly values without evaluating data."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "to_list"):
        try:
            return value.to_list()
        except Exception:
            pass
    if hasattr(value, "__len__") and not isinstance(value, str):
        try:
            return [safe(item) for item in value]
        except Exception:
            pass
    return str(value)


def custom_properties(owner):
    return {key: safe(owner[key]) for key in owner.keys() if key != "_RNA_UI"}


def socket_data(socket):
    result = {
        "name": socket.name,
        "identifier": getattr(socket, "identifier", None),
        "type": socket.type,
        "enabled": socket.enabled,
        "hide_value": socket.hide_value,
        "is_linked": socket.is_linked,
        "is_multi_input": getattr(socket, "is_multi_input", False),
    }
    if hasattr(socket, "default_value"):
        result["default_value"] = safe(socket.default_value)
    if hasattr(socket, "min_value"):
        result["min_value"] = safe(socket.min_value)
    if hasattr(socket, "max_value"):
        result["max_value"] = safe(socket.max_value)
    if hasattr(socket, "attribute_domain"):
        result["attribute_domain"] = socket.attribute_domain
    return result


def node_data(node):
    result = {
        "name": node.name,
        "label": node.label,
        "bl_idname": node.bl_idname,
        "type": node.type,
        "location": safe(node.location),
        "width": node.width,
        "height": node.height,
        "mute": node.mute,
        "hide": node.hide,
        "parent": node.parent.name if node.parent else None,
        "inputs": [socket_data(socket) for socket in node.inputs],
        "outputs": [socket_data(socket) for socket in node.outputs],
        "custom_properties": custom_properties(node),
    }
    for prop in node.bl_rna.properties:
        if prop.identifier in {
            "rna_type", "name", "label", "location", "width", "height", "mute",
            "hide", "parent", "inputs", "outputs", "internal_links", "select",
            "dimensions", "color", "use_custom_color",
        } or prop.is_readonly:
            continue
        try:
            value = getattr(node, prop.identifier)
            if getattr(prop, "type", "") == "POINTER":
                result.setdefault("properties", {})[prop.identifier] = getattr(value, "name", None)
            elif getattr(prop, "type", "") not in {"COLLECTION"}:
                result.setdefault("properties", {})[prop.identifier] = safe(value)
        except Exception:
            continue
    return result


def interface_socket(item):
    result = {
        "name": item.name,
        "identifier": item.identifier,
        "in_out": item.in_out,
        "socket_type": item.socket_type,
        "description": item.description,
    }
    for key in ("default_value", "min_value", "max_value", "attribute_domain", "hide_value", "hide_in_modifier"):
        if hasattr(item, key):
            result[key] = safe(getattr(item, key))
    return result


def tree_data(tree):
    return {
        "name": tree.name,
        "bl_idname": tree.bl_idname,
        "type": tree.type,
        "is_modifier": getattr(tree, "is_modifier", None),
        "color_tag": getattr(tree, "color_tag", None),
        "description": getattr(tree, "description", ""),
        "interface": [interface_socket(item) for item in tree.interface.items_tree if item.item_type == "SOCKET"],
        "nodes": [node_data(node) for node in tree.nodes],
        "links": [
            {
                "from_node": link.from_node.name,
                "from_socket": link.from_socket.identifier,
                "to_node": link.to_node.name,
                "to_socket": link.to_socket.identifier,
            }
            for link in tree.links
        ],
        "custom_properties": custom_properties(tree),
    }


def modifier_data(modifier):
    result = {
        "name": modifier.name,
        "type": modifier.type,
        "show_viewport": modifier.show_viewport,
        "show_render": modifier.show_render,
        "custom_properties": custom_properties(modifier),
    }
    if hasattr(modifier, "node_group"):
        result["node_group"] = modifier.node_group.name if modifier.node_group else None
        result["inputs"] = {
            key: safe(modifier[key])
            for key in modifier.keys()
            if key not in {"_RNA_UI", "node_group"}
        }
    return result


def object_data(obj):
    result = {
        "name": obj.name,
        "type": obj.type,
        "collections": [collection.name for collection in obj.users_collection],
        "location": safe(obj.location),
        "rotation_euler": safe(obj.rotation_euler),
        "scale": safe(obj.scale),
        "hide_viewport": obj.hide_viewport,
        "hide_render": obj.hide_render,
        "modifiers": [modifier_data(modifier) for modifier in obj.modifiers],
        "materials": [slot.material.name if slot.material else None for slot in obj.material_slots],
        "custom_properties": custom_properties(obj),
    }
    if obj.type == "MESH":
        mesh = obj.data
        result["mesh"] = {
            "name": mesh.name,
            "vertices": len(mesh.vertices),
            "edges": len(mesh.edges),
            "polygons": len(mesh.polygons),
            "attributes": [
                {"name": attribute.name, "data_type": attribute.data_type, "domain": attribute.domain}
                for attribute in mesh.attributes
            ],
        }
    return result


report = {
    "blender_version": bpy.app.version_string,
    "file": bpy.data.filepath,
    "scenes": [scene.name for scene in bpy.data.scenes],
    "objects": [object_data(obj) for obj in bpy.data.objects],
    "node_groups": [tree_data(tree) for tree in bpy.data.node_groups],
    "materials": [
        {"name": material.name, "use_nodes": material.use_nodes, "node_tree": tree_data(material.node_tree) if material.use_nodes and material.node_tree else None}
        for material in bpy.data.materials
    ],
    "images": [
        {"name": image.name, "filepath": image.filepath, "source": image.source, "size": safe(image.size), "packed": image.packed_file is not None}
        for image in bpy.data.images
    ],
    "texts": [{"name": text.name, "filepath": text.filepath, "length": len(text.as_string())} for text in bpy.data.texts],
    "libraries": [{"filepath": library.filepath} for library in bpy.data.libraries],
}

output_path = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "blend_report.json"
with open(output_path, "w", encoding="utf-8") as output:
    json.dump(report, output, indent=2, ensure_ascii=False)

print(f"Wrote {output_path}")
