"""Standalone bpy API reconstructed from the ``Albero`` Geometry Nodes system.

The accompanying ``albero_workflow.json`` is a portable description of the
Geometry Nodes dependency closure, not a .blend library.  This module rebuilds
the node trees using only bpy, then can add a fully configured tree generator
to a fresh Blender scene.

Typical use from Blender's Text Editor or --python::

    from albero_api import create_tree
    tree = create_tree(height=17.3, parameters={
        "branch_count": 37,
        "leaf_count": 97,
        "wind_enabled": True,
    })
    # Later, change a setting without rebuilding the node networks:
    tree.set(branch_length=20.0, leaf_count=150)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping
import json

import bpy


SPEC_PATH = Path(__file__).with_name("albero_workflow.json")

# Stable, readable names for the source group's otherwise opaque socket IDs.
# Any source ID (for example ``Input_14``) is also accepted by set()/parameters.
PARAMETER_ALIASES = {
    "trunk_material": "Input_72",
    "curve_index": "Input_115",
    "trunk_resample_length": "Input_2",
    "trunk_trim": "Input_89",
    "trunk_noise_scale": "Input_4",
    "trunk_noise_detail": "Input_7",
    "trunk_noise_roughness": "Input_8",
    "trunk_noise_distortion": "Input_9",
    "trunk_noise_amount": "Input_10",
    "trunk_noise_seed": "Input_11",
    "trunk_seed": "Input_11",
    "trunk_resolution": "Input_13",
    "trunk_radius_bottom": "Input_14",
    "trunk_radius_top": "Input_15",
    "trunk_radius_base": "Input_14",
    "trunk_radius_tip": "Input_15",
    "branch_count": "Input_19",
    "branch_density": "Input_19",
    "branch_start_position": "Input_20",
    "branch_end_position": "Input_21",
    "branch_resample_length": "Input_34",
    "branch_probability": "Input_22",
    "branch_seed": "Input_23",
    "seed": "Input_23",
    "branch_length": "Input_28",
    "branch_spread": "Input_28",
    "branch_tangent": "Input_24",
    "branch_tangent_top_factor": "Input_88",
    "branch_tangent_bottom_factor": "Input_87",
    "branch_radial_distribution": "Input_25",
    "branch_randomness": "Input_26",
    "branch_handle_start": "Input_83",
    "branch_handle_end": "Input_84",
    "branch_shape": "Input_27",
    "branch_trim": "Input_85",
    "branch_radius_start": "Input_29",
    "branch_radius_end": "Input_30",
    "branch_radius": "Input_29",
    "branch_width": "Input_29",
    "branch_connection_ratio": "Input_31",
    "branch_connection_size": "Input_32",
    "branch_noise_scale": "Input_35",
    "branch_noise_detail": "Input_36",
    "branch_noise_roughness": "Input_37",
    "branch_noise_distortion": "Input_38",
    "branch_noise_amount": "Input_39",
    "branch_noise_seed": "Input_40",
    "twig_count": "Input_44",
    "twig_resample_length": "Input_55",
    "twig_length": "Input_62",
    "twig_angle": "Input_65",
    "twig_handle_start": "Input_92",
    "twig_handle_end": "Input_93",
    "twig_radial_distribution": "Input_66",
    "twig_start_position": "Input_47",
    "twig_end_position": "Input_48",
    "twig_probability": "Input_49",
    "twig_seed": "Input_50",
    "twig_radius": "Input_82",
    "twig_noise_scale": "Input_56",
    "twig_noise_detail": "Input_57",
    "twig_noise_roughness": "Input_58",
    "twig_noise_distortion": "Input_59",
    "twig_noise_amount": "Input_60",
    "twig_noise_seed": "Input_61",
    "twig_length_ratio": "Input_64",
    "leaves_enabled": "Input_69",
    "leaves": "Input_69",
    "foliage": "Input_69",
    "leaf_material": "Input_71",
    "leaf_color": "Input_71",
    "foliage_material": "Input_71",
    "leaf_count": "Input_73",
    "leaf_density": "Input_73",
    "needles_enabled": "Input_94",
    "needles": "Input_94",
    "conifer": "Input_94",
    "needle_material": "Input_97",
    "needle_color": "Input_97",
    "needle_count": "Input_98",
    "needle_density": "Input_98",
    "needle_x_scale": "Input_76",
    "needle_y_scale": "Input_77",
    "needle_angle": "Input_95",
    "needle_radial_distribution": "Input_96",
    "needle_volumize": "Input_74",
    "needle_start_position": "Input_100",
    "needle_end_position": "Input_101",
    "wind_enabled": "Input_117",
    "wind": "Input_117",
    "wind_force": "Input_116",
    "wind_angle": "Input_120",
    "bark_material": "Input_72",
    "bark": "Input_72",
    "bark_color": "Input_72",
}

_ID_COLLECTIONS = {
    "Material": "materials",
    "Image": "images",
    "Object": "objects",
    "Collection": "collections",
    "GeometryNodeTree": "node_groups",
    "ShaderNodeTree": "node_groups",
}


class WorkflowBuildError(RuntimeError):
    """Raised only when a required node or node connection cannot be rebuilt."""


def load_workflow(spec_path: str | Path = SPEC_PATH) -> dict[str, Any]:
    """Load a portable workflow export created by export_gn_workflow.py."""
    with Path(spec_path).open(encoding="utf-8") as source:
        return json.load(source)


def available_parameters(spec_path: str | Path = SPEC_PATH) -> list[dict[str, Any]]:
    """Return the master-group interface, including labels, defaults, and ranges."""
    workflow = load_workflow(spec_path)
    root = next(tree for tree in workflow["trees"] if tree["name"] == workflow["root_group"])
    aliases_by_id = {identifier: name for name, identifier in PARAMETER_ALIASES.items()}
    return [
        {**item, "alias": aliases_by_id.get(item["identifier"])}
        for item in root["interface"]
        if item["in_out"] == "INPUT"
    ]


def _resolve_reference(value: Any, groups: Mapping[str, bpy.types.NodeTree]) -> Any:
    if not isinstance(value, dict) or "$ref" not in value:
        return value
    reference = value["$ref"]
    collection_id = reference["collection"]
    name = reference["name"]
    if collection_id in {"GeometryNodeTree", "ShaderNodeTree"}:
        return groups.get(name)
    collection_name = _ID_COLLECTIONS.get(collection_id)
    return getattr(bpy.data, collection_name).get(name) if collection_name else None


def _try_set(owner: Any, name: str, value: Any) -> bool:
    """Set optional UI/RNA state without making cosmetic differences fatal."""
    try:
        setattr(owner, name, value)
        return True
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return False


def _find_socket(sockets: Any, identifier: str) -> Any:
    for socket in sockets:
        if socket.identifier == identifier:
            return socket
    return None


def _restore_mapping(node: bpy.types.Node, mapping_spec: dict[str, Any] | None) -> None:
    if not mapping_spec or not hasattr(node, "mapping"):
        return
    mapping = node.mapping
    for curve, points in zip(mapping.curves, mapping_spec["curves"]):
        while len(curve.points) < len(points):
            curve.points.new(0.0, 0.0)
        for point, point_spec in zip(curve.points, points):
            point.location = point_spec["location"]
            _try_set(point, "handle_type", point_spec["handle_type"])
    _try_set(mapping, "extend", mapping_spec["extend"])
    mapping.update()


def _restore_capture_items(node: bpy.types.Node, item_specs: list[dict[str, str]] | None) -> None:
    if item_specs is None or not hasattr(node, "capture_items"):
        return
    try:
        node.capture_items.clear()
        for item in item_specs:
            node.capture_items.new(item["data_type"], item["name"])
    except (AttributeError, TypeError, RuntimeError):
        # Some Blender versions expose a fixed single item; its default shape is
        # sufficient for this source graph, so do not reject an otherwise valid tree.
        pass


def _translated_identifier(
    tree_name: str,
    node: bpy.types.Node,
    old_identifier: str,
    interface_ids: Mapping[str, Mapping[str, str]],
    node_specs: Mapping[str, Mapping[str, Any]],
) -> str:
    """Translate source interface IDs to IDs generated by this Blender session."""
    node_spec = node_specs[node.name]
    if node.bl_idname in {"NodeGroupInput", "NodeGroupOutput"}:
        return interface_ids[tree_name].get(old_identifier, old_identifier)
    ref = node_spec["properties"].get("node_tree")
    if isinstance(ref, dict) and "$ref" in ref:
        child_name = ref["$ref"]["name"]
        return interface_ids[child_name].get(old_identifier, old_identifier)
    return old_identifier


def _node_socket(
    tree_name: str,
    node: bpy.types.Node,
    old_identifier: str,
    inputs: bool,
    interface_ids: Mapping[str, Mapping[str, str]],
    node_specs: Mapping[str, Mapping[str, Any]],
) -> Any:
    identifier = _translated_identifier(tree_name, node, old_identifier, interface_ids, node_specs)
    return _find_socket(node.inputs if inputs else node.outputs, identifier)


def build_node_system(
    spec_path: str | Path = SPEC_PATH,
    *,
    group_prefix: str = "Albero_API",
) -> dict[str, bpy.types.GeometryNodeTree]:
    """Rebuild every Geometry Nodes group in the exported dependency closure.

    Group names receive ``group_prefix`` so this is safe to call in files that
    still contain the source system.  The return mapping uses the original names.
    """
    workflow = load_workflow(spec_path)
    trees = workflow["trees"]
    groups: dict[str, bpy.types.GeometryNodeTree] = {}
    interface_ids: dict[str, dict[str, str]] = {}

    # 1. Interfaces must exist before any nested GeometryNodeGroup can expose its sockets.
    for tree_spec in trees:
        name = f"{group_prefix}::{tree_spec['name']}"
        tree = bpy.data.node_groups.new(name, tree_spec["bl_idname"])
        groups[tree_spec["name"]] = tree
        _try_set(tree, "color_tag", tree_spec["color_tag"])
        _try_set(tree, "description", tree_spec["description"])
        old_to_new = {}
        for item in tree_spec["interface"]:
            item_new = tree.interface.new_socket(
                name=item["name"], in_out=item["in_out"], socket_type=item["socket_type"]
            )
            old_to_new[item["identifier"]] = item_new.identifier
            for attribute in ("description", "default_value", "min_value", "max_value", "attribute_domain", "hide_value", "hide_in_modifier"):
                if attribute in item:
                    _try_set(item_new, attribute, item[attribute])
        interface_ids[tree_spec["name"]] = old_to_new

    # 2. Create nodes and simple scalar state.
    all_nodes: dict[str, dict[str, bpy.types.Node]] = {}
    all_specs: dict[str, dict[str, dict[str, Any]]] = {}
    for tree_spec in trees:
        tree = groups[tree_spec["name"]]
        node_map = {}
        spec_map = {}
        for node_spec in tree_spec["nodes"]:
            try:
                node = tree.nodes.new(node_spec["bl_idname"])
            except RuntimeError as error:
                raise WorkflowBuildError(
                    f"Cannot create {node_spec['bl_idname']} in {tree_spec['name']}: {error}"
                ) from error
            node.name = node_spec["name"]
            node.label = node_spec["label"]
            node.location = node_spec["location"]
            node.width = node_spec["width"]
            node.height = node_spec["height"]
            node.mute = node_spec["mute"]
            node.hide = node_spec["hide"]
            node.use_custom_color = node_spec["use_custom_color"]
            node.color = node_spec["color"]
            for property_name, value in node_spec["properties"].items():
                if property_name != "node_tree" and not (isinstance(value, dict) and "$ref" in value):
                    _try_set(node, property_name, value)
            node_map[node.name] = node
            spec_map[node.name] = node_spec
        all_nodes[tree_spec["name"]] = node_map
        all_specs[tree_spec["name"]] = spec_map

    # 3. Set nested groups, then restore socket-dependent state and frames.
    for tree_spec in trees:
        tree_name = tree_spec["name"]
        for node_name, node in all_nodes[tree_name].items():
            node_spec = all_specs[tree_name][node_name]
            reference = node_spec["properties"].get("node_tree")
            if reference:
                child = _resolve_reference(reference, groups)
                if child:
                    _try_set(node, "node_tree", child)
            _restore_capture_items(node, node_spec.get("capture_items"))
            _restore_mapping(node, node_spec.get("mapping"))
        for node_name, node in all_nodes[tree_name].items():
            parent_name = all_specs[tree_name][node_name]["parent"]
            if parent_name:
                node.parent = all_nodes[tree_name][parent_name]

    # 4. Restore unlinked input constants and all wires.  Failed wires are fatal:
    # they indicate an incompatible Blender version rather than harmless UI state.
    for tree_spec in trees:
        tree_name = tree_spec["name"]
        node_map = all_nodes[tree_name]
        spec_map = all_specs[tree_name]
        for node_name, node in node_map.items():
            for input_spec in spec_map[node_name]["inputs"]:
                if "default" not in input_spec:
                    continue
                socket = _node_socket(
                    tree_name, node, input_spec["identifier"], True, interface_ids, spec_map
                )
                if socket is None:
                    continue
                value = _resolve_reference(input_spec["default"], groups)
                if value is not None:
                    _try_set(socket, "default_value", value)
        for link_spec in tree_spec["links"]:
            source_node = node_map[link_spec["from_node"]]
            target_node = node_map[link_spec["to_node"]]
            source = _node_socket(
                tree_name, source_node, link_spec["from_socket"], False, interface_ids, spec_map
            )
            target = _node_socket(
                tree_name, target_node, link_spec["to_socket"], True, interface_ids, spec_map
            )
            if source is None or target is None:
                raise WorkflowBuildError(
                    f"Missing socket rebuilding {tree_name}: "
                    f"{link_spec['from_node']}.{link_spec['from_socket']} -> "
                    f"{link_spec['to_node']}.{link_spec['to_socket']}"
                )
            try:
                groups[tree_name].links.new(source, target)
            except RuntimeError as error:
                raise WorkflowBuildError(f"Cannot link node sockets in {tree_name}: {error}") from error
    return groups


def _new_material(name: str, color: tuple[float, float, float, float]) -> bpy.types.Material:
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = color
    return material


def make_fallback_materials(prefix: str = "Albero") -> tuple[bpy.types.Material, bpy.types.Material]:
    """Return simple bark and leaf materials for source-independent previews.

    They intentionally replace only the missing source PBR texture assets, not
    any geometric part of the recovered workflow.
    """
    bark = _new_material(f"{prefix} Bark", (0.10, 0.027, 0.008, 1.0))
    leaves = _new_material(f"{prefix} Leaves", (0.035, 0.25, 0.025, 1.0))
    return bark, leaves


def _normalize_preset_name(preset: Any) -> str | None:
    if preset is None:
        return None
    if isinstance(preset, int):
        return f"Tree_{preset:02d}"
    s = str(preset).strip()
    if not s:
        return None
    # Check if format is Tree_00..Tree_10
    digits = "".join(c for c in s if c.isdigit())
    if digits:
        try:
            val = int(digits)
            if 0 <= val <= 10:
                return f"Tree_{val:02d}"
        except ValueError:
            pass
    # Common name mapping
    low = s.lower()
    if "cypress" in low or "pine" in low or "conifer" in low or "fir" in low:
        return "Tree_00"
    if "oak" in low or "round" in low or "broad" in low:
        return "Tree_01"
    if "birch" in low or "tall" in low:
        return "Tree_02"
    return s


def _set_group_value(
    group_node: bpy.types.Node,
    old_identifier: str,
    value: Any,
    root_interface_ids: Mapping[str, str],
) -> None:
    socket_id = root_interface_ids.get(old_identifier, old_identifier)
    socket = _find_socket(group_node.inputs, socket_id)
    if socket is None:
        return

    # Convert strings to materials when assigning to a material socket
    if getattr(socket, "type", None) == "MATERIAL":
        if isinstance(value, str):
            value = bpy.data.materials.get(value) or _new_material(value, (0.10, 0.027, 0.008, 1.0))
        elif value is None:
            return

    # Handle boolean conversion
    elif getattr(socket, "type", None) == "BOOLEAN":
        if isinstance(value, str):
            value = value.lower() in ("true", "1", "yes")
        else:
            value = bool(value)

    # Handle numeric conversion safely
    elif getattr(socket, "type", None) in ("VALUE", "FLOAT"):
        try:
            value = float(value)
        except (ValueError, TypeError):
            return
    elif getattr(socket, "type", None) == "INT":
        try:
            value = int(value)
        except (ValueError, TypeError):
            return

    try:
        socket.default_value = value
    except Exception:
        pass


def _preset_values(workflow: Mapping[str, Any], preset: str | None) -> Mapping[str, Any]:
    if preset is None:
        return {}
    norm = _normalize_preset_name(preset) or preset
    if norm in workflow.get("presets", {}):
        return workflow["presets"][norm]["values"]
    # Fallback to Tree_01 if requested preset not found
    return workflow.get("presets", {}).get("Tree_01", {}).get("values", {})


@dataclass
class AlberoTree:
    """A generated tree and its private, editable Geometry Nodes wrapper."""

    object: bpy.types.Object
    modifier: bpy.types.NodesModifier
    generator_group: bpy.types.GeometryNodeTree
    master_group: bpy.types.GeometryNodeTree
    master_node: bpy.types.GeometryNodeGroup
    interface_ids: Mapping[str, str]

    def set(self, **parameters: Any) -> "AlberoTree":
        """Set readable aliases or original interface IDs on this tree instance."""
        for key, value in parameters.items():
            _set_group_value(
                self.master_node,
                PARAMETER_ALIASES.get(key, key),
                value,
                self.interface_ids,
            )
        return self


def create_tree(
    *,
    name: str = "Albero",
    height: float = 17.3,
    preset: str | None = "Tree_01",
    parameters: Mapping[str, Any] | None = None,
    bark_material: bpy.types.Material | str | None = None,
    leaf_material: bpy.types.Material | str | None = None,
    collection: bpy.types.Collection | None = None,
    group_prefix: str | None = None,
    spec_path: str | Path = SPEC_PATH,
) -> AlberoTree:
    """Create a tree generator equivalent to the source's Tree_01 wrapper.

    ``parameters`` accepts the aliases in PARAMETER_ALIASES, or source socket
    identifiers for every exposed input.  The API builds new node groups and
    never opens or links the original .blend.
    """
    prefix = group_prefix or name
    workflow = load_workflow(spec_path)
    groups = build_node_system(spec_path, group_prefix=prefix)
    master = groups[workflow["root_group"]]
    root_spec = next(tree for tree in workflow["trees"] if tree["name"] == workflow["root_group"])
    root_interface_ids = {
        item["identifier"]: item_new.identifier
        for item, item_new in zip(root_spec["interface"], master.interface.items_tree)
    }

    # The tiny wrapper is the meaningful part of source Tree_01: Curve Line -> Albero.
    generator = bpy.data.node_groups.new(f"{prefix}::Generator", "GeometryNodeTree")
    generator.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    generator.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    curve_line = generator.nodes.new("GeometryNodeCurvePrimitiveLine")
    curve_line.name = "Trunk Curve"
    curve_line.inputs["Start"].default_value = (0.0, 0.0, 0.0)
    curve_line.inputs["End"].default_value = (0.0, 0.0, height)
    master_node = generator.nodes.new("GeometryNodeGroup")
    master_node.name = "Albero"
    master_node.node_tree = master
    output = generator.nodes.new("NodeGroupOutput")
    output.is_active_output = True
    generator.links.new(curve_line.outputs["Curve"], master_node.inputs[root_interface_ids["Input_1"]])
    generator.links.new(master_node.outputs[root_interface_ids["Output_0"]], output.inputs[0])

    # Source presets are constants saved on the wrapper's Albero group node.
    for identifier, value in _preset_values(workflow, preset).items():
        value = _resolve_reference(value, groups)
        if value is not None:
            _set_group_value(master_node, identifier, value, root_interface_ids)
    if isinstance(bark_material, str):
        bark_material = bpy.data.materials.get(bark_material) or _new_material(bark_material, (0.10, 0.027, 0.008, 1.0))
    if isinstance(leaf_material, str):
        leaf_material = bpy.data.materials.get(leaf_material) or _new_material(leaf_material, (0.035, 0.25, 0.025, 1.0))
    if bark_material is None or leaf_material is None:
        fallback_bark, fallback_leaf = make_fallback_materials(prefix)
        bark_material = bark_material or fallback_bark
        leaf_material = leaf_material or fallback_leaf
    _set_group_value(master_node, "Input_72", bark_material, root_interface_ids)
    _set_group_value(master_node, "Input_71", leaf_material, root_interface_ids)

    if parameters:
        params_dict = dict(parameters)
        if "trunk_radius" in params_dict:
            tr = params_dict.pop("trunk_radius")
            params_dict.setdefault("trunk_radius_bottom", tr)
            params_dict.setdefault("trunk_radius_top", tr * 0.5)
        for key, value in params_dict.items():
            _set_group_value(master_node, PARAMETER_ALIASES.get(key, key), value, root_interface_ids)

    # The modifier's original geometry input is deliberately unused by its wrapper,
    # matching Tree_01.  A minimal curve carrier keeps the generated object natural.
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    spline = curve.splines.new("POLY")
    spline.points.add(1)
    spline.points[0].co = (0.0, 0.0, 0.0, 1.0)
    spline.points[1].co = (0.0, 0.0, height, 1.0)
    obj = bpy.data.objects.new(name, curve)
    (collection or bpy.context.collection).objects.link(obj)
    modifier = obj.modifiers.new("Albero Geometry", "NODES")
    modifier.node_group = generator
    return AlberoTree(obj, modifier, generator, master, master_node, root_interface_ids)
