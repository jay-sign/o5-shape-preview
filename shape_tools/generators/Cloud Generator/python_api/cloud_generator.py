"""Standalone recreation of the inspected Cloud Generator workflow.

This module builds the Geometry Nodes graph entirely through ``bpy``.  It does
not append, link, or otherwise depend on the source ``Clouds .blend`` asset.

Tested with Blender 5.0.1.  The generated graph intentionally preserves the
source workflow, including its two inactive legacy inputs.  The public Python
API gives those inputs unambiguous names and does not expose them as useful
controls.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import bpy


GROUP_NAME = "Cloud Generator (Rebuilt)"
MATERIAL_NAME = "Cloud (Rebuilt)"


@dataclass(frozen=True)
class CloudParameters:
    """The effective controls in the original cloud workflow.

    ``density`` controls both the number of points sampled inside the input
    mesh volume *and* the density of the final mesh-to-volume conversion.
    ``noise_displacement_scale`` drives both colour-vector displacement
    stages. ``global_offset_strength`` drives the source graph's constant
    Voronoi-colour offset; despite the add-on UI label ("V Density"), it is
    not a volume-density control.
    """

    density: float = 3500.0
    noise_displacement_scale: float = 0.16
    global_offset_strength: float = 0.5899999737739563


def _socket(
    group: bpy.types.GeometryNodeTree,
    name: str,
    in_out: str,
    socket_type: str,
    default: object | None = None,
    description: str = "",
) -> bpy.types.NodeTreeInterfaceSocket:
    """Add one group-interface socket and initialize its stable defaults."""
    socket = group.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    socket.description = description
    if default is not None:
        socket.default_value = default
    return socket


def _input(node: bpy.types.Node, name: str, value: object) -> None:
    """Set a node input by its RNA name with a useful failure mode."""
    try:
        node.inputs[name].default_value = value
    except KeyError as exc:
        raise RuntimeError(
            f"Blender {bpy.app.version_string} has no {name!r} input on "
            f"{node.bl_idname}."
        ) from exc


def _named_node(nodes: bpy.types.Nodes, node_type: str, name: str, location: tuple[float, float]):
    node = nodes.new(node_type)
    node.name = name
    node.label = ""
    node.location = location
    return node


def ensure_cloud_material(name: str = MATERIAL_NAME) -> bpy.types.Material:
    """Create (or return) the original asset's white Principled Volume material."""
    material = bpy.data.materials.get(name)
    if material is not None:
        return material

    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()

    output = tree.nodes.new("ShaderNodeOutputMaterial")
    output.name = "Material Output"
    volume = tree.nodes.new("ShaderNodeVolumePrincipled")
    volume.name = "Principled Volume"
    _input(volume, "Color", (1.0, 1.0, 1.0, 1.0))
    _input(volume, "Density", 2.0)
    _input(volume, "Anisotropy", 0.0)
    tree.links.new(volume.outputs["Volume"], output.inputs["Volume"])
    return material


