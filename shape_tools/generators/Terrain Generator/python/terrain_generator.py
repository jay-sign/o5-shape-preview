"""Standalone, reusable recreation of the inspected terrain generator.

The API deliberately creates fresh Blender datablocks; it neither appends from
nor otherwise requires the source .blend.  When the extracted image assets are
provided, the generated Geometry Nodes and material logic reproduce the
recoverable source workflow using Blender's native fields and shader nodes.

Designed for Blender 5.0 (the version used for the inspection).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

import bpy


Color = tuple[float, float, float, float]
PathLike = str | Path


@dataclass(frozen=True)
class TerrainConfig:
    """Controls exposed by the original Geometry Nodes wrapper."""

    seed: int = 11
    vertices_x: int = 512
    vertices_y: int = 512
    subdivision: int = 0
    size_x: float = 4.0
    size_y: float = 4.0
    scale: float = 0.68
    detail: float = 15.0
    terrain_level: float = 0.4
    ground_level: float = 0.16
    crater_peaks: float = 1.0
    mountain_height: float = 0.0
    rocky_surface: float = 0.0
    terraces: float = 0.0

    def validate(self) -> None:
        if not 2 <= self.vertices_x <= 1000 or not 2 <= self.vertices_y <= 1000:
            raise ValueError("vertices_x and vertices_y must be in [2, 1000].")
        if not 0 <= self.subdivision <= 6:
            raise ValueError("subdivision must be in [0, 6].")
        if not 0.0 <= self.detail <= 15.0:
            raise ValueError("detail must be in [0, 15].")
        if not 0.0 <= self.mountain_height <= 10.0:
            raise ValueError("mountain_height must be in [0, 10].")
        if not 0.0 <= self.rocky_surface <= 0.1:
            raise ValueError("rocky_surface must be in [0, 0.1].")
        if not 0.0 <= self.terraces <= 1.0:
            raise ValueError("terraces must be in [0, 1].")


@dataclass(frozen=True)
class TerrainMaterialConfig:
    """Parameters exposed by the original terrain shader group instance."""

    rock_strength: float = 0.09
    rock_scale: float = 25.0
    grass_scale: float = 5.0
    rock_color: Color = (1.0, 0.4207128882, 0.2090924233, 1.0)
    grass_color: Color = (0.7596703768, 0.9430019855, 0.2465709150, 1.0)
    grass_covered: float = 0.0

    def validate(self) -> None:
        if not 0.0 <= self.rock_strength <= 0.3:
            raise ValueError("rock_strength must be in [0, 0.3].")
        if self.rock_scale < 1.0:
            raise ValueError("rock_scale must be at least 1.")
        if self.grass_scale < 1.0:
            raise ValueError("grass_scale must be at least 1.")
        if not 0.0 <= self.grass_covered <= 0.3:
            raise ValueError("grass_covered must be in [0, 0.3].")


@dataclass(frozen=True)
class TerrainTexturePaths:
    """Optional texture dependencies for the reconstructed shader.

    Supplying no paths still creates a valid material, but it cannot match the
    original PBR appearance.  ``from_directory`` targets the exported asset
    names produced by ``tools/extract_packed_images.py`` for this project.
    """

    rock_displacement: Optional[PathLike] = None
    rock_albedo: Optional[PathLike] = None
    rock_roughness: Optional[PathLike] = None
    grass_albedo: Optional[PathLike] = None
    grass_roughness: Optional[PathLike] = None
    grass_normal: Optional[PathLike] = None
    environment_hdr: Optional[PathLike] = None

    @classmethod
    def from_directory(cls, directory: PathLike) -> "TerrainTexturePaths":
        root = Path(directory)
        return cls(
            rock_displacement=root / "rock_face_03_disp_4k.png",
            rock_albedo=root / "rock_face_03_diff.png",
            rock_roughness=root / "rock_face_03_rough.png",
            grass_albedo=root / "grass_03_Albedo.jpg",
            grass_roughness=root / "grass_03_Roughness.jpg",
            grass_normal=root / "grass_03_Normal.jpg",
            environment_hdr=root / "forest.exr",
        )


def _replace_or_create_node_group(name: str, tree_type: str, replace: bool) -> bpy.types.NodeTree:
    existing = bpy.data.node_groups.get(name)
    if existing:
        if not replace:
            raise ValueError(f"Node group {name!r} already exists; pass replace=True to rebuild it.")
        bpy.data.node_groups.remove(existing)
    return bpy.data.node_groups.new(name, tree_type)


def _replace_or_create_material(name: str, replace: bool) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing:
        if not replace:
            raise ValueError(f"Material {name!r} already exists; pass replace=True to rebuild it.")
        bpy.data.materials.remove(existing)
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.node_tree.nodes.clear()
    return material


def _new_input(
    tree: bpy.types.NodeTree,
    name: str,
    socket_type: str,
    default: object,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
) -> bpy.types.NodeTreeInterfaceSocket:
    socket = tree.interface.new_socket(name=name, in_out="INPUT", socket_type=socket_type)
    socket.default_value = default
    if minimum is not None:
        socket.min_value = minimum
    if maximum is not None:
        socket.max_value = maximum
    return socket


def _set_ramp(node: bpy.types.ShaderNodeValToRGB, elements: Iterable[tuple[float, Color]], interpolation: str) -> None:
    ramp = node.color_ramp
    for element in list(ramp.elements)[2:]:
        ramp.elements.remove(element)
    entries = list(elements)
    if len(entries) < 2:
        raise ValueError("A color ramp needs at least two elements.")
    while len(ramp.elements) < len(entries):
        ramp.elements.new(0.5)
    for element, (position, color) in zip(ramp.elements, entries):
        element.position = position
        element.color = color
    ramp.interpolation = interpolation


def _color(value: float) -> Color:
    return (value, value, value, 1.0)


def _new_mix(nodes: bpy.types.Nodes, name: str, blend_type: str = "MIX") -> bpy.types.ShaderNodeMix:
    node = nodes.new("ShaderNodeMix")
    node.name = node.label = name
    node.data_type = "RGBA"
    node.blend_type = blend_type
    node.clamp_factor = True
    return node


def _socket_by_identifier(sockets: bpy.types.NodeInputs | bpy.types.NodeOutputs, identifier: str) -> bpy.types.NodeSocket:
    """Find a socket by RNA identifier (``Node.inputs[...]`` uses display names)."""
    for socket in sockets:
        if socket.identifier == identifier:
            return socket
    raise KeyError(f"Socket identifier {identifier!r} is not present.")


def _mix_input(node: bpy.types.ShaderNodeMix, identifier: str) -> bpy.types.NodeSocket:
    return _socket_by_identifier(node.inputs, identifier)


def _mix_output(node: bpy.types.ShaderNodeMix) -> bpy.types.NodeSocket:
    return _socket_by_identifier(node.outputs, "Result_Color")


def _load_image(path: Optional[PathLike], colorspace: str) -> Optional[bpy.types.Image]:
    if path is None:
        return None
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Texture file does not exist: {resolved}")
    image = bpy.data.images.load(str(resolved), check_existing=True)
    image.colorspace_settings.name = colorspace
    return image


def _new_image_texture(
    nodes: bpy.types.Nodes,
    name: str,
    path: Optional[PathLike],
    colorspace: str,
) -> bpy.types.ShaderNodeTexImage:
    node = nodes.new("ShaderNodeTexImage")
    node.name = node.label = name
    node.interpolation = "Linear"
    node.projection = "FLAT"
    node.image = _load_image(path, colorspace)
    if node.image is None:
        node.label = f"{name} (no texture supplied)"
    return node


def create_terrain_geometry_group(
    name: str = "Terrain Generator",
    *,
    material: Optional[bpy.types.Material] = None,
    replace: bool = False,
) -> bpy.types.GeometryNodeTree:
    """Build the source terrain's Geometry Nodes graph from first principles."""
    tree = _replace_or_create_node_group(name, "GeometryNodeTree", replace)
    nodes, links = tree.nodes, tree.links

    tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    _new_input(tree, "Seed", "NodeSocketInt", 1)
    _new_input(tree, "Vertices X", "NodeSocketInt", 500, 2, 1000)
    _new_input(tree, "Vertices Y", "NodeSocketInt", 500, 2, 1000)
    _new_input(tree, "Subdivision", "NodeSocketInt", 0, 0, 6)
    _new_input(tree, "Size X", "NodeSocketFloat", 4.0, 0.0)
    _new_input(tree, "Size Y", "NodeSocketFloat", 4.0, 0.0)
    _new_input(tree, "Scale", "NodeSocketFloat", 0.68, -1000.0, 1000.0)
    _new_input(tree, "Detail", "NodeSocketFloat", 15.0, 0.0, 15.0)
    _new_input(tree, "Terrain Level", "NodeSocketFloat", 0.4)
    _new_input(tree, "Ground Level", "NodeSocketFloat", 0.0)
    _new_input(tree, "Crater-Peaks", "NodeSocketFloat", 1.0, -10.0, 10.0)
    _new_input(tree, "Mt Height", "NodeSocketFloat", 0.0, 0.0, 10.0)
    _new_input(tree, "Rocky Surface", "NodeSocketFloat", 0.0, 0.0, 0.1)
    _new_input(tree, "Terraces", "NodeSocketFloat", 1.0, 0.0, 1.0)

    group_in = nodes.new("NodeGroupInput")
    group_in.name = "Terrain Controls"
    group_in.location = (-1400, 500)
    group_out = nodes.new("NodeGroupOutput")
    group_out.name = "Terrain Output"
    group_out.is_active_output = True
    group_out.location = (1180, 300)

    grid = nodes.new("GeometryNodeMeshGrid")
    grid.name = grid.label = "Terrain Grid"
    grid.location = (-1000, 720)
    links.new(group_in.outputs["Size X"], grid.inputs["Size X"])
    links.new(group_in.outputs["Size Y"], grid.inputs["Size Y"])
    links.new(group_in.outputs["Vertices X"], grid.inputs["Vertices X"])
    links.new(group_in.outputs["Vertices Y"], grid.inputs["Vertices Y"])

    subdivision_limit = nodes.new("ShaderNodeClamp")
    subdivision_limit.name = subdivision_limit.label = "Subdivision Limit"
    subdivision_limit.location = (-1000, 880)
    subdivision_limit.inputs["Min"].default_value = 0.0
    subdivision_limit.inputs["Max"].default_value = 11.0
    links.new(group_in.outputs["Subdivision"], subdivision_limit.inputs["Value"])

    subdivide = nodes.new("GeometryNodeSubdivideMesh")
    subdivide.name = subdivide.label = "Optional Subdivision"
    subdivide.location = (-760, 720)
    links.new(grid.outputs["Mesh"], subdivide.inputs["Mesh"])
    links.new(subdivision_limit.outputs["Result"], subdivide.inputs["Level"])

    position = nodes.new("GeometryNodeInputPosition")
    position.name = position.label = "Position"
    position.location = (-1380, 100)
    rocky_coordinate_noise = nodes.new("ShaderNodeTexNoise")
    rocky_coordinate_noise.name = rocky_coordinate_noise.label = "Rocky Coordinate Noise"
    rocky_coordinate_noise.location = (-1380, -40)
    rocky_coordinate_noise.noise_dimensions = "3D"
    rocky_coordinate_noise.noise_type = "MULTIFRACTAL"
    rocky_coordinate_noise.inputs["Scale"].default_value = 3.3899998665
    rocky_coordinate_noise.inputs["Detail"].default_value = 15.0

    coordinate_mix = _new_mix(nodes, "Rocky Coordinate Blend", "SCREEN")
    coordinate_mix.location = (-1110, 70)
    links.new(group_in.outputs["Rocky Surface"], _mix_input(coordinate_mix, "Factor_Float"))
    links.new(position.outputs["Position"], _mix_input(coordinate_mix, "A_Color"))
    links.new(rocky_coordinate_noise.outputs["Fac"], _mix_input(coordinate_mix, "B_Color"))

    primary_noise = nodes.new("ShaderNodeTexNoise")
    primary_noise.name = primary_noise.label = "Primary Terrain Noise"
    primary_noise.location = (-820, 70)
    primary_noise.noise_dimensions = "4D"
    primary_noise.noise_type = "FBM"
    primary_noise.inputs["Roughness"].default_value = 0.5
    primary_noise.inputs["Lacunarity"].default_value = 2.0
    primary_noise.inputs["Distortion"].default_value = 0.0
    links.new(_mix_output(coordinate_mix), primary_noise.inputs["Vector"])
    links.new(group_in.outputs["Seed"], primary_noise.inputs["W"])
    links.new(group_in.outputs["Scale"], primary_noise.inputs["Scale"])
    links.new(group_in.outputs["Detail"], primary_noise.inputs["Detail"])

    secondary_noise = nodes.new("ShaderNodeTexNoise")
    secondary_noise.name = secondary_noise.label = "Secondary Terrain Noise"
    secondary_noise.location = (-820, -210)
    secondary_noise.noise_dimensions = "3D"
    secondary_noise.noise_type = "FBM"
    secondary_noise.inputs["Scale"].default_value = 3.5
    secondary_noise.inputs["Detail"].default_value = 15.0

    passthrough = nodes.new("ShaderNodeMath")
    passthrough.name = passthrough.label = "Secondary Noise"
    passthrough.location = (-590, -210)
    passthrough.operation = "ADD"
    passthrough.inputs[0].default_value = 0.0
    links.new(secondary_noise.outputs["Fac"], passthrough.inputs[1])

    mountain_offset = nodes.new("ShaderNodeMath")
    mountain_offset.name = mountain_offset.label = "Mountain Height Offset"
    mountain_offset.location = (-390, -210)
    mountain_offset.operation = "SUBTRACT"
    links.new(passthrough.outputs["Value"], mountain_offset.inputs[0])
    links.new(group_in.outputs["Mt Height"], mountain_offset.inputs[1])

    height_mix = _new_mix(nodes, "Terrain Noise Screen", "SCREEN")
    height_mix.location = (-390, 70)
    _mix_input(height_mix, "Factor_Float").default_value = 0.0666666627
    links.new(primary_noise.outputs["Fac"], _mix_input(height_mix, "A_Color"))
    links.new(mountain_offset.outputs["Value"], _mix_input(height_mix, "B_Color"))

    height_passthrough = nodes.new("ShaderNodeMath")
    height_passthrough.name = height_passthrough.label = "Terrain Height"
    height_passthrough.location = (-160, 70)
    height_passthrough.operation = "ADD"
    height_passthrough.inputs[1].default_value = 0.0
    links.new(_mix_output(height_mix), height_passthrough.inputs[0])

    low_ramp = nodes.new("ShaderNodeValToRGB")
    low_ramp.name = low_ramp.label = "Lowland Mask"
    low_ramp.location = (30, 220)
    _set_ramp(low_ramp, [(0.0, _color(0.0)), (0.459090829, _color(1.0))], "LINEAR")

    mid_ramp = nodes.new("ShaderNodeValToRGB")
    mid_ramp.name = mid_ramp.label = "Midland Mask"
    mid_ramp.location = (30, 70)
    _set_ramp(mid_ramp, [(0.459090829, _color(0.0)), (0.636363864, _color(0.9051787853))], "LINEAR")

    high_ramp = nodes.new("ShaderNodeValToRGB")
    high_ramp.name = high_ramp.label = "Peak Mask"
    high_ramp.location = (30, -90)
    _set_ramp(high_ramp, [(0.636363864, _color(0.0)), (1.0, _color(1.0))], "LINEAR")
    for ramp in (low_ramp, mid_ramp, high_ramp):
        links.new(height_passthrough.outputs["Value"], ramp.inputs["Fac"])

    low_height = _new_mix(nodes, "Ground to Terrain", "MIX")
    low_height.location = (270, 220)
    links.new(low_ramp.outputs["Color"], _mix_input(low_height, "Factor_Float"))
    links.new(group_in.outputs["Ground Level"], _mix_input(low_height, "A_Color"))
    links.new(group_in.outputs["Terrain Level"], _mix_input(low_height, "B_Color"))

    mid_height = _new_mix(nodes, "Midland Height", "MIX")
    mid_height.location = (490, 120)
    _mix_input(mid_height, "B_Color").default_value = _color(0.9529872537)
    links.new(mid_ramp.outputs["Color"], _mix_input(mid_height, "Factor_Float"))
    links.new(_mix_output(low_height), _mix_input(mid_height, "A_Color"))

    peak_height = _new_mix(nodes, "Peak Height", "MIX")
    peak_height.location = (710, 10)
    links.new(high_ramp.outputs["Color"], _mix_input(peak_height, "Factor_Float"))
    links.new(_mix_output(mid_height), _mix_input(peak_height, "A_Color"))
    links.new(group_in.outputs["Crater-Peaks"], _mix_input(peak_height, "B_Color"))

    terraces = nodes.new("ShaderNodeRGBCurve")
    terraces.name = terraces.label = "Terrace Profile"
    terraces.location = (920, 40)
    profile = terraces.mapping.curves[3]
    for x, y in (
        (0.5363636613, 0.4249999821),
        (0.6136363149, 0.4937498569),
        (0.6681818366, 0.6374999881),
        (0.7636362910, 0.6374997497),
        (0.8227272630, 0.7500001788),
        (0.8909090757, 0.7812500596),
    ):
        profile.points.new(x, y)
    terraces.mapping.update()
    links.new(group_in.outputs["Terraces"], terraces.inputs["Fac"])
    links.new(_mix_output(peak_height), terraces.inputs["Color"])

    combine = nodes.new("ShaderNodeCombineXYZ")
    combine.name = combine.label = "Height Offset"
    combine.location = (1120, 70)
    links.new(terraces.outputs["Color"], combine.inputs["Z"])

    set_position = nodes.new("GeometryNodeSetPosition")
    set_position.name = set_position.label = "Displace Terrain"
    set_position.location = (-520, 720)
    links.new(subdivide.outputs["Mesh"], set_position.inputs["Geometry"])
    links.new(combine.outputs["Vector"], set_position.inputs["Offset"])

    shade_smooth = nodes.new("GeometryNodeSetShadeSmooth")
    shade_smooth.name = shade_smooth.label = "Shade Smooth"
    shade_smooth.location = (-260, 720)
    shade_smooth.domain = "FACE"
    shade_smooth.inputs["Shade Smooth"].default_value = True
    links.new(set_position.outputs["Geometry"], shade_smooth.inputs["Geometry"])

    set_material = nodes.new("GeometryNodeSetMaterial")
    set_material.name = set_material.label = "Terrain Material"
    set_material.location = (0, 720)
    set_material.inputs["Material"].default_value = material
    links.new(shade_smooth.outputs["Geometry"], set_material.inputs["Geometry"])
    links.new(set_material.outputs["Geometry"], group_out.inputs["Geometry"])

    return tree


