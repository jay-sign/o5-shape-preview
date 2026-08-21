"""Export a structural, JSON-safe inventory of an open Blender file.

Run with Blender, for example:
    blender --background source.blend --python tools/audit_blend.py -- audit.json

The report is deliberately structural: it captures editable settings, sockets,
links, modifier inputs, materials, and asset/external-file references without
evaluating geometry or baking simulations.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import bpy


SKIP_RNA_PROPERTIES = {
    "bl_rna",
    "rna_type",
    "name_full",
    "original",
    "users",
    "is_evaluated",
    "is_library_indirect",
    "library",
    "override_library",
}


def json_value(value: Any) -> Any:
    """Convert a Blender RNA value to a compact, stable JSON representation."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (set, frozenset)):
        return sorted(json_value(item) for item in value)
    if hasattr(value, "to_list"):
        return [json_value(item) for item in value.to_list()]
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    if isinstance(value, bpy.types.ID):
        return {"id_type": value.bl_rna.identifier, "name": value.name}
    if hasattr(value, "__iter__") and not isinstance(value, (str, bytes)):
        try:
            return [json_value(item) for item in value]
        except TypeError:
            pass
    return str(value)


def editable_rna_values(block: Any) -> dict[str, Any]:
    """Return non-collection editable RNA properties, omitting default values."""
    values: dict[str, Any] = {}
    for prop in block.bl_rna.properties:
        if prop.identifier in SKIP_RNA_PROPERTIES or prop.is_readonly:
            continue
        if prop.type == "COLLECTION":
            continue
        try:
            value = getattr(block, prop.identifier)
            encoded = json_value(value)
            default = json_value(prop.default) if hasattr(prop, "default") else None
            if encoded != default:
                values[prop.identifier] = encoded
        except (AttributeError, TypeError, ValueError):
            continue
    return values


def socket_record(socket: bpy.types.NodeSocket) -> dict[str, Any]:
    record: dict[str, Any] = {
        "name": socket.name,
        "identifier": socket.identifier,
        "socket_type": socket.bl_idname,
        "enabled": socket.enabled,
        "is_linked": socket.is_linked,
        "is_multi_input": socket.is_multi_input,
    }
    if hasattr(socket, "default_value"):
        try:
            record["default_value"] = json_value(socket.default_value)
        except (TypeError, ValueError):
            pass
    if hasattr(socket, "attribute_domain"):
        try:
            record["attribute_domain"] = socket.attribute_domain
        except (TypeError, ValueError):
            pass
    return record


def node_record(node: bpy.types.Node) -> dict[str, Any]:
    record = {
        "name": node.name,
        "label": node.label,
        "bl_idname": node.bl_idname,
        "bl_label": node.bl_label,
        "location": list(node.location),
        "width": node.width,
        "height": node.height,
        "hide": node.hide,
        "mute": node.mute,
        "inputs": [socket_record(socket) for socket in node.inputs],
        "outputs": [socket_record(socket) for socket in node.outputs],
        "properties": editable_rna_values(node),
        "custom_properties": {key: json_value(node[key]) for key in node.keys()},
    }
    if hasattr(node, "node_tree") and node.node_tree:
        record["referenced_node_group"] = node.node_tree.name
    return record