def build_cloud_node_group(
    name: str = GROUP_NAME,
    *,
    material: Optional[bpy.types.Material] = None,
    replace: bool = False,
) -> bpy.types.GeometryNodeTree:
    """Build the inspected Geometry Nodes workflow without loading the asset.

    Args:
        name: Name for the generated Geometry Nodes data-block.
        material: Volume material used by the final ``Set Material`` node.
            When omitted, a recreated white Principled Volume material is used.
        replace: Remove a same-named *Geometry Nodes* group before building.
            Existing modifiers using that group must be reassigned by the caller.

    Returns:
        The fully connected Geometry Nodes group.
    """
    existing = bpy.data.node_groups.get(name)
    if existing is not None:
        if not replace:
            if existing.bl_idname != "GeometryNodeTree":
                raise TypeError(f"{name!r} already exists but is not a Geometry Nodes group.")
            return existing
        if existing.bl_idname != "GeometryNodeTree":
            raise TypeError(f"{name!r} already exists but is not a Geometry Nodes group.")
        bpy.data.node_groups.remove(existing)

    material = material or ensure_cloud_material()
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    group.description = (
        "Standalone bpy reconstruction of the inspected Clouds G workflow. "
        "Two legacy controls are intentionally left inactive to match the source."
    )

    # The source interface contained duplicate labels.  These names preserve
    # the exact behavior while making the usable controls clear in a modifier.
    _socket(group, "Geometry", "OUTPUT", "NodeSocketGeometry")
    _socket(group, "Geometry", "INPUT", "NodeSocketGeometry")
    _socket(group, "Density", "INPUT", "NodeSocketFloat", 3500.0,
            "Drives both point distribution and the final mesh-to-volume density.")
    _socket(group, "Noise Displacement Scale", "INPUT", "NodeSocketFloat", 0.16,
            "Drives both noise-colour displacement stages.")
    _socket(group, "Legacy Density 2 (inactive)", "INPUT", "NodeSocketFloat", 1.0,
            "Preserved source input. It has no links in the original workflow.")
    _socket(group, "Legacy Scale 2 (inactive)", "INPUT", "NodeSocketFloat", 0.2999999225139618,
            "Preserved source input. It has no links in the original workflow.")
    _socket(group, "Global Offset Strength", "INPUT", "NodeSocketFloat", 0.5899999737739563,
            "Multiplier for the source graph's constant Voronoi-colour offset.")
    _socket(group, "Material", "INPUT", "NodeSocketMaterial", material,
            "Material assigned to the final volume geometry.")

    nodes = group.nodes
    links = group.links
    group_input = _named_node(nodes, "NodeGroupInput", "Group Input", (-620.0, 0.0))
    group_output = _named_node(nodes, "NodeGroupOutput", "Group Output", (2190.0, 70.0))
    group_output.is_active_output = True

    mesh_to_volume = _named_node(nodes, "GeometryNodeMeshToVolume", "Mesh to Volume", (-400.0, 120.0))
    _input(mesh_to_volume, "Density", 1.0)
    _input(mesh_to_volume, "Voxel Size", 0.1)
    _input(mesh_to_volume, "Interior Band Width", 0.2)

    distribute = _named_node(nodes, "GeometryNodeDistributePointsInVolume", "Distribute Points in Volume", (-190.0, 120.0))
    _input(distribute, "Density", 3500.0)
    _input(distribute, "Seed", 101)
    _input(distribute, "Spacing", (0.3, 0.3, 0.3))
    _input(distribute, "Threshold", 0.1)

    set_position_1 = _named_node(nodes, "GeometryNodeSetPosition", "Set Position", (50.0, 120.0))
    noise_1 = _named_node(nodes, "ShaderNodeTexNoise", "Noise Texture", (-275.0, -180.0))
    noise_1.noise_dimensions = "3D"
    noise_1.normalize = False
    _input(noise_1, "Scale", 2.8)
    _input(noise_1, "Detail", 2.0)
    _input(noise_1, "Roughness", 0.5)
    _input(noise_1, "Lacunarity", 2.0)
    _input(noise_1, "Distortion", 0.34)
    noise_offset_1 = _named_node(nodes, "ShaderNodeVectorMath", "Vector Math", (-60.0, -150.0))
    noise_offset_1.operation = "SCALE"
    _input(noise_offset_1, "Scale", 0.16)

    set_position_2 = _named_node(nodes, "GeometryNodeSetPosition", "Set Position.001", (360.0, 120.0))
    position = _named_node(nodes, "GeometryNodeInputPosition", "Position", (30.0, -360.0))
    voronoi = _named_node(nodes, "ShaderNodeTexVoronoi", "Voronoi Texture", (230.0, -356.0))
    voronoi.voronoi_dimensions = "3D"
    voronoi.feature = "F1"
    voronoi.distance = "EUCLIDEAN"
    _input(voronoi, "Scale", 1.2)
    _input(voronoi, "Randomness", 1.0)
    negate = _named_node(nodes, "ShaderNodeMath", "Math.001", (500.0, -356.0))
    negate.operation = "MULTIPLY"
    _input(negate, "Value_001", -1.0)
    global_strength = _named_node(nodes, "ShaderNodeMath", "Math", (670.0, -250.0))
    global_strength.operation = "MULTIPLY"
    _input(global_strength, "Value", 0.5)
    _input(global_strength, "Value_001", 0.5899999737739563)
    position_offset = _named_node(nodes, "ShaderNodeVectorMath", "Vector Math.001", (830.0, -80.0))
    position_offset.operation = "SCALE"
    _input(position_offset, "Scale", 0.1)

    points_to_volume = _named_node(nodes, "GeometryNodePointsToVolume", "Points to Volume", (620.0, 120.0))
    _input(points_to_volume, "Density", 1.0)
    _input(points_to_volume, "Voxel Size", 0.1)
    _input(points_to_volume, "Radius", 0.2)
    volume_to_mesh = _named_node(nodes, "GeometryNodeVolumeToMesh", "Volume to Mesh", (940.0, 120.0))
    _input(volume_to_mesh, "Voxel Size", 0.10000002384185791)
    _input(volume_to_mesh, "Threshold", 0.1)
    _input(volume_to_mesh, "Adaptivity", 0.0)

    set_position_3 = _named_node(nodes, "GeometryNodeSetPosition", "Set Position.002", (1280.0, 120.0))
    noise_2 = _named_node(nodes, "ShaderNodeTexNoise", "Noise Texture.001", (1622.0, -131.0))
    noise_2.noise_dimensions = "3D"
    noise_2.normalize = False
    _input(noise_2, "Scale", 2.299999713897705)
    _input(noise_2, "Detail", 3.9000000953674316)
    _input(noise_2, "Roughness", 0.5)
    _input(noise_2, "Lacunarity", 6.0)
    _input(noise_2, "Distortion", 0.0)
    noise_offset_2 = _named_node(nodes, "ShaderNodeVectorMath", "Vector Math.002", (1810.0, -40.0))
    noise_offset_2.operation = "SCALE"
    _input(noise_offset_2, "Scale", 0.2999999225139618)
    mesh_to_volume_2 = _named_node(nodes, "GeometryNodeMeshToVolume", "Mesh to Volume.001", (1680.0, 120.0))
    _input(mesh_to_volume_2, "Density", 1.0)
    _input(mesh_to_volume_2, "Voxel Size", 0.10000002384185791)
    _input(mesh_to_volume_2, "Interior Band Width", 0.2)
    set_material = _named_node(nodes, "GeometryNodeSetMaterial", "Set Material", (1940.0, 120.0))
    _input(set_material, "Material", material)

    # Exact source graph topology, retained in the same functional order.
    links.new(group_input.outputs["Geometry"], mesh_to_volume.inputs["Mesh"])
    links.new(mesh_to_volume.outputs["Volume"], distribute.inputs["Volume"])
    links.new(group_input.outputs["Density"], distribute.inputs["Density"])
    links.new(distribute.outputs["Points"], set_position_1.inputs["Geometry"])
    links.new(noise_1.outputs["Color"], noise_offset_1.inputs["Vector"])
    links.new(group_input.outputs["Noise Displacement Scale"], noise_offset_1.inputs["Scale"])
    links.new(noise_offset_1.outputs["Vector"], set_position_1.inputs["Offset"])
    links.new(set_position_1.outputs["Geometry"], set_position_2.inputs["Geometry"])
    links.new(position.outputs["Position"], position_offset.inputs["Vector"])
    # Intentionally no link to Voronoi Vector: the source uses its default
    # coordinate (0, 0, 0), therefore emitting one constant colour vector.
    links.new(voronoi.outputs["Color"], negate.inputs["Value"])
    links.new(negate.outputs["Value"], global_strength.inputs["Value"])
    links.new(group_input.outputs["Global Offset Strength"], global_strength.inputs["Value_001"])
    links.new(global_strength.outputs["Value"], position_offset.inputs["Scale"])
    links.new(position_offset.outputs["Vector"], set_position_2.inputs["Offset"])
    links.new(set_position_2.outputs["Geometry"], points_to_volume.inputs["Points"])
    links.new(points_to_volume.outputs["Volume"], volume_to_mesh.inputs["Volume"])
    links.new(volume_to_mesh.outputs["Mesh"], set_position_3.inputs["Geometry"])
    links.new(noise_2.outputs["Color"], noise_offset_2.inputs["Vector"])
    links.new(group_input.outputs["Noise Displacement Scale"], noise_offset_2.inputs["Scale"])
    links.new(noise_offset_2.outputs["Vector"], set_position_3.inputs["Offset"])
    links.new(set_position_3.outputs["Geometry"], mesh_to_volume_2.inputs["Mesh"])
    links.new(group_input.outputs["Density"], mesh_to_volume_2.inputs["Density"])
    links.new(mesh_to_volume_2.outputs["Volume"], set_material.inputs["Geometry"])
    links.new(group_input.outputs["Material"], set_material.inputs["Material"])
    links.new(set_material.outputs["Geometry"], group_output.inputs["Geometry"])

    return group