def create_terrain_shader_group(
    textures: TerrainTexturePaths = TerrainTexturePaths(),
    name: str = "Terrain Shader",
    *,
    replace: bool = False,
) -> bpy.types.ShaderNodeTree:
    """Build the recoverable layered rock/grass shader logic."""
    tree = _replace_or_create_node_group(name, "ShaderNodeTree", replace)
    nodes, links = tree.nodes, tree.links

    tree.interface.new_socket(name="Displacement", in_out="OUTPUT", socket_type="NodeSocketVector")
    tree.interface.new_socket(name="Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    _new_input(tree, "Rock Strength", "NodeSocketFloat", 0.09, 0.0, 0.3)
    _new_input(tree, "Rock Scale", "NodeSocketFloat", 1.0, 1.0)
    _new_input(tree, "Grass Scale", "NodeSocketFloat", 10.0, 1.0)
    _new_input(tree, "Rock Color", "NodeSocketColor", (1.0, 0.4825481772, 0.3289639652, 1.0))
    _new_input(tree, "Grass Color", "NodeSocketColor", (0.8460381031, 0.9430891275, 0.2086004317, 1.0))
    _new_input(tree, "Grass Covered", "NodeSocketFloat", 0.0, 0.0, 0.3)

    group_in = nodes.new("NodeGroupInput")
    group_in.name = "Material Controls"
    group_in.location = (-1200, -40)
    group_out = nodes.new("NodeGroupOutput")
    group_out.name = "Material Output"
    group_out.is_active_output = True
    group_out.location = (1040, 110)

    # Rock branch: generated coordinates feed displacement, color, and roughness.
    rock_coord = nodes.new("ShaderNodeTexCoord")
    rock_coord.name = rock_coord.label = "Rock Coordinates"
    rock_coord.location = (-1200, 430)
    rock_mapping = nodes.new("ShaderNodeMapping")
    rock_mapping.name = rock_mapping.label = "Rock Scale"
    rock_mapping.location = (-1010, 430)
    links.new(rock_coord.outputs["Generated"], rock_mapping.inputs["Vector"])
    links.new(group_in.outputs["Rock Scale"], rock_mapping.inputs["Scale"])
    rock_vector = nodes.new("NodeReroute")
    rock_vector.location = (-820, 430)
    links.new(rock_mapping.outputs["Vector"], rock_vector.inputs["Input"])

    rock_displacement = _new_image_texture(nodes, "Rock Displacement", textures.rock_displacement, "Non-Color")
    rock_displacement.location = (-620, 560)
    rock_albedo = _new_image_texture(nodes, "Rock Albedo", textures.rock_albedo, "sRGB")
    rock_albedo.location = (-620, 410)
    rock_roughness = _new_image_texture(nodes, "Rock Roughness", textures.rock_roughness, "Non-Color")
    rock_roughness.location = (-620, 260)
    for texture in (rock_displacement, rock_albedo, rock_roughness):
        links.new(rock_vector.outputs["Output"], texture.inputs["Vector"])

    displacement_mix = _new_mix(nodes, "Rock Displacement Mix")
    displacement_mix.location = (-390, 560)
    _mix_input(displacement_mix, "Factor_Float").default_value = 0.5166666508
    _mix_input(displacement_mix, "B_Color").default_value = _color(0.6028310061)
    links.new(rock_displacement.outputs["Color"], _mix_input(displacement_mix, "A_Color"))
    displacement = nodes.new("ShaderNodeDisplacement")
    displacement.name = displacement.label = "Rock Displacement"
    displacement.location = (-160, 560)
    displacement.space = "OBJECT"
    displacement.inputs["Midlevel"].default_value = 0.0
    links.new(_mix_output(displacement_mix), displacement.inputs["Height"])
    links.new(group_in.outputs["Rock Strength"], displacement.inputs["Scale"])
    links.new(displacement.outputs["Displacement"], group_out.inputs["Displacement"])

    rock_color_ramp = nodes.new("ShaderNodeValToRGB")
    rock_color_ramp.name = rock_color_ramp.label = "Rock Albedo Mask"
    rock_color_ramp.location = (-390, 410)
    _set_ramp(rock_color_ramp, [(0.0, _color(0.0)), (1.0, _color(1.0))], "LINEAR")
    links.new(rock_albedo.outputs["Color"], rock_color_ramp.inputs["Fac"])
    rock_color_mix = _new_mix(nodes, "Rock Tint")
    rock_color_mix.location = (-160, 390)
    _mix_input(rock_color_mix, "A_Color").default_value = (0.0, 0.0, 0.0, 1.0)
    links.new(rock_color_ramp.outputs["Color"], _mix_input(rock_color_mix, "Factor_Float"))
    links.new(group_in.outputs["Rock Color"], _mix_input(rock_color_mix, "B_Color"))
    rock_bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    rock_bsdf.name = rock_bsdf.label = "Rock BSDF"
    rock_bsdf.location = (100, 380)
    links.new(_mix_output(rock_color_mix), rock_bsdf.inputs["Base Color"])
    links.new(rock_roughness.outputs["Color"], rock_bsdf.inputs["Roughness"])

    # Grass branch: the source uses a normal map only here (the rock normal node
    # existed but had no image and no downstream connection, so it is omitted).
    grass_coord = nodes.new("ShaderNodeTexCoord")
    grass_coord.name = grass_coord.label = "Grass Coordinates"
    grass_coord.location = (-1200, -260)
    grass_mapping = nodes.new("ShaderNodeMapping")
    grass_mapping.name = grass_mapping.label = "Grass Scale"
    grass_mapping.location = (-1010, -260)
    links.new(grass_coord.outputs["Generated"], grass_mapping.inputs["Vector"])
    links.new(group_in.outputs["Grass Scale"], grass_mapping.inputs["Scale"])
    grass_vector = nodes.new("NodeReroute")
    grass_vector.location = (-820, -260)
    links.new(grass_mapping.outputs["Vector"], grass_vector.inputs["Input"])

    grass_albedo = _new_image_texture(nodes, "Grass Albedo", textures.grass_albedo, "sRGB")
    grass_albedo.location = (-620, -140)
    grass_roughness = _new_image_texture(nodes, "Grass Roughness", textures.grass_roughness, "Non-Color")
    grass_roughness.location = (-620, -290)
    grass_normal = _new_image_texture(nodes, "Grass Normal", textures.grass_normal, "Non-Color")
    grass_normal.location = (-620, -440)
    for texture in (grass_albedo, grass_roughness, grass_normal):
        links.new(grass_vector.outputs["Output"], texture.inputs["Vector"])

    grass_color_ramp = nodes.new("ShaderNodeValToRGB")
    grass_color_ramp.name = grass_color_ramp.label = "Grass Albedo Mask"
    grass_color_ramp.location = (-390, -140)
    _set_ramp(grass_color_ramp, [(0.0, _color(0.0)), (0.954545498, _color(1.0))], "LINEAR")
    links.new(grass_albedo.outputs["Color"], grass_color_ramp.inputs["Fac"])
    grass_color_mix = _new_mix(nodes, "Grass Tint")
    grass_color_mix.location = (-160, -140)
    _mix_input(grass_color_mix, "A_Color").default_value = (0.0, 0.0, 0.0, 1.0)
    links.new(grass_color_ramp.outputs["Color"], _mix_input(grass_color_mix, "Factor_Float"))
    links.new(group_in.outputs["Grass Color"], _mix_input(grass_color_mix, "B_Color"))
    grass_normal_map = nodes.new("ShaderNodeNormalMap")
    grass_normal_map.name = grass_normal_map.label = "Grass Normal Map"
    grass_normal_map.location = (-160, -420)
    links.new(grass_normal.outputs["Color"], grass_normal_map.inputs["Color"])
    grass_bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    grass_bsdf.name = grass_bsdf.label = "Grass BSDF"
    grass_bsdf.location = (100, -140)
    grass_bsdf.inputs["Specular IOR Level"].default_value = 0.0
    links.new(_mix_output(grass_color_mix), grass_bsdf.inputs["Base Color"])
    links.new(grass_roughness.outputs["Color"], grass_bsdf.inputs["Roughness"])
    links.new(grass_normal_map.outputs["Normal"], grass_bsdf.inputs["Normal"])

    normal = nodes.new("ShaderNodeNewGeometry")
    normal.name = normal.label = "Surface Normal"
    normal.location = (100, -500)
    normal_z = nodes.new("ShaderNodeSeparateXYZ")
    normal_z.name = normal_z.label = "Surface Slope"
    normal_z.location = (290, -500)
    links.new(normal.outputs["Normal"], normal_z.inputs["Vector"])
    slope_ramp = nodes.new("ShaderNodeValToRGB")
    slope_ramp.name = slope_ramp.label = "Grass by Slope"
    slope_ramp.location = (470, -500)
    _set_ramp(slope_ramp, [(0.0, _color(0.4922944307)), (1.0, _color(0.9645918608))], "EASE")
    links.new(normal_z.outputs["Z"], slope_ramp.inputs["Fac"])
    grass_coverage = nodes.new("ShaderNodeMath")
    grass_coverage.name = grass_coverage.label = "Grass Coverage"
    grass_coverage.location = (680, -440)
    grass_coverage.operation = "ADD"
    links.new(slope_ramp.outputs["Color"], grass_coverage.inputs[0])
    links.new(group_in.outputs["Grass Covered"], grass_coverage.inputs[1])
    mix_shader = nodes.new("ShaderNodeMixShader")
    mix_shader.name = mix_shader.label = "Rock / Grass"
    mix_shader.location = (850, 90)
    links.new(grass_coverage.outputs["Value"], mix_shader.inputs[0])
    links.new(rock_bsdf.outputs["BSDF"], mix_shader.inputs[1])
    links.new(grass_bsdf.outputs["BSDF"], mix_shader.inputs[2])
    links.new(mix_shader.outputs["Shader"], group_out.inputs["Shader"])

    return tree


def create_terrain_material(
    textures: TerrainTexturePaths = TerrainTexturePaths(),
    config: TerrainMaterialConfig = TerrainMaterialConfig(),
    name: str = "Terrain Material",
    *,
    replace: bool = False,
) -> bpy.types.Material:
    """Create the material and configure the exported shader-group inputs."""
    config.validate()
    shader_group_name = f"{name} Shader"
    shader_group = create_terrain_shader_group(textures, shader_group_name, replace=replace)
    material = _replace_or_create_material(name, replace)
    nodes, links = material.node_tree.nodes, material.node_tree.links
    output = nodes.new("ShaderNodeOutputMaterial")
    output.name = output.label = "Material Output"
    output.location = (320, 0)
    group = nodes.new("ShaderNodeGroup")
    group.name = group.label = "Terrain Shader"
    group.location = (0, 0)
    group.node_tree = shader_group
    group.inputs["Rock Strength"].default_value = config.rock_strength
    group.inputs["Rock Scale"].default_value = config.rock_scale
    group.inputs["Grass Scale"].default_value = config.grass_scale
    group.inputs["Rock Color"].default_value = config.rock_color
    group.inputs["Grass Color"].default_value = config.grass_color
    group.inputs["Grass Covered"].default_value = config.grass_covered
    links.new(group.outputs["Shader"], output.inputs["Surface"])
    links.new(group.outputs["Displacement"], output.inputs["Displacement"])
    return material


def apply_terrain_config(modifier: bpy.types.NodesModifier, config: TerrainConfig) -> None:
    """Set Geometry Nodes modifier inputs by stable interface identifier."""
    config.validate()
    group = modifier.node_group
    if group is None:
        raise ValueError("The modifier has no node group.")
    values = {
        "Seed": config.seed,
        "Vertices X": config.vertices_x,
        "Vertices Y": config.vertices_y,
        "Subdivision": config.subdivision,
        "Size X": config.size_x,
        "Size Y": config.size_y,
        "Scale": config.scale,
        "Detail": config.detail,
        "Terrain Level": config.terrain_level,
        "Ground Level": config.ground_level,
        "Crater-Peaks": config.crater_peaks,
        "Mt Height": config.mountain_height,
        "Rocky Surface": config.rocky_surface,
        "Terraces": config.terraces,
    }
    for item in group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name in values:
            modifier[item.identifier] = values[item.name]


def create_terrain_object(
    config: TerrainConfig = TerrainConfig(),
    textures: TerrainTexturePaths = TerrainTexturePaths(),
    material_config: TerrainMaterialConfig = TerrainMaterialConfig(),
    name: str = "Terrain",
    *,
    collection: Optional[bpy.types.Collection] = None,
    replace: bool = False,
) -> bpy.types.Object:
    """Create an independent mesh object with the rebuilt node workflow."""
    config.validate()
    collection = collection or bpy.context.collection
    existing = bpy.data.objects.get(name)
    if existing:
        if not replace:
            raise ValueError(f"Object {name!r} already exists; pass replace=True to rebuild it.")
        bpy.data.objects.remove(existing, do_unlink=True)

    material = create_terrain_material(textures, material_config, f"{name} Material", replace=replace)
    group = create_terrain_geometry_group(f"{name} Geometry", material=material, replace=replace)
    mesh = bpy.data.meshes.new(f"{name} Source Mesh")
    object_ = bpy.data.objects.new(name, mesh)
    collection.objects.link(object_)
    modifier = object_.modifiers.new("Terrain Geometry", "NODES")
    modifier.node_group = group
    apply_terrain_config(modifier, config)
    return object_


def create_environment_world(
    environment_hdr: PathLike,
    strength: float = 0.84,
    name: str = "Terrain Environment",
    *,
    replace: bool = False,
) -> bpy.types.World:
    """Optionally recreate the source HDR environment without its .blend."""
    existing = bpy.data.worlds.get(name)
    if existing:
        if not replace:
            raise ValueError(f"World {name!r} already exists; pass replace=True to rebuild it.")
        bpy.data.worlds.remove(existing)
    world = bpy.data.worlds.new(name)
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputWorld")
    output.location = (280, 0)
    background = nodes.new("ShaderNodeBackground")
    background.location = (0, 0)
    background.inputs["Strength"].default_value = strength
    texture = nodes.new("ShaderNodeTexEnvironment")
    texture.location = (-260, 0)
    texture.image = _load_image(environment_hdr, "Linear Rec.709")
    links.new(texture.outputs["Color"], background.inputs["Color"])
    links.new(background.outputs["Background"], output.inputs["Surface"])
    return world


def add_source_style_suns(
    collection: Optional[bpy.types.Collection] = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Add the two Sun lights found in the inspected scene.

    They are kept separate from the generator because lighting is presentation
    context, not a dependency of the Geometry Nodes system itself.
    """
    collection = collection or bpy.context.collection
    specifications = (
        ("Terrain Key Sun", (-2.2324357033, -0.6196561456, 0.5285798311), (-1.0790340900, -0.7900891900, 3.5993366241), (1.0, 0.9341, 0.6876), 15.0),
        ("Terrain Fill Sun", (-3.0178091526, -0.8258225918, 0.8045898676), (-0.3893591166, -0.8134093881, 3.9883396626), (0.9963, 1.0, 0.9368), 1.2460000515),
    )
    result = []
    for name, location, rotation, color, energy in specifications:
        light = bpy.data.lights.new(name, "SUN")
        light.color = color
        light.energy = energy
        object_ = bpy.data.objects.new(name, light)
        object_.location = location
        object_.rotation_euler = rotation
        collection.objects.link(object_)
        result.append(object_)
    return tuple(result)  # type: ignore[return-value]