def node_tree_record(tree: bpy.types.NodeTree) -> dict[str, Any]:
    interface = []
    if hasattr(tree, "interface"):
        for item in tree.interface.items_tree:
            item_record = {
                "item_type": item.item_type,
                "name": item.name,
                "identifier": item.identifier,
            }
            if item.item_type == "SOCKET":
                item_record.update({
                    "in_out": item.in_out,
                    "socket_type": item.socket_type,
                    "description": item.description,
                    "default_attribute_name": item.default_attribute_name,
                    "attribute_domain": item.attribute_domain,
                })
                if hasattr(item, "default_value"):
                    item_record["default_value"] = json_value(item.default_value)
            else:
                item_record["description"] = item.description
            interface.append(item_record)
    return {
        "name": tree.name,
        "bl_idname": tree.bl_idname,
        "type": tree.type,
        "description": tree.description,
        "color_tag": tree.color_tag,
        "is_modifier": getattr(tree, "is_modifier", False),
        "interface": interface,
        "nodes": [node_record(node) for node in tree.nodes],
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


def modifier_record(modifier: bpy.types.Modifier) -> dict[str, Any]:
    record = {
        "name": modifier.name,
        "type": modifier.type,
        "show_viewport": modifier.show_viewport,
        "show_render": modifier.show_render,
        "properties": editable_rna_values(modifier),
        "custom_properties": {key: json_value(modifier[key]) for key in modifier.keys()},
    }
    if modifier.type == "NODES" and modifier.node_group:
        record["node_group"] = modifier.node_group.name
        record["interface_values"] = {
            key: json_value(modifier[key]) for key in modifier.keys()
        }
    return record


def object_record(obj: bpy.types.Object) -> dict[str, Any]:
    data = obj.data
    record: dict[str, Any] = {
        "name": obj.name,
        "type": obj.type,
        "collections": [collection.name for collection in obj.users_collection],
        "location": list(obj.location),
        "rotation_euler": list(obj.rotation_euler),
        "scale": list(obj.scale),
        "modifiers": [modifier_record(modifier) for modifier in obj.modifiers],
        "material_slots": [slot.material.name if slot.material else None for slot in obj.material_slots],
        "custom_properties": {key: json_value(obj[key]) for key in obj.keys()},
    }
    if data:
        record["data"] = {"id_type": data.bl_rna.identifier, "name": data.name}
        if obj.type == "MESH":
            record["mesh_counts"] = {
                "vertices": len(data.vertices),
                "edges": len(data.edges),
                "polygons": len(data.polygons),
            }
        elif obj.type == "LIGHT":
            record["light_settings"] = editable_rna_values(data)
    return record


def material_record(material: bpy.types.Material) -> dict[str, Any]:
    return {
        "name": material.name,
        "use_nodes": material.use_nodes,
        "diffuse_color": list(material.diffuse_color),
        "surface_render_method": material.surface_render_method,
        "node_tree": node_tree_record(material.node_tree) if material.node_tree else None,
        "custom_properties": {key: json_value(material[key]) for key in material.keys()},
    }


def world_record(world: bpy.types.World) -> dict[str, Any]:
    return {
        "name": world.name,
        "use_nodes": world.use_nodes,
        "color": list(world.color),
        "node_tree": node_tree_record(world.node_tree) if world.node_tree else None,
        "custom_properties": {key: json_value(world[key]) for key in world.keys()},
    }


def image_record(image: bpy.types.Image) -> dict[str, Any]:
    return {
        "name": image.name,
        "source": image.source,
        "filepath": image.filepath,
        "packed": image.packed_file is not None,
        "size": list(image.size),
        "colorspace": image.colorspace_settings.name,
    }


def create_report() -> dict[str, Any]:
    return {
        "source_file": bpy.data.filepath,
        "blender_version": bpy.app.version_string,
        "linked_libraries": [library.filepath for library in bpy.data.libraries],
        "scenes": [
            {
                "name": scene.name,
                "frame_start": scene.frame_start,
                "frame_end": scene.frame_end,
                "render_engine": scene.render.engine,
                "world": scene.world.name if scene.world else None,
            }
            for scene in bpy.data.scenes
        ],
        "collections": [
            {
                "name": collection.name,
                "objects": [obj.name for obj in collection.objects],
                "children": [child.name for child in collection.children],
            }
            for collection in bpy.data.collections
        ],
        "objects": [object_record(obj) for obj in bpy.data.objects],
        "node_groups": [node_tree_record(tree) for tree in bpy.data.node_groups],
        "materials": [material_record(material) for material in bpy.data.materials],
        "worlds": [world_record(world) for world in bpy.data.worlds],
        "images": [image_record(image) for image in bpy.data.images],
        "texts": [text.name for text in bpy.data.texts],
        "cache_files": [cache_file.filepath for cache_file in bpy.data.cache_files],
        "volumes": [volume.filepath for volume in bpy.data.volumes],
    }


def main() -> None:
    output = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else Path("blend_audit.json")
    output.write_text(json.dumps(create_report(), indent=2, sort_keys=True), encoding="utf-8")
    print(f"Wrote Blender audit to {output.resolve()}")


if __name__ == "__main__":
    main()
