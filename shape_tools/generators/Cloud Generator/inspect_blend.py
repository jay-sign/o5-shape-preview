"""Read-only inspector for Blender node-based workflows.

Run with Blender, for example:
    blender --background project.blend --python inspect_blend.py -- report.json
"""

import bpy
import json
import sys
from pathlib import Path


def _value(value):
    """Convert Blender RNA values to JSON-safe, compact values."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    try:
        return list(value)
    except TypeError:
        pass
    return getattr(value, "name", str(value))


def socket_data(socket):
    data = {
        "name": socket.name,
        "identifier": socket.identifier,
        "socket_type": getattr(socket, "bl_socket_idname", socket.bl_idname),
        "in_out": getattr(socket, "in_out", None),
        "hide_value": getattr(socket, "hide_value", None),
        "is_multi_input": getattr(socket, "is_multi_input", False),
    }
    if hasattr(socket, "default_value"):
        data["default_value"] = _value(socket.default_value)
    if hasattr(socket, "min_value"):
        data["min_value"] = _value(socket.min_value)
        data["max_value"] = _value(socket.max_value)
    if hasattr(socket, "attribute_domain"):
        data["attribute_domain"] = socket.attribute_domain
    return data


def rna_settings(owner, excluded=()):
    """Export editable scalar/enum RNA settings without serialising data blocks."""
    allowed = {"BOOLEAN", "INT", "FLOAT", "STRING", "ENUM"}
    result = {}
    for prop in owner.bl_rna.properties:
        if prop.identifier in excluded or prop.is_readonly or prop.type not in allowed:
            continue
        try:
            result[prop.identifier] = _value(getattr(owner, prop.identifier))
        except (AttributeError, TypeError, ValueError):
            # A few context-dependent RNA properties cannot be read headlessly.
            continue
    return result


def node_data(node):
    data = {
        "name": node.name,
        "label": node.label,
        "bl_idname": node.bl_idname,
        "type": node.type,
        "location": list(node.location),
        "width": node.width,
        "mute": node.mute,
        "parent": node.parent.name if node.parent else None,
        "settings": rna_settings(
            node,
            {
                "name", "label", "location", "width", "height", "dimensions",
                "select", "mute", "parent", "rna_type", "type", "bl_idname",
            },
        ),
        "inputs": [socket_data(socket) for socket in node.inputs],
        "outputs": [socket_data(socket) for socket in node.outputs],
    }
    if node.bl_idname == "GeometryNodeGroup" and node.node_tree:
        data["referenced_node_group"] = node.node_tree.name
    if hasattr(node, "data_type"):
        data["data_type"] = node.data_type
    if hasattr(node, "operation"):
        data["operation"] = node.operation
    if hasattr(node, "domain"):
        data["domain"] = node.domain
    if hasattr(node, "mode"):
        data["mode"] = node.mode
    if hasattr(node, "transform_space"):
        data["transform_space"] = node.transform_space
    if hasattr(node, "input_type"):
        data["input_type"] = node.input_type
    if hasattr(node, "distribute_method"):
        data["distribute_method"] = node.distribute_method
    if hasattr(node, "space"):
        data["space"] = node.space
    if hasattr(node, "rotation_type"):
        data["rotation_type"] = node.rotation_type
    if hasattr(node, "noise_dimensions"):
        data["noise_dimensions"] = node.noise_dimensions
    if hasattr(node, "normalize"):
        data["normalize"] = node.normalize
    if hasattr(node, "clamp"):
        data["clamp"] = node.clamp
    if hasattr(node, "interpolation_type"):
        data["interpolation_type"] = node.interpolation_type
    return data


def group_data(group):
    return {
        "name": group.name,
        "bl_idname": group.bl_idname,
        "description": group.description,
        "color_tag": group.color_tag,
        "custom_properties": {
            key: _value(group[key]) for key in group.keys() if key != "_RNA_UI"
        },
        "interface": [
            {
                "name": item.name,
                "identifier": item.identifier,
                "item_type": item.item_type,
                "in_out": getattr(item, "in_out", None),
                "socket_type": getattr(item, "socket_type", None),
                "description": getattr(item, "description", ""),
                "default_value": _value(getattr(item, "default_value", None)),
                "min_value": _value(getattr(item, "min_value", None)),
                "max_value": _value(getattr(item, "max_value", None)),
            }
            for item in group.interface.items_tree
        ],
        "nodes": [node_data(node) for node in group.nodes],
        "links": [
            {
                "from_node": link.from_node.name,
                "from_socket": link.from_socket.identifier,
                "from_socket_name": link.from_socket.name,
                "to_node": link.to_node.name,
                "to_socket": link.to_socket.identifier,
                "to_socket_name": link.to_socket.name,
            }
            for link in group.links
        ],
    }


def modifier_data(obj, modifier):
    return {
        "object": obj.name,
        "name": modifier.name,
        "type": modifier.type,
        "node_group": modifier.node_group.name if modifier.node_group else None,
        "properties": {
            key: _value(modifier[key])
            for key in modifier.keys()
            if key not in {"_RNA_UI"}
        },
    }


def material_data(material):
    return {
        "name": material.name,
        "use_nodes": material.use_nodes,
        "blend_method": getattr(material, "surface_render_method", None),
        "node_tree": group_data(material.node_tree) if material.use_nodes and material.node_tree else None,
    }


def build_report():
    return {
        "blend_file": bpy.data.filepath,
        "blender_version": bpy.app.version_string,
        "objects": [
            {
                "name": obj.name,
                "type": obj.type,
                "data": obj.data.name if obj.data else None,
                "location": list(obj.location),
                "rotation_euler": list(obj.rotation_euler),
                "scale": list(obj.scale),
                "mesh_counts": (
                    {
                        "vertices": len(obj.data.vertices),
                        "edges": len(obj.data.edges),
                        "polygons": len(obj.data.polygons),
                    }
                    if obj.type == "MESH" else None
                ),
                "custom_properties": {
                    key: _value(obj[key]) for key in obj.keys() if key != "_RNA_UI"
                },
                "modifiers": [modifier_data(obj, mod) for mod in obj.modifiers],
                "materials": [slot.material.name if slot.material else None for slot in obj.material_slots],
            }
            for obj in bpy.data.objects
        ],
        "geometry_node_groups": [
            group_data(group)
            for group in bpy.data.node_groups
            if group.bl_idname == "GeometryNodeTree"
        ],
        "materials": [material_data(mat) for mat in bpy.data.materials],
        "images": [
            {
                "name": image.name,
                "filepath": image.filepath,
                "source": image.source,
                "packed": bool(image.packed_file),
            }
            for image in bpy.data.images
        ],
    }


if __name__ == "__main__":
    output = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else Path("blend_report.json")
    output.write_text(json.dumps(build_report(), indent=2), encoding="utf-8")
    print(f"Wrote {output.resolve()}")