def _interface_input(group: bpy.types.GeometryNodeTree, name: str) -> bpy.types.NodeTreeInterfaceSocket:
    for item in group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == name:
            return item
    raise KeyError(f"Input {name!r} not found in node group {group.name!r}.")


def set_cloud_parameters(
    modifier: bpy.types.NodesModifier,
    parameters: CloudParameters,
    *,
    material: Optional[bpy.types.Material] = None,
) -> None:
    """Set the generated group modifier from a typed parameter object."""
    group = modifier.node_group
    if group is None:
        raise ValueError("The modifier has no node group.")
    for name, value in (
        ("Density", parameters.density),
        ("Noise Displacement Scale", parameters.noise_displacement_scale),
        ("Global Offset Strength", parameters.global_offset_strength),
    ):
        modifier[_interface_input(group, name).identifier] = value
    if material is not None:
        modifier[_interface_input(group, "Material").identifier] = material


def add_cloud_modifier(
    obj: bpy.types.Object,
    parameters: CloudParameters = CloudParameters(),
    *,
    material: Optional[bpy.types.Material] = None,
    name: str = GROUP_NAME,
    modifier_name: str = "Cloud Generator",
) -> bpy.types.NodesModifier:
    """Attach an independent rebuilt cloud system to a mesh object.

    This is the normal high-level entry point.  It creates/reuses only the
    group and material data blocks made by this module, then assigns parameters
    through interface identifiers (not brittle ``Socket_#`` names).
    """
    if obj.type != "MESH":
        raise TypeError(f"Cloud conversion requires a mesh object, got {obj.type!r}.")
    material = material or ensure_cloud_material()
    group = build_cloud_node_group(name, material=material)
    modifier = obj.modifiers.new(modifier_name, "NODES")
    modifier.node_group = group
    set_cloud_parameters(modifier, parameters, material=material)
    return modifier


__all__ = [
    "CloudParameters",
    "GROUP_NAME",
    "MATERIAL_NAME",
    "add_cloud_modifier",
    "build_cloud_node_group",
    "ensure_cloud_material",
    "set_cloud_parameters",
]
