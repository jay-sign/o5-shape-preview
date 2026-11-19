"""
Midsummer Knoll: Anime Hero Tree at High Noon
AAA-Quality Procedural 3D Environment for Blender 5.0

Implements the complete design from design.md:
- Drumlin-shaped meadow knoll with single-source elevation function & expansive rolling meadow skirts
- Hero Anime Camphor/Oak Tree (6.8m height, 6.8m canopy spread, 7 organic canopy clumps, normal-smoothed NPR foliage)
- Weathered Cedar Bench with Forgotten Straw Boater Hat (crimson grosgrain ribbon & trailing tails)
- Ancient Limestone Root-Anchor Boulder with Xanthoria lichen, wrapped by tree root
- Multi-tier Understory Flora: Dense turf clumps, wind-swept tall fescue, scarlet poppies (with green stems & dark centers), golden dandelions, fluffy seed clocks, white clover mats
- Monumental Cumulus Cloud Tower (Nyuudougumo) rising high on the horizon (Peak Z = +54m)
- Sky Dome 3-stop gradient in World Shader (#10356C -> #2478AF -> #97D9CA)
- High-Noon SSW 68.0° Solar Gold (5800K) lighting rig
- Hero 28mm camera framed with generous ~20% sky headroom and golden-ratio staging
"""

import os
import bpy
import bmesh
import math
import random
from mathutils import Vector, Euler, Matrix, Quaternion
import shape_tools as st

# ==============================================================================
# 1. CONSTANTS & COLOR PALETTE
# ==============================================================================
RANDOM_SEED = 42
random.seed(RANDOM_SEED)

def hex_to_rgba(hex_str, alpha=1.0):
    hex_str = hex_str.lstrip('#')
    r = int(hex_str[0:2], 16) / 255.0
    g = int(hex_str[2:4], 16) / 255.0
    b = int(hex_str[4:6], 16) / 255.0
    def srgb_to_linear(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), alpha)

# Lighting Vector (Sun from SSW at 68° elevation)
SUN_ELEVATION_RAD = math.radians(68.0)
SUN_AZIMUTH_RAD = math.radians(215.0)
SUN_DIR = Vector((
    math.cos(SUN_ELEVATION_RAD) * math.sin(SUN_AZIMUTH_RAD),
    -math.cos(SUN_ELEVATION_RAD) * math.cos(SUN_AZIMUTH_RAD),
    math.sin(SUN_ELEVATION_RAD)
)).normalized()

# ==============================================================================
# 2. SINGLE-SOURCE TERRAIN ELEVATION & TOPOGRAPHY
# ==============================================================================
def get_terrain_z(x, y):
    """
    Deterministic single-source of ground elevation.
    Knoll crest reaches Z = +4.20m at (X=0, Y=0).
    Transitions into expansive rolling meadow grasslands with perimeter skirts.
    """
    dx = x / 6.60
    dy = y / 8.00
    dist_sq = dx * dx + dy * dy
    knoll_profile = 4.20 * math.exp(-0.38 * (dist_sq ** 1.02))

    # Gentle undulating meadow hills in the distance
    undulation = (
        0.35 * math.sin(x * 0.08 + y * 0.06) +
        0.28 * math.cos(x * 0.07 - y * 0.09) +
        0.14 * math.sin(x * 0.18 - y * 0.14)
    )
    blend_weight = 1.0 - math.exp(-0.45 * dist_sq)
    z = knoll_profile + blend_weight * undulation

    # Perimeter anti-float skirt at outer edges (r > 42m)
    r_world = math.hypot(x, y)
    if r_world > 42.0:
        skirt_t = (r_world - 42.0) / 18.0
        skirt_t = min(1.0, skirt_t)
        z -= skirt_t * 2.50

    # Winding path subtle indentation
    if -15.0 <= y <= 1.5:
        t = (y + 14.0) / 14.5
        t = max(0.0, min(1.0, t))
        path_x = (1-t)**3 * (-3.2) + 3*(1-t)**2*t * (-2.2) + 3*(1-t)*t**2 * (-0.7) + t**3 * (0.3)
        dist_to_path = abs(x - path_x)
        if dist_to_path < 1.10:
            path_dent = 0.035 * (1.0 - (dist_to_path / 1.10) ** 2)
            z -= path_dent

    return z

def get_path_factor(x, y):
    """Returns 0.0 (off path) to 1.0 (center of dirt path)."""
    if -15.0 <= y <= 2.0:
        t = (y + 14.0) / 14.5
        t = max(0.0, min(1.0, t))
        path_x = (1-t)**3 * (-3.2) + 3*(1-t)**2*t * (-2.2) + 3*(1-t)*t**2 * (-0.7) + t**3 * (0.3)
        dist_to_path = abs(x - path_x)
        if dist_to_path < 0.95:
            return max(0.0, 1.0 - (dist_to_path / 0.95))
    return 0.0

# ==============================================================================
# 3. SHADER & NPR MATERIAL BUILDERS
# ==============================================================================
def create_anime_leaf_material():
    mat = bpy.data.materials.new(name="M_Anime_Leaf_Hero")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (850, 0)

    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (550, 0)
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    bsdf.inputs["Subsurface Weight"].default_value = 0.45
    bsdf.inputs["Subsurface Radius"].default_value = (0.8, 1.0, 0.2)
    bsdf.inputs["Subsurface Scale"].default_value = 0.50

    # 4-Stop Cel Ramp for Leaf Foliage (Luminous Anime Greens)
    ramp = nodes.new(type="ShaderNodeValToRGB")
    ramp.location = (150, 100)
    ramp.color_ramp.interpolation = 'LINEAR'
    
    # Stop 0: Saturated Viridian Shadow (#1A6A46)
    ramp.color_ramp.elements[0].position = 0.16
    ramp.color_ramp.elements[0].color = hex_to_rgba("#1A6A46")
    # Stop 1: Rich Forest Midtone (#289856)
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = hex_to_rgba("#289856")
    # Stop 2: Vibrant Anime Emerald (#4CD370)
    elem2 = ramp.color_ramp.elements.new(0.68)
    elem2.color = hex_to_rgba("#4CD370")
    # Stop 3: Sunlit Radiant Chartreuse (#CAF844)
    elem3 = ramp.color_ramp.elements.new(0.85)
    elem3.color = hex_to_rgba("#CAF844")

    geom = nodes.new(type="ShaderNodeNewGeometry")
    geom.location = (-550, 100)

    sun_dot = nodes.new(type="ShaderNodeVectorMath")
    sun_dot.operation = 'DOT_PRODUCT'
    sun_dot.location = (-350, 100)
    sun_dot.inputs[1].default_value = SUN_DIR

    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    tex_coord.location = (-550, -150)

    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.location = (-350, -150)
    noise.inputs["Scale"].default_value = 3.5
    noise.inputs["Detail"].default_value = 2.0
    noise.inputs["Roughness"].default_value = 0.3

    math_noise_scale = nodes.new(type="ShaderNodeMath")
    math_noise_scale.operation = 'MULTIPLY'
    math_noise_scale.location = (-150, -150)
    math_noise_scale.inputs[1].default_value = 0.08

    math_combine = nodes.new(type="ShaderNodeMath")
    math_combine.operation = 'ADD'
    math_combine.location = (-150, 100)

    map_range = nodes.new(type="ShaderNodeMapRange")
    map_range.location = (0, 100)
    map_range.inputs["From Min"].default_value = -0.5
    map_range.inputs["From Max"].default_value = 0.90
    map_range.inputs["To Min"].default_value = 0.0
    map_range.inputs["To Max"].default_value = 1.0

    bsdf.inputs["Emission Color"].default_value = hex_to_rgba("#328E5C")
    bsdf.inputs["Emission Strength"].default_value = 0.18

    links.new(geom.outputs["Normal"], sun_dot.inputs[0])
    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], math_noise_scale.inputs[0])
    links.new(sun_dot.outputs["Value"], math_combine.inputs[0])
    links.new(math_noise_scale.outputs["Value"], math_combine.inputs[1])
    links.new(math_combine.outputs["Value"], map_range.inputs["Value"])
    links.new(map_range.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat

def create_anime_bark_material():
    mat = bpy.data.materials.new(name="M_Anime_Bark_Trunk")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (800, 0)

    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (550, 0)
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Specular IOR Level"].default_value = 0.05

    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    tex_coord.location = (-600, 0)

    mapping = nodes.new(type="ShaderNodeMapping")
    mapping.location = (-400, 0)
    mapping.inputs["Scale"].default_value = (1.5, 1.5, 5.0)

    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.location = (-200, 0)
    noise.inputs["Scale"].default_value = 3.5
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Roughness"].default_value = 0.55

    # 3-Stop Bark Cel Ramp (Sun-baked warm fawn and chestnut)
    ramp = nodes.new(type="ShaderNodeValToRGB")
    ramp.location = (0, 0)
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = hex_to_rgba("#523626") # Dark chestnut
    ramp.color_ramp.elements[1].position = 0.65
    ramp.color_ramp.elements[1].color = hex_to_rgba("#765644") # Main bark
    elem2 = ramp.color_ramp.elements.new(0.85)
    elem2.color = hex_to_rgba("#A5826D") # Warm fawn highlight

    mix_moss = nodes.new(type="ShaderNodeMix")
    mix_moss.data_type = 'RGBA'
    mix_moss.location = (250, 0)
    mix_moss.inputs["Factor"].default_value = 0.22
    mix_moss.inputs["B"].default_value = hex_to_rgba("#5F8526")

    links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], mix_moss.inputs["A"])
    links.new(mix_moss.outputs["Result"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat

def create_anime_terrain_material():
    mat = bpy.data.materials.new(name="M_Anime_Grass_Meadow")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (900, 0)

    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (650, 0)
    bsdf.inputs["Roughness"].default_value = 0.75
    bsdf.inputs["Specular IOR Level"].default_value = 0.10

    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    tex_coord.location = (-600, 100)

    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.location = (-400, 100)
    noise.inputs["Scale"].default_value = 2.8
    noise.inputs["Detail"].default_value = 2.0

    grass_ramp = nodes.new(type="ShaderNodeValToRGB")
    grass_ramp.location = (-150, 100)
    grass_ramp.color_ramp.elements[0].position = 0.25
    grass_ramp.color_ramp.elements[0].color = hex_to_rgba("#2E7E2C") # Lush emerald grass
    grass_ramp.color_ramp.elements[1].position = 0.80
    grass_ramp.color_ramp.elements[1].color = hex_to_rgba("#83DA3E") # Sunlit meadow green

    dirt_noise = nodes.new(type="ShaderNodeTexNoise")
    dirt_noise.location = (-150, -200)
    dirt_noise.inputs["Scale"].default_value = 8.0
    dirt_noise.inputs["Detail"].default_value = 3.0

    dirt_ramp = nodes.new(type="ShaderNodeValToRGB")
    dirt_ramp.location = (100, -200)
    dirt_ramp.color_ramp.elements[0].position = 0.3
    dirt_ramp.color_ramp.elements[0].color = hex_to_rgba("#946638") # Warm rich ochre dirt
    dirt_ramp.color_ramp.elements[1].position = 0.7
    dirt_ramp.color_ramp.elements[1].color = hex_to_rgba("#C8975F") # Sunlit sandy earth

    mix_path = nodes.new(type="ShaderNodeMix")
    mix_path.data_type = 'RGBA'
    mix_path.location = (350, 0)

    attr = nodes.new(type="ShaderNodeAttribute")
    attr.location = (100, 0)
    attr.attribute_name = "path_mask"

    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    links.new(tex_coord.outputs["Object"], dirt_noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], grass_ramp.inputs["Fac"])
    links.new(dirt_noise.outputs["Fac"], dirt_ramp.inputs["Fac"])
    links.new(grass_ramp.outputs["Color"], mix_path.inputs["A"])
    links.new(dirt_ramp.outputs["Color"], mix_path.inputs["B"])
    links.new(attr.outputs["Fac"], mix_path.inputs["Factor"])
    links.new(mix_path.outputs["Result"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat

def create_anime_grass_blade_material():
    mat = bpy.data.materials.new(name="M_Anime_Grass_Blades")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (700, 0)

    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (450, 0)
    bsdf.inputs["Roughness"].default_value = 0.60
    bsdf.inputs["Specular IOR Level"].default_value = 0.15
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Radius"].default_value = (0.7, 1.0, 0.2)

    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    tex_coord.location = (-500, 0)

    sep_xyz = nodes.new(type="ShaderNodeSeparateXYZ")
    sep_xyz.location = (-300, 0)

    map_range = nodes.new(type="ShaderNodeMapRange")
    map_range.location = (-100, 0)
    map_range.inputs["From Min"].default_value = 0.0
    map_range.inputs["From Max"].default_value = 0.40

    ramp = nodes.new(type="ShaderNodeValToRGB")
    ramp.location = (150, 0)
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = hex_to_rgba("#1C5226") # Dark base
    ramp.color_ramp.elements[1].position = 0.60
    ramp.color_ramp.elements[1].color = hex_to_rgba("#4CAF38") # Mid green
    elem2 = ramp.color_ramp.elements.new(0.90)
    elem2.color = hex_to_rgba("#BEF24C") # Radiant tip

    links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    links.new(sep_xyz.outputs["Z"], map_range.inputs["Value"])
    links.new(map_range.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat

def create_anime_rock_material():
    mat = bpy.data.materials.new(name="M_Anime_Limestone_Rock")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (700, 0)

    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (450, 0)
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Specular IOR Level"].default_value = 0.10

    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    tex_coord.location = (-600, 0)

    voronoi = nodes.new(type="ShaderNodeTexVoronoi")
    voronoi.location = (-350, -100)
    voronoi.inputs["Scale"].default_value = 14.0

    lichen_ramp = nodes.new(type="ShaderNodeValToRGB")
    lichen_ramp.location = (-100, -100)
    lichen_ramp.color_ramp.interpolation = 'CONSTANT'
    lichen_ramp.color_ramp.elements[0].position = 0.68
    lichen_ramp.color_ramp.elements[0].color = (0, 0, 0, 0)
    lichen_ramp.color_ramp.elements[1].position = 0.69
    lichen_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)

    mix_lichen = nodes.new(type="ShaderNodeMix")
    mix_lichen.data_type = 'RGBA'
    mix_lichen.location = (200, 0)
    mix_lichen.inputs["A"].default_value = hex_to_rgba("#8E98A2") # Chalky limestone grey
    mix_lichen.inputs["B"].default_value = hex_to_rgba("#E87E20") # Vivid orange Xanthoria lichen

    links.new(tex_coord.outputs["Object"], voronoi.inputs["Vector"])
    links.new(voronoi.outputs["Distance"], lichen_ramp.inputs["Fac"])
    links.new(lichen_ramp.outputs["Color"], mix_lichen.inputs["Factor"])
    links.new(mix_lichen.outputs["Result"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat

def create_anime_bench_materials():
    mat_wood = bpy.data.materials.new(name="M_Anime_Cedar_Bench")
    nodes = mat_wood.node_tree.nodes
    links = mat_wood.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (400, 0)
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (150, 0)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba("#B8AD9E") # Silver-grey cedar
    bsdf.inputs["Roughness"].default_value = 0.72
    bsdf.inputs["Specular IOR Level"].default_value = 0.15
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    mat_iron = bpy.data.materials.new(name="M_Anime_Cast_Iron")
    nodes = mat_iron.node_tree.nodes
    links = mat_iron.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (400, 0)
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (150, 0)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba("#28343C") # Dark iron
    bsdf.inputs["Roughness"].default_value = 0.40
    bsdf.inputs["Metallic"].default_value = 0.85
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat_wood, mat_iron

def create_anime_hat_materials():
    mat_straw = bpy.data.materials.new(name="M_Anime_Straw_Hat")
    nodes = mat_straw.node_tree.nodes
    links = mat_straw.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (400, 0)
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (150, 0)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba("#F8E082") # Golden wheat straw
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    mat_ribbon = bpy.data.materials.new(name="M_Anime_Crimson_Ribbon")
    nodes = mat_ribbon.node_tree.nodes
    links = mat_ribbon.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (400, 0)
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (150, 0)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba("#D82626") # Crimson red
    bsdf.inputs["Roughness"].default_value = 0.35
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat_straw, mat_ribbon

def create_anime_cloud_material():
    mat = bpy.data.materials.new(name="M_Anime_Cloud_NPR")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    out_node.location = (1000, 0)

    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (720, 0)
    bsdf.inputs["Roughness"].default_value = 0.95
    bsdf.inputs["Specular IOR Level"].default_value = 0.0

    geom = nodes.new(type="ShaderNodeNewGeometry")
    geom.location = (-750, 200)

    sun_dot = nodes.new(type="ShaderNodeVectorMath")
    sun_dot.operation = 'DOT_PRODUCT'
    sun_dot.location = (-500, 200)
    sun_dot.inputs[1].default_value = SUN_DIR

    sep_norm = nodes.new(type="ShaderNodeSeparateXYZ")
    sep_norm.location = (-500, 50)

    math_sun_weight = nodes.new(type="ShaderNodeMath")
    math_sun_weight.operation = 'MULTIPLY'
    math_sun_weight.location = (-300, 200)
    math_sun_weight.inputs[1].default_value = 0.35

    math_z_weight = nodes.new(type="ShaderNodeMath")
    math_z_weight.operation = 'MULTIPLY'
    math_z_weight.location = (-300, 50)
    math_z_weight.inputs[1].default_value = 0.65

    math_norm_blend = nodes.new(type="ShaderNodeMath")
    math_norm_blend.operation = 'ADD'
    math_norm_blend.location = (-100, 150)

    tex_coord = nodes.new(type="ShaderNodeTexCoord")
    tex_coord.location = (-750, -150)

    noise = nodes.new(type="ShaderNodeTexNoise")
    noise.location = (-500, -150)
    noise.inputs["Scale"].default_value = 0.15
    noise.inputs["Detail"].default_value = 2.0
    noise.inputs["Roughness"].default_value = 0.4

    math_noise_mult = nodes.new(type="ShaderNodeMath")
    math_noise_mult.operation = 'MULTIPLY'
    math_noise_mult.location = (-300, -150)
    math_noise_mult.inputs[1].default_value = 0.15

    math_total = nodes.new(type="ShaderNodeMath")
    math_total.operation = 'ADD'
    math_total.location = (100, 100)

    dot_map = nodes.new(type="ShaderNodeMapRange")
    dot_map.location = (250, 100)
    dot_map.inputs["From Min"].default_value = -0.10
    dot_map.inputs["From Max"].default_value = 0.75
    dot_map.inputs["To Min"].default_value = 0.0
    dot_map.inputs["To Max"].default_value = 1.0

    # 4-Stop Painterly Anime Cloud Cel Ramp (Luminous Makoto Shinkai Clouds)
    ramp = nodes.new(type="ShaderNodeValToRGB")
    ramp.location = (450, 0)
    ramp.color_ramp.interpolation = 'LINEAR'
    # Stop 0: Base Deep Lilac/Lavender (#7686B2)
    ramp.color_ramp.elements[0].position = 0.08
    ramp.color_ramp.elements[0].color = hex_to_rgba("#7686B2")
    # Stop 1: Mid Soft Periwinkle Blue (#98B8E0)
    ramp.color_ramp.elements[1].position = 0.28
    ramp.color_ramp.elements[1].color = hex_to_rgba("#98B8E0")
    # Stop 2: Soft Cerulean Transition (#CCE4F6)
    elem2 = ramp.color_ramp.elements.new(0.50)
    elem2.color = hex_to_rgba("#CCE4F6")
    # Stop 3: Sunlit Radiant Solar Cream Crest (#FFFDF6)
    elem3 = ramp.color_ramp.elements.new(0.70)
    elem3.color = hex_to_rgba("#FFFDF6")

    bsdf.inputs["Emission Color"].default_value = hex_to_rgba("#CCE4F6")
    bsdf.inputs["Emission Strength"].default_value = 0.35

    links.new(geom.outputs["Normal"], sun_dot.inputs[0])
    links.new(geom.outputs["Normal"], sep_norm.inputs["Vector"])
    links.new(sun_dot.outputs["Value"], math_sun_weight.inputs[0])
    links.new(sep_norm.outputs["Z"], math_z_weight.inputs[0])
    links.new(math_sun_weight.outputs["Value"], math_norm_blend.inputs[0])
    links.new(math_z_weight.outputs["Value"], math_norm_blend.inputs[1])

    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], math_noise_mult.inputs[0])
    links.new(math_norm_blend.outputs["Value"], math_total.inputs[0])
    links.new(math_noise_mult.outputs["Value"], math_total.inputs[1])

    links.new(math_total.outputs["Value"], dot_map.inputs["Value"])
    links.new(dot_map.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    return mat

def create_flower_materials():
    # Poppy Red
    mat_poppy = bpy.data.materials.new(name="M_Anime_Poppy_Red")
    bsdf_p = mat_poppy.node_tree.nodes.get("Principled BSDF")
    bsdf_p.inputs["Base Color"].default_value = hex_to_rgba("#FA2616")
    bsdf_p.inputs["Roughness"].default_value = 0.38
    bsdf_p.inputs["Subsurface Weight"].default_value = 0.35
    bsdf_p.inputs["Subsurface Radius"].default_value = (1.0, 0.2, 0.2)

    # Poppy Center Dark
    mat_poppy_center = bpy.data.materials.new(name="M_Anime_Poppy_Center")
    bsdf_pc = mat_poppy_center.node_tree.nodes.get("Principled BSDF")
    bsdf_pc.inputs["Base Color"].default_value = hex_to_rgba("#220A0A")
    bsdf_pc.inputs["Roughness"].default_value = 0.60

    # Dandelion Yellow
    mat_dandelion = bpy.data.materials.new(name="M_Anime_Dandelion_Yellow")
    bsdf_d = mat_dandelion.node_tree.nodes.get("Principled BSDF")
    bsdf_d.inputs["Base Color"].default_value = hex_to_rgba("#FAC81E")
    bsdf_d.inputs["Roughness"].default_value = 0.45
    bsdf_d.inputs["Subsurface Weight"].default_value = 0.25

    # Seed Clock Fluffy White
    mat_seed_clock = bpy.data.materials.new(name="M_Anime_Seed_Clock")
    bsdf_s = mat_seed_clock.node_tree.nodes.get("Principled BSDF")
    bsdf_s.inputs["Base Color"].default_value = hex_to_rgba("#F8FAFB")
    bsdf_s.inputs["Roughness"].default_value = 0.85
    bsdf_s.inputs["Transmission Weight"].default_value = 0.35

    # Clover Bloom White
    mat_clover_bloom = bpy.data.materials.new(name="M_Anime_Clover_Bloom")
    bsdf_cl = mat_clover_bloom.node_tree.nodes.get("Principled BSDF")
    bsdf_cl.inputs["Base Color"].default_value = hex_to_rgba("#FAFDFC")
    bsdf_cl.inputs["Roughness"].default_value = 0.55

    # Clover Leaf Green
    mat_clover_leaf = bpy.data.materials.new(name="M_Anime_Clover_Leaf")
    bsdf_clf = mat_clover_leaf.node_tree.nodes.get("Principled BSDF")
    bsdf_clf.inputs["Base Color"].default_value = hex_to_rgba("#2E7E2C")
    bsdf_clf.inputs["Roughness"].default_value = 0.50

    # Flower Stem Green
    mat_stem = bpy.data.materials.new(name="M_Anime_Flower_Stem")
    bsdf_st = mat_stem.node_tree.nodes.get("Principled BSDF")
    bsdf_st.inputs["Base Color"].default_value = hex_to_rgba("#388E3C")
    bsdf_st.inputs["Roughness"].default_value = 0.50

    return {
        "poppy": mat_poppy,
        "poppy_center": mat_poppy_center,
        "dandelion": mat_dandelion,
        "seed_clock": mat_seed_clock,
        "clover_bloom": mat_clover_bloom,
        "clover_leaf": mat_clover_leaf,
        "stem": mat_stem,
    }

# ==============================================================================
# 4. EXPANSIVE TERRAIN & KNOLL GENERATOR
# ==============================================================================
def build_terrain_mesh(collection):
    size_x = 100.0
    size_y = 100.0
    res_x = 150
    res_y = 150

    bm = bmesh.new()
    verts = []
    for j in range(res_y):
        y = -50.0 + (j / (res_y - 1)) * size_y
        row = []
        for i in range(res_x):
            x = -50.0 + (i / (res_x - 1)) * size_x
            z = get_terrain_z(x, y)
            v = bm.verts.new((x, y, z))
            row.append(v)
        verts.append(row)

    bm.verts.ensure_lookup_table()

    for j in range(res_y - 1):
        for i in range(res_x - 1):
            v1 = verts[j][i]
            v2 = verts[j][i + 1]
            v3 = verts[j + 1][i + 1]
            v4 = verts[j + 1][i]
            bm.faces.new((v1, v2, v3, v4))

    color_lay = bm.loops.layers.color.new("path_mask")
    for face in bm.faces:
        for loop in face.loops:
            v_pos = loop.vert.co
            p_val = get_path_factor(v_pos.x, v_pos.y)
            loop[color_lay] = (p_val, p_val, p_val, 1.0)

    for face in bm.faces:
        face.smooth = True

    mesh = bpy.data.meshes.new("Terrain_Knoll_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Terrain_Midsummer_Knoll", mesh)
    collection.objects.link(obj)

    mat = create_anime_terrain_material()
    obj.data.materials.append(mat)

    return obj

# ==============================================================================
# 5. HERO ANIME TREE GENERATOR (ORGANIC TRUNK & 7 CLOUD-FOLIAGE CLUMPS)
# ==============================================================================
def build_hero_anime_tree(collection):
    tree_base_x = 0.0
    tree_base_y = -0.20
    tree_base_z = get_terrain_z(tree_base_x, tree_base_y) # +4.20m

    # 1. ORGANIC TRUNK & BUTTRESS ROOTS
    bm = bmesh.new()
    trunk_height = 4.60
    num_rings = 18
    ring_verts = []

    for r in range(num_rings):
        t = r / (num_rings - 1)
        z = tree_base_z + t * trunk_height
        
        # Elegant organic corkscrew twist
        bend_x = tree_base_x + 0.35 * math.sin(t * math.pi * 1.1) - 0.10 * (t**2)
        bend_y = tree_base_y + 0.20 * math.sin(t * math.pi * 0.85)
        
        if t < 0.25:
            base_t = 1.0 - (t / 0.25)
            radius = 0.62 + 1.10 * (base_t ** 1.6)
        else:
            radius = 0.62 - 0.24 * (t - 0.25)

        ring = []
        num_radial = 18
        for seg in range(num_radial):
            angle = (seg / num_radial) * 2.0 * math.pi
            
            rad = radius
            if t < 0.30:
                # Strong buttress root flaring:
                # West root (reaching for anchor rock at angle ~ pi)
                w_factor = max(0.0, math.cos(angle - (math.pi * 0.95))) ** 3.5
                # South-East root (framing path/bench at angle ~ -pi/4)
                se_factor = max(0.0, math.cos(angle - (-math.pi * 0.28))) ** 3.0
                # North root
                n_factor = max(0.0, math.cos(angle - (math.pi * 0.55))) ** 3.0
                
                base_strength = (1.0 - t/0.30)
                rad += base_strength * (1.40 * w_factor + 0.95 * se_factor + 0.80 * n_factor)

            vx = bend_x + rad * math.cos(angle)
            vy = bend_y + rad * math.sin(angle)
            vz = z
            
            if r == 0:
                ground_z = get_terrain_z(vx, vy)
                vz = min(vz, ground_z) - 0.25
                
            v = bm.verts.new((vx, vy, vz))
            ring.append(v)
        ring_verts.append(ring)

    for r in range(num_rings - 1):
        for seg in range(num_radial):
            next_seg = (seg + 1) % num_radial
            v1 = ring_verts[r][seg]
            v2 = ring_verts[r][next_seg]
            v3 = ring_verts[r + 1][next_seg]
            v4 = ring_verts[r + 1][seg]
            bm.faces.new((v1, v2, v3, v4))

    # Add 5 primary spreading boughs cradling the canopy clumps
    bough_configs = [
        # (angle, start_t, end_offset, b_radius)
        (math.pi * 0.15, 0.68, Vector((2.2, -0.4, 1.9)), 0.30),   # East/SE bough over bench
        (math.pi * 0.92, 0.62, Vector((-2.1, -0.3, 1.7)), 0.28),  # West bough over rock
        (math.pi * 0.50, 0.78, Vector((0.2, 1.8, 2.0)), 0.26),    # North bough
        (math.pi * 1.35, 0.82, Vector((-0.3, -1.3, 1.8)), 0.28),  # South bough
        (0.0, 0.95, Vector((0.1, 0.1, 2.2)), 0.32),               # Central apex bough
    ]

    for angle, start_t, end_offset, b_radius in bough_configs:
        center_x = tree_base_x + 0.35 * math.sin(start_t * math.pi * 1.1)
        center_y = tree_base_y + 0.20 * math.sin(start_t * math.pi * 0.85)
        start_z = tree_base_z + start_t * trunk_height

        b_rings = []
        b_steps = 7
        for step in range(b_steps):
            st_frac = step / (b_steps - 1)
            b_center = Vector((center_x, center_y, start_z)) + end_offset * st_frac
            b_center.z += 0.40 * math.sin(st_frac * math.pi) # Natural graceful arch
            
            cur_r = b_radius * (1.0 - 0.55 * st_frac)
            b_ring = []
            for b_seg in range(10):
                b_ang = (b_seg / 10) * 2.0 * math.pi
                bx = b_center.x + cur_r * math.cos(b_ang)
                by = b_center.y + cur_r * math.sin(b_ang) * 0.8
                bz = b_center.z + cur_r * math.sin(b_ang) * 0.8
                v = bm.verts.new((bx, by, bz))
                b_ring.append(v)
            b_rings.append(b_ring)

        for b_r in range(b_steps - 1):
            for b_seg in range(10):
                next_b_seg = (b_seg + 1) % 10
                v1 = b_rings[b_r][b_seg]
                v2 = b_rings[b_r][next_b_seg]
                v3 = b_rings[b_r + 1][next_b_seg]
                v4 = b_rings[b_r + 1][b_seg]
                bm.faces.new((v1, v2, v3, v4))

    for face in bm.faces:
        face.smooth = True

    trunk_mesh = bpy.data.meshes.new("Hero_Tree_Trunk_Mesh")
    bm.to_mesh(trunk_mesh)
    bm.free()

    trunk_obj = bpy.data.objects.new("Hero_Tree_Trunk", trunk_mesh)
    collection.objects.link(trunk_obj)
    trunk_mat = create_anime_bark_material()
    trunk_obj.data.materials.append(trunk_mat)

    # 2. CANOPY FOLIAGE CLUMPS (7 Primary Volumetric Ghibli NPR Masses with Custom Normals)
    # Scaled to reach Tree Apex Z = +11.0m (Total height = 6.8m)
    canopy_clumps = [
        ("Clump_A_Apex", Vector((0.1, 0.1, 5.6)), 2.10, 2.10, 1.55),
        ("Clump_B_MidEast", Vector((2.2, -0.4, 4.6)), 2.30, 2.10, 1.60),
        ("Clump_C_MidWest", Vector((-2.0, -0.2, 4.4)), 2.20, 2.05, 1.50),
        ("Clump_D_LowWest", Vector((-2.6, -0.8, 3.5)), 1.95, 1.80, 1.40),
        ("Clump_E_LowEast", Vector((2.5, -0.8, 3.6)), 2.05, 1.85, 1.45),
        ("Clump_F_BackNorth", Vector((0.2, 1.9, 4.5)), 2.30, 2.15, 1.60),
        ("Clump_G_FrontSouth", Vector((0.0, -1.3, 4.0)), 2.00, 1.85, 1.45),
    ]

    leaf_mat = create_anime_leaf_material()
    foliage_objects = []

    for name, offset, rx, ry, rz in canopy_clumps:
        clump_center = Vector((tree_base_x, tree_base_y, tree_base_z)) + offset

        bm_foliage = bmesh.new()
        
        # Build sculpted billowing foliage core from 9 interconnected organic puff lobes
        sub_lobes = [
            (Vector((0.0, 0.0, 0.0)), 1.15),
            (Vector((rx * 0.40, ry * 0.28, rz * 0.22)), 0.85),
            (Vector((-rx * 0.40, ry * 0.24, rz * 0.18)), 0.80),
            (Vector((rx * 0.24, -ry * 0.40, -rz * 0.18)), 0.78),
            (Vector((-rx * 0.28, -ry * 0.35, -rz * 0.20)), 0.75),
            (Vector((0.0, ry * 0.45, -rz * 0.12)), 0.82),
            (Vector((0.0, 0.0, rz * 0.40)), 0.90),
            (Vector((rx * 0.30, 0.0, rz * 0.25)), 0.78),
            (Vector((-rx * 0.30, 0.0, rz * 0.25)), 0.78),
        ]

        for lobe_offset, lobe_scale in sub_lobes:
            bmesh.ops.create_icosphere(
                bm_foliage,
                subdivisions=3,
                radius=lobe_scale,
                matrix=Matrix.Translation(clump_center + lobe_offset) @ Matrix.Diagonal(Vector((rx * 0.78, ry * 0.78, rz * 0.78, 1.0)))
            )

        # Procedural organic noise displacement on foliage vertices
        for v in bm_foliage.verts:
            p = v.co - clump_center
            n1 = 0.22 * math.sin(p.x * 2.6 + p.y * 2.2) + 0.18 * math.cos(p.z * 3.0)
            n2 = 0.10 * math.sin(p.x * 5.5 - p.z * 4.8)
            v.co += (v.co - clump_center).normalized() * (n1 + n2)

        for face in bm_foliage.faces:
            face.smooth = True

        foliage_mesh = bpy.data.meshes.new(f"Canopy_{name}_Mesh")
        bm_foliage.to_mesh(foliage_mesh)
        bm_foliage.free()

        # Set custom split normals pointing outward from the clump center for smooth painterly shading
        custom_normals = [(v.co - clump_center).normalized() for v in foliage_mesh.vertices]
        foliage_mesh.normals_split_custom_set_from_vertices(custom_normals)

        foliage_obj = bpy.data.objects.new(f"Canopy_{name}", foliage_mesh)
        collection.objects.link(foliage_obj)
        foliage_obj.data.materials.append(leaf_mat)

        # Add Subdivision Surface modifier for perfectly smooth, non-faceted anime contours
        subd_mod = foliage_obj.modifiers.new(name="Subsurf", type='SUBSURF')
        subd_mod.levels = 1
        subd_mod.render_levels = 1

        foliage_objects.append(foliage_obj)

    return trunk_obj, foliage_objects

# ==============================================================================
# 6. ANCHOR LIMESTONE BOULDER
# ==============================================================================
def build_anchor_boulder(collection):
    boulder_x = -1.55
    boulder_y = -1.05
    ground_z = get_terrain_z(boulder_x, boulder_y)

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)

    for v in bm.verts:
        v.co.x *= 1.65 / (2 * 1.0)
        v.co.y *= 1.35 / (2 * 1.0)
        v.co.z *= 1.25 / (2 * 1.0)
        
        # Faceted strata noise
        noise_val = 0.15 * math.sin(v.co.x * 3.8 + v.co.y * 2.8) + 0.10 * math.cos(v.co.z * 5.2)
        v.co += v.co.normalized() * noise_val

    for face in bm.faces:
        face.smooth = True

    mesh = bpy.data.meshes.new("Anchor_Boulder_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Rock_RootAnchor_Boulder", mesh)
    collection.objects.link(obj)

    obj.location = (boulder_x, boulder_y, ground_z + 0.54)
    obj.rotation_euler = (math.radians(10.0), math.radians(-12.0), math.radians(35.0))

    mat = create_anime_rock_material()
    obj.data.materials.append(mat)

    return obj

# ==============================================================================
# 7. WEATHERED CEDAR BENCH & STRAW BOATER HAT
# ==============================================================================
def build_bench_and_hat(collection):
    bench_x = 1.60
    bench_y = -1.15
    bench_yaw = math.radians(-15.0)
    ground_z = get_terrain_z(bench_x, bench_y)

    mat_wood, mat_iron = create_anime_bench_materials()
    mat_straw, mat_ribbon = create_anime_hat_materials()

    # 1. BENCH
    bm = bmesh.new()
    length = 1.55
    depth = 0.48
    seat_h = 0.50
    back_h = 0.92
    slat_thick = 0.035

    # 4 Seat slats
    num_seat_slats = 4
    slat_w = (depth - 0.06) / num_seat_slats
    for s in range(num_seat_slats):
        sy = -depth/2 + s * (slat_w + 0.015) + slat_w/2
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation(Vector((0, sy, seat_h))) @ Matrix.Diagonal(Vector((length, slat_w, slat_thick, 1.0)))
        )

    # 3 Backrest slats
    num_back_slats = 3
    back_slat_h = (back_h - seat_h - 0.08) / num_back_slats
    for s in range(num_back_slats):
        sz = seat_h + 0.08 + s * (back_slat_h + 0.018) + back_slat_h/2
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation(Vector((0, depth/2 + 0.03, sz))) @ 
                   Matrix.Rotation(math.radians(-12.0), 4, 'X') @
                   Matrix.Diagonal(Vector((length, slat_thick, back_slat_h, 1.0)))
        )

    # Cast Iron Legs
    leg_thick = 0.048
    for side_x in [-length * 0.42, length * 0.42]:
        # Front leg
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation(Vector((side_x, -depth/2 + 0.03, (seat_h - 0.20)/2))) @
                   Matrix.Diagonal(Vector((leg_thick, leg_thick, seat_h + 0.25, 1.0)))
        )
        # Back leg & backrest support
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation(Vector((side_x, depth/2 - 0.02, back_h/2))) @
                   Matrix.Diagonal(Vector((leg_thick, leg_thick, back_h + 0.25, 1.0)))
        )
        # Seat bearer
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation(Vector((side_x, 0, seat_h - 0.03))) @
                   Matrix.Diagonal(Vector((leg_thick * 1.1, depth * 0.9, leg_thick, 1.0)))
        )
        # Armrest
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation(Vector((side_x, -0.05, seat_h + 0.24))) @
                   Matrix.Diagonal(Vector((leg_thick, depth * 0.85, 0.032, 1.0)))
        )

    for face in bm.faces:
        face.smooth = True

    bench_mesh = bpy.data.meshes.new("Bench_Cedar_Mesh")
    bm.to_mesh(bench_mesh)
    bm.free()

    bench_obj = bpy.data.objects.new("Prop_Weathered_Bench", bench_mesh)
    collection.objects.link(bench_obj)
    bench_obj.location = (bench_x, bench_y, ground_z)
    bench_obj.rotation_euler = (0, 0, bench_yaw)
    bench_obj.data.materials.append(mat_wood)

    # 2. STRAW BOATER HAT (HERO NARRATIVE PROP ON BENCH SEAT)
    seat_top_z = ground_z + seat_h + slat_thick / 2.0
    
    hat_bench_offset = Vector((0.25, 0.02, 0.0))
    hat_bench_offset.rotate(Euler((0, 0, bench_yaw)))
    hat_world_x = bench_x + hat_bench_offset.x
    hat_world_y = bench_y + hat_bench_offset.y
    hat_world_z = seat_top_z + 0.005

    bm_hat = bmesh.new()
    # Wide flat brim
    bmesh.ops.create_cone(
        bm_hat,
        cap_ends=True,
        cap_tris=False,
        segments=28,
        radius1=0.25,
        radius2=0.25,
        depth=0.010,
        matrix=Matrix.Translation(Vector((0, 0, 0.005)))
    )
    # Cylindrical flat crown
    bmesh.ops.create_cone(
        bm_hat,
        cap_ends=True,
        cap_tris=False,
        segments=28,
        radius1=0.135,
        radius2=0.135,
        depth=0.115,
        matrix=Matrix.Translation(Vector((0, 0, 0.062)))
    )

    for face in bm_hat.faces:
        face.smooth = True

    hat_mesh = bpy.data.meshes.new("Straw_Hat_Mesh")
    bm_hat.to_mesh(hat_mesh)
    bm_hat.free()

    hat_obj = bpy.data.objects.new("Prop_Straw_Boater_Hat", hat_mesh)
    collection.objects.link(hat_obj)
    hat_obj.data.materials.append(mat_straw)
    hat_obj.location = (hat_world_x, hat_world_y, hat_world_z)
    hat_obj.rotation_euler = (math.radians(2.0), math.radians(5.0), bench_yaw + math.radians(22.0))

    # 3. CRIMSON GROSGRAIN RIBBON & TRAILING TAILS
    bm_ribbon = bmesh.new()
    bmesh.ops.create_cone(
        bm_ribbon,
        cap_ends=False,
        segments=28,
        radius1=0.139,
        radius2=0.139,
        depth=0.042,
        matrix=Matrix.Translation(Vector((0, 0, 0.030)))
    )

    # Ribbon tails cascading gracefully over the front bench slat
    tail_pts = [
        Vector((0.12, -0.10, 0.026)),
        Vector((0.16, -0.19, 0.012)),
        Vector((0.20, -0.27, -0.060)),
        Vector((0.21, -0.34, -0.150))
    ]
    for p_idx in range(len(tail_pts) - 1):
        p1 = tail_pts[p_idx]
        p2 = tail_pts[p_idx + 1]
        w = 0.040
        v1 = bm_ribbon.verts.new((p1.x - w/2, p1.y, p1.z))
        v2 = bm_ribbon.verts.new((p1.x + w/2, p1.y, p1.z))
        v3 = bm_ribbon.verts.new((p2.x + w/2, p2.y, p2.z))
        v4 = bm_ribbon.verts.new((p2.x - w/2, p2.y, p2.z))
        bm_ribbon.faces.new((v1, v2, v3, v4))

    for face in bm_ribbon.faces:
        face.smooth = True

    ribbon_mesh = bpy.data.meshes.new("Crimson_Ribbon_Mesh")
    bm_ribbon.to_mesh(ribbon_mesh)
    bm_ribbon.free()

    ribbon_obj = bpy.data.objects.new("Prop_Crimson_Ribbon", ribbon_mesh)
    collection.objects.link(ribbon_obj)
    ribbon_obj.data.materials.append(mat_ribbon)
    ribbon_obj.location = hat_obj.location
    ribbon_obj.rotation_euler = hat_obj.rotation_euler

    return bench_obj, hat_obj, ribbon_obj

# ==============================================================================
# 8. MULTI-TIER UNDERSTORY FLORA & WILDFLOWER CARPET (HIGH DENSITY)
# ==============================================================================
def build_understory_flora(collection):
    flora_materials = create_flower_materials()
    mat_grass = create_anime_grass_blade_material()

    # 1. DEFINE PROTOTYPES
    # Prototype A: Turf Clump (8 curved blades fan)
    turf_verts = []
    turf_faces = []
    num_blades = 8
    for b in range(num_blades):
        b_ang = (b / num_blades) * 2.0 * math.pi + random.uniform(-0.15, 0.15)
        b_h = random.uniform(0.14, 0.24)
        b_tilt = random.uniform(0.30, 0.60)
        w = 0.024
        
        base_idx = len(turf_verts)
        turf_verts.append(Vector((-w/2 * math.sin(b_ang), w/2 * math.cos(b_ang), 0.0)))
        turf_verts.append(Vector((w/2 * math.sin(b_ang), -w/2 * math.cos(b_ang), 0.0)))
        
        mid_x = (b_h * 0.5 * b_tilt) * math.cos(b_ang)
        mid_y = (b_h * 0.5 * b_tilt) * math.sin(b_ang)
        mid_z = b_h * 0.5
        turf_verts.append(Vector((mid_x - w*0.35 * math.sin(b_ang), mid_y + w*0.35 * math.cos(b_ang), mid_z)))
        turf_verts.append(Vector((mid_x + w*0.35 * math.sin(b_ang), mid_y - w*0.35 * math.cos(b_ang), mid_z)))
        
        tip_x = (b_h * b_tilt * 1.35) * math.cos(b_ang)
        tip_y = (b_h * b_tilt * 1.35) * math.sin(b_ang)
        tip_z = b_h
        turf_verts.append(Vector((tip_x, tip_y, tip_z)))
        
        turf_faces.append([base_idx + 0, base_idx + 1, base_idx + 3, base_idx + 2])
        turf_faces.append([base_idx + 2, base_idx + 3, base_idx + 4])

    # Prototype B: Tall Fescue Clump (6 wind-bent blades)
    fescue_verts = []
    fescue_faces = []
    for f in range(6):
        f_h = random.uniform(0.35, 0.52)
        f_drift = random.uniform(0.14, 0.26) # Wind bent +X
        w = 0.022
        base_idx = len(fescue_verts)
        f_ang = (f / 6) * math.pi * 0.8 - math.pi * 0.4
        fescue_verts.append(Vector((-w/2, -w/2, 0.0)))
        fescue_verts.append(Vector((w/2, w/2, 0.0)))
        fescue_verts.append(Vector((-w*0.35 + f_drift*0.5, -w*0.35 + math.sin(f_ang)*0.04, f_h*0.55)))
        fescue_verts.append(Vector((w*0.35 + f_drift*0.5, w*0.35 + math.sin(f_ang)*0.04, f_h*0.55)))
        fescue_verts.append(Vector((f_drift * 1.3, math.sin(f_ang)*0.08, f_h)))
        fescue_faces.append([base_idx + 0, base_idx + 1, base_idx + 3, base_idx + 2])
        fescue_faces.append([base_idx + 2, base_idx + 3, base_idx + 4])

    # Prototype C: Green Flower Stems
    def make_stem_verts(height, radius=0.004):
        s_verts = [
            Vector((-radius, 0.0, 0.0)),
            Vector((radius, 0.0, 0.0)),
            Vector((radius, 0.0, height)),
            Vector((-radius, 0.0, height))
        ]
        s_faces = [[0, 1, 2, 3]]
        return s_verts, s_faces

    # Prototype D: Poppy Petals & Dark Center
    poppy_petals_v = []
    poppy_petals_f = []
    p_h = 0.24
    for p in range(4):
        p_ang = p * (math.pi / 2) + math.pi / 4
        p_r = 0.080
        base_idx = len(poppy_petals_v)
        poppy_petals_v.append(Vector((0.0, 0.0, p_h + 0.005)))
        poppy_petals_v.append(Vector((p_r * 0.65 * math.cos(p_ang - 0.45), p_r * 0.65 * math.sin(p_ang - 0.45), p_h + 0.030)))
        poppy_petals_v.append(Vector((p_r * 1.30 * math.cos(p_ang), p_r * 1.30 * math.sin(p_ang), p_h + 0.060)))
        poppy_petals_v.append(Vector((p_r * 0.65 * math.cos(p_ang + 0.45), p_r * 0.65 * math.sin(p_ang + 0.45), p_h + 0.030)))
        poppy_petals_f.append([base_idx + 0, base_idx + 1, base_idx + 2, base_idx + 3])
    
    poppy_center_v = []
    poppy_center_f = []
    c_idx = len(poppy_center_v)
    poppy_center_v.append(Vector((0.0, 0.0, p_h + 0.012)))
    for c in range(6):
        c_ang = c * (2 * math.pi / 6)
        poppy_center_v.append(Vector((0.022 * math.cos(c_ang), 0.022 * math.sin(c_ang), p_h + 0.010)))
    for c in range(6):
        next_c = (c + 1) % 6
        poppy_center_f.append([c_idx, c_idx + 1 + c, c_idx + 1 + next_c])

    # Prototype E: Golden Dandelion Floret
    dand_blooms_v = []
    dand_blooms_f = []
    d_h = 0.15
    center_idx = len(dand_blooms_v)
    dand_blooms_v.append(Vector((0.0, 0.0, d_h + 0.010)))
    for p in range(12):
        ang = p * (2 * math.pi / 12)
        dand_blooms_v.append(Vector((0.060 * math.cos(ang), 0.060 * math.sin(ang), d_h + 0.014)))
    for p in range(12):
        next_p = (p + 1) % 12
        dand_blooms_f.append([center_idx, center_idx + 1 + p, center_idx + 1 + next_p])

    # Prototype F: Fluffy Seed Clock Head
    clock_blooms_v = []
    clock_blooms_f = []
    sc_h = 0.18
    c_center = Vector((0.0, 0.0, sc_h + 0.035))
    c_r = 0.038
    head_idx = len(clock_blooms_v)
    clock_blooms_v.append(c_center + Vector((0, 0, c_r)))
    clock_blooms_v.append(c_center + Vector((0, 0, -c_r)))
    clock_blooms_v.append(c_center + Vector((c_r, 0, 0)))
    clock_blooms_v.append(c_center + Vector((-c_r, 0, 0)))
    clock_blooms_v.append(c_center + Vector((0, c_r, 0)))
    clock_blooms_v.append(c_center + Vector((0, -c_r, 0)))
    clock_blooms_f.extend([
        [head_idx + 0, head_idx + 2, head_idx + 4],
        [head_idx + 0, head_idx + 4, head_idx + 3],
        [head_idx + 0, head_idx + 3, head_idx + 5],
        [head_idx + 0, head_idx + 5, head_idx + 2],
        [head_idx + 1, head_idx + 4, head_idx + 2],
        [head_idx + 1, head_idx + 3, head_idx + 4],
        [head_idx + 1, head_idx + 5, head_idx + 3],
        [head_idx + 1, head_idx + 2, head_idx + 5],
    ])

    # Prototype G: White Clover Cushion (3-Shamrock + White Ball)
    clover_leaves_v = []
    clover_leaves_f = []
    for cl in range(3):
        cl_ang = cl * (2 * math.pi / 3)
        cx = 0.045 * math.cos(cl_ang)
        cy = 0.045 * math.sin(cl_ang)
        c_idx = len(clover_leaves_v)
        clover_leaves_v.append(Vector((0.0, 0.0, 0.02)))
        clover_leaves_v.append(Vector((cx - 0.028 * math.sin(cl_ang), cy + 0.028 * math.cos(cl_ang), 0.038)))
        clover_leaves_v.append(Vector((cx * 1.45, cy * 1.45, 0.045)))
        clover_leaves_v.append(Vector((cx + 0.028 * math.sin(cl_ang), cy - 0.028 * math.cos(cl_ang), 0.038)))
        clover_leaves_f.append([c_idx + 0, c_idx + 1, c_idx + 2, c_idx + 3])
    
    clover_blooms_v = []
    clover_blooms_f = []
    bl_idx = len(clover_blooms_v)
    bl_center = Vector((0.0, 0.0, 0.075))
    bl_r = 0.020
    clover_blooms_v.append(bl_center + Vector((0, 0, bl_r)))
    clover_blooms_v.append(bl_center + Vector((0, 0, -bl_r)))
    clover_blooms_v.append(bl_center + Vector((bl_r, 0, 0)))
    clover_blooms_v.append(bl_center + Vector((-bl_r, 0, 0)))
    clover_blooms_v.append(bl_center + Vector((0, bl_r, 0)))
    clover_blooms_v.append(bl_center + Vector((0, -bl_r, 0)))
    clover_blooms_f.extend([
        [bl_idx + 0, bl_idx + 2, bl_idx + 4],
        [bl_idx + 0, bl_idx + 4, bl_idx + 3],
        [bl_idx + 0, bl_idx + 3, bl_idx + 5],
        [bl_idx + 0, bl_idx + 5, bl_idx + 2],
        [bl_idx + 1, bl_idx + 4, bl_idx + 2],
        [bl_idx + 1, bl_idx + 3, bl_idx + 4],
        [bl_idx + 1, bl_idx + 5, bl_idx + 3],
        [bl_idx + 1, bl_idx + 2, bl_idx + 5],
    ])

    # 2. SCATTER DENSE INSTANCES IN CAMERA FRUSTUM
    bm_all_turf = bmesh.new()
    bm_all_fescue = bmesh.new()
    bm_all_stems = bmesh.new()
    bm_all_poppies = bmesh.new()
    bm_all_poppy_centers = bmesh.new()
    bm_all_dandelions = bmesh.new()
    bm_all_clocks = bmesh.new()
    bm_all_clover_leaves = bmesh.new()
    bm_all_clover_blooms = bmesh.new()

    def append_geometry(bm_dest, v_list, f_list, mat_transform):
        new_verts = [bm_dest.verts.new(mat_transform @ co) for co in v_list]
        for f_indices in f_list:
            bm_dest.faces.new([new_verts[i] for i in f_indices])

    samples = 16000
    for s_idx in range(samples):
        # Biased distribution concentrated in camera frustum (X: -6.5..6.5, Y: -14..4)
        if random.random() < 0.85:
            sx = random.uniform(-6.5, 6.5)
            sy = random.uniform(-14.0, 4.0)
        else:
            sx = random.uniform(-15.0, 15.0)
            sy = random.uniform(-18.0, 10.0)

        p_factor = get_path_factor(sx, sy)
        if random.random() < p_factor * 0.94:
            continue

        dist_to_tree = math.hypot(sx - 0.0, sy - (-0.20))
        if dist_to_tree < 0.70:
            continue

        dist_to_rock = math.hypot(sx - (-1.55), sy - (-1.05))
        if dist_to_rock < 0.95:
            continue

        dist_to_bench = math.hypot(sx - 1.60, sy - (-1.15))
        if dist_to_bench < 0.95:
            continue

        sz = get_terrain_z(sx, sy)
        rot_z = random.uniform(0, 2 * math.pi)
        scale = random.uniform(0.85, 1.25)
        
        mat_trans = Matrix.Translation(Vector((sx, sy, sz))) @ \
                    Matrix.Rotation(rot_z, 4, 'Z') @ \
                    Matrix.Diagonal(Vector((scale, scale, scale, 1.0)))

        roll = random.random()

        if dist_to_tree < 3.2:
            if roll < 0.35:
                append_geometry(bm_all_clover_leaves, clover_leaves_v, clover_leaves_f, mat_trans)
                append_geometry(bm_all_clover_blooms, clover_blooms_v, clover_blooms_f, mat_trans)
            else:
                append_geometry(bm_all_turf, turf_verts, turf_faces, mat_trans)
        else:
            if roll < 0.62:
                append_geometry(bm_all_turf, turf_verts, turf_faces, mat_trans)
            elif roll < 0.85:
                append_geometry(bm_all_fescue, fescue_verts, fescue_faces, mat_trans)
            elif roll < 0.92:
                # Poppy with green stem, scarlet petals, dark center
                sv, sf = make_stem_verts(p_h)
                append_geometry(bm_all_stems, sv, sf, mat_trans)
                append_geometry(bm_all_poppies, poppy_petals_v, poppy_petals_f, mat_trans)
                append_geometry(bm_all_poppy_centers, poppy_center_v, poppy_center_f, mat_trans)
            elif roll < 0.97:
                # Dandelion with green stem & golden bloom
                sv, sf = make_stem_verts(d_h)
                append_geometry(bm_all_stems, sv, sf, mat_trans)
                append_geometry(bm_all_dandelions, dand_blooms_v, dand_blooms_f, mat_trans)
            else:
                # Fluffy Seed Clock with green stem & white head
                sv, sf = make_stem_verts(sc_h)
                append_geometry(bm_all_stems, sv, sf, mat_trans)
                append_geometry(bm_all_clocks, clock_blooms_v, clock_blooms_f, mat_trans)

    # Convert to objects
    for face in bm_all_turf.faces:
        face.smooth = True
    turf_mesh = bpy.data.meshes.new("Meadow_Turf_Instances")
    bm_all_turf.to_mesh(turf_mesh)
    bm_all_turf.free()
    turf_obj = bpy.data.objects.new("Flora_Turf_Field", turf_mesh)
    collection.objects.link(turf_obj)
    turf_obj.data.materials.append(mat_grass)

    for face in bm_all_fescue.faces:
        face.smooth = True
    fescue_mesh = bpy.data.meshes.new("Meadow_Fescue_Instances")
    bm_all_fescue.to_mesh(fescue_mesh)
    bm_all_fescue.free()
    fescue_obj = bpy.data.objects.new("Flora_Tall_Fescue", fescue_mesh)
    collection.objects.link(fescue_obj)
    fescue_obj.data.materials.append(mat_grass)

    for face in bm_all_stems.faces:
        face.smooth = True
    stems_mesh = bpy.data.meshes.new("Meadow_Flower_Stems_Instances")
    bm_all_stems.to_mesh(stems_mesh)
    bm_all_stems.free()
    stems_obj = bpy.data.objects.new("Flora_Flower_Stems", stems_mesh)
    collection.objects.link(stems_obj)
    stems_obj.data.materials.append(flora_materials["stem"])

    for face in bm_all_poppies.faces:
        face.smooth = True
    poppy_mesh = bpy.data.meshes.new("Meadow_Poppies_Instances")
    bm_all_poppies.to_mesh(poppy_mesh)
    bm_all_poppies.free()
    poppy_obj = bpy.data.objects.new("Flora_Scarlet_Poppies", poppy_mesh)
    collection.objects.link(poppy_obj)
    poppy_obj.data.materials.append(flora_materials["poppy"])

    for face in bm_all_poppy_centers.faces:
        face.smooth = True
    pcenter_mesh = bpy.data.meshes.new("Meadow_Poppy_Centers_Instances")
    bm_all_poppy_centers.to_mesh(pcenter_mesh)
    bm_all_poppy_centers.free()
    pcenter_obj = bpy.data.objects.new("Flora_Poppy_Centers", pcenter_mesh)
    collection.objects.link(pcenter_obj)
    pcenter_obj.data.materials.append(flora_materials["poppy_center"])

    for face in bm_all_dandelions.faces:
        face.smooth = True
    dand_mesh = bpy.data.meshes.new("Meadow_Dandelions_Instances")
    bm_all_dandelions.to_mesh(dand_mesh)
    bm_all_dandelions.free()
    dand_obj = bpy.data.objects.new("Flora_Golden_Dandelions", dand_mesh)
    collection.objects.link(dand_obj)
    dand_obj.data.materials.append(flora_materials["dandelion"])

    for face in bm_all_clocks.faces:
        face.smooth = True
    clock_mesh = bpy.data.meshes.new("Meadow_Seed_Clocks_Instances")
    bm_all_clocks.to_mesh(clock_mesh)
    bm_all_clocks.free()
    clock_obj = bpy.data.objects.new("Flora_Seed_Clocks", clock_mesh)
    collection.objects.link(clock_obj)
    clock_obj.data.materials.append(flora_materials["seed_clock"])

    for face in bm_all_clover_leaves.faces:
        face.smooth = True
    cleaf_mesh = bpy.data.meshes.new("Meadow_Clover_Leaves_Instances")
    bm_all_clover_leaves.to_mesh(cleaf_mesh)
    bm_all_clover_leaves.free()
    cleaf_obj = bpy.data.objects.new("Flora_Clover_Leaves", cleaf_mesh)
    collection.objects.link(cleaf_obj)
    cleaf_obj.data.materials.append(flora_materials["clover_leaf"])

    for face in bm_all_clover_blooms.faces:
        face.smooth = True
    cbloom_mesh = bpy.data.meshes.new("Meadow_Clover_Blooms_Instances")
    bm_all_clover_blooms.to_mesh(cbloom_mesh)
    bm_all_clover_blooms.free()
    cbloom_obj = bpy.data.objects.new("Flora_Clover_Blooms", cbloom_mesh)
    collection.objects.link(cbloom_obj)
    cbloom_obj.data.materials.append(flora_materials["clover_bloom"])

    return turf_obj, fescue_obj, poppy_obj, dand_obj, clock_obj

# ==============================================================================
# 9. MONUMENTAL CUMULUS CLOUD TOWERS (NYUUDOUGUMO) & AIRBORNE MOTES
# ==============================================================================
def build_sky_and_clouds(collection):
    cloud_mat = create_anime_cloud_material()

    # 1. MONUMENTAL TOWERING CUMULUS TOWER (Peak Z = +54m)
    # Composed of dense, organic cauliflower puffs sculpted with procedural harmonic noise
    bm_cloud = bmesh.new()
    
    # 26 Structured cloud puffs forming a towering anime thunderhead on the horizon
    cloud_puffs = [
        # Central towering main anvil & apex (Peak Z = +54m)
        (Vector((24.0, 95.0, 46.0)), 15.5),
        (Vector((28.0, 100.0, 50.0)), 14.0),
        (Vector((18.0, 90.0, 40.0)), 16.0),
        (Vector((32.0, 98.0, 41.0)), 15.0),
        # Flanking left mid-turrets
        (Vector((6.0, 85.0, 34.0)), 14.0),
        (Vector((10.0, 82.0, 28.0)), 14.5),
        (Vector((0.0, 80.0, 24.0)), 13.0),
        (Vector((-10.0, 82.0, 20.0)), 13.5),
        # Flanking right mid-turrets
        (Vector((40.0, 102.0, 36.0)), 15.0),
        (Vector((48.0, 108.0, 30.0)), 14.5),
        (Vector((58.0, 112.0, 26.0)), 15.0),
        (Vector((68.0, 118.0, 22.0)), 15.5),
        # Base foundation billows
        (Vector((15.0, 98.0, 24.0)), 16.5),
        (Vector((34.0, 104.0, 26.0)), 16.0),
        (Vector((-4.0, 90.0, 18.0)), 15.5),
        (Vector((50.0, 110.0, 19.0)), 16.0),
        # Western secondary cloud bank
        (Vector((-24.0, 92.0, 28.0)), 14.5),
        (Vector((-35.0, 98.0, 25.0)), 15.5),
        (Vector((-46.0, 105.0, 21.0)), 16.5),
        (Vector((-58.0, 112.0, 18.0)), 17.0),
        # Distant low horizon cloud strata
        (Vector((-75.0, 120.0, 14.0)), 17.5),
        (Vector((85.0, 125.0, 16.0)), 17.5),
    ]

    for c_pos, c_rad in cloud_puffs:
        bmesh.ops.create_icosphere(
            bm_cloud,
            subdivisions=3,
            radius=c_rad,
            matrix=Matrix.Translation(c_pos)
        )

    # Sculpt multi-frequency organic cauliflower noise displacement
    for v in bm_cloud.verts:
        p = v.co
        n_macro = 2.8 * math.sin(p.x * 0.07 + p.y * 0.06) + 2.2 * math.cos(p.z * 0.08)
        n_meso  = 1.4 * math.sin(p.x * 0.18 - p.z * 0.15) + 1.1 * math.cos(p.y * 0.16)
        n_micro = 0.6 * math.sin(p.x * 0.40 + p.y * 0.35 + p.z * 0.40)
        v.co += v.co.normalized() * (n_macro + n_meso + n_micro)

    for face in bm_cloud.faces:
        face.smooth = True

    cloud_mesh = bpy.data.meshes.new("Anime_Cumulus_Tower_Mesh")
    bm_cloud.to_mesh(cloud_mesh)
    bm_cloud.free()

    cloud_obj = bpy.data.objects.new("Sky_Anime_Cumulus_Tower", cloud_mesh)
    collection.objects.link(cloud_obj)
    cloud_obj.data.materials.append(cloud_mat)

    # Add subsurf modifier for smooth billowing silhouette
    subd_cloud = cloud_obj.modifiers.new(name="Subsurf", type='SUBSURF')
    subd_cloud.levels = 1
    subd_cloud.render_levels = 1

    # 2. DRIFTING AIRBORNE MOTES (POLLEN & SEED PAPPI)
    bm_motes = bmesh.new()
    for m in range(110):
        mx = random.uniform(-5.0, 5.0)
        my = random.uniform(-8.0, 2.0)
        mz = random.uniform(4.5, 11.5)
        m_rad = random.uniform(0.016, 0.038)
        bmesh.ops.create_icosphere(
            bm_motes,
            subdivisions=1,
            radius=m_rad,
            matrix=Matrix.Translation(Vector((mx, my, mz)))
        )
    for face in bm_motes.faces:
        face.smooth = True

    motes_mesh = bpy.data.meshes.new("Airborne_Motes_Mesh")
    bm_motes.to_mesh(motes_mesh)
    bm_motes.free()

    motes_obj = bpy.data.objects.new("Env_Drifting_Pollen_Motes", motes_mesh)
    collection.objects.link(motes_obj)
    
    mat_motes = bpy.data.materials.new(name="M_Anime_Airborne_Motes")
    em_node = mat_motes.node_tree.nodes.get("Principled BSDF")
    em_node.inputs["Base Color"].default_value = hex_to_rgba("#FFF8DE")
    em_node.inputs["Emission Color"].default_value = hex_to_rgba("#FFF5D0")
    em_node.inputs["Emission Strength"].default_value = 3.5
    motes_obj.data.materials.append(mat_motes)

    return cloud_obj, motes_obj

# ==============================================================================
# 10. LIGHTING RIG & CINEMATIC CAMERA SETUP
# ==============================================================================
def setup_lighting_and_camera(collection_light, collection_cam):
    # 1. KEY SUN LAMP (High-Noon SSW 68.0° Solar Gold 5800K)
    sun_data = bpy.data.lights.new(name="Sun_Key_Light", type='SUN')
    sun_data.energy = 5.8
    sun_data.color = hex_to_rgba("#FFF9E6")[:3]
    sun_data.angle = math.radians(1.2)

    sun_obj = bpy.data.objects.new("Light_Sun_HighNoon", sun_data)
    collection_light.objects.link(sun_obj)
    sun_obj.location = (0.0, 0.0, 25.0)
    # Rotation matching SUN_DIR (Elevation: 68°, Azimuth: 215° SSW)
    sun_obj.rotation_euler = (math.radians(22.0), math.radians(0.0), math.radians(-35.0))

    # 2. WORLD ENVIRONMENT GRADIENT (3-Stop Anime Sky Dome)
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("World_Anime_Sky")
        bpy.context.scene.world = world
    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()

    w_out = w_nodes.new(type="ShaderNodeOutputWorld")
    w_out.location = (800, 0)

    w_bg = w_nodes.new(type="ShaderNodeBackground")
    w_bg.location = (550, 0)
    w_bg.inputs["Strength"].default_value = 1.45

    w_tex = w_nodes.new(type="ShaderNodeTexCoord")
    w_tex.location = (-400, 0)

    w_sep = w_nodes.new(type="ShaderNodeSeparateXYZ")
    w_sep.location = (-200, 0)

    w_map = w_nodes.new(type="ShaderNodeMapRange")
    w_map.location = (0, 0)
    w_map.inputs["From Min"].default_value = 0.0
    w_map.inputs["From Max"].default_value = 1.0

    w_ramp = w_nodes.new(type="ShaderNodeValToRGB")
    w_ramp.location = (250, 0)
    w_ramp.color_ramp.interpolation = 'LINEAR'
    # Stop 0 (Horizon): Warm Aquamarine Cyan (#96D8CA)
    w_ramp.color_ramp.elements[0].position = 0.01
    w_ramp.color_ramp.elements[0].color = hex_to_rgba("#96D8CA")
    # Stop 1 (Mid Sky): Vibrant Cerulean (#2278B4)
    w_ramp.color_ramp.elements[1].position = 0.40
    w_ramp.color_ramp.elements[1].color = hex_to_rgba("#2278B4")
    # Stop 2 (Zenith): Deep Royal Sapphire (#0C2E60)
    elem2 = w_ramp.color_ramp.elements.new(0.88)
    elem2.color = hex_to_rgba("#0C2E60")

    w_links.new(w_tex.outputs["Normal"], w_sep.inputs["Vector"])
    w_links.new(w_sep.outputs["Z"], w_map.inputs["Value"])
    w_links.new(w_map.outputs["Result"], w_ramp.inputs["Fac"])
    w_links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    w_links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # 3. CINEMATIC HERO CAMERA (28mm Lens, Golden-Ratio Staging, ~20% Sky Headroom)
    cam_data = bpy.data.cameras.new(name="Camera_Hero_Knoll")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 300.0

    cam_obj = bpy.data.objects.new("Camera_Cinematic_Main", cam_data)
    collection_cam.objects.link(cam_obj)
    
    # Camera position: X = -3.40m, Y = -14.20m, Z = +3.35m
    cam_obj.location = (-3.40, -14.20, 3.35)
    # Rotation: Pitch = +12.5° (X = 102.5° in Blender), Yaw = -13.0° (Z = -13.0°), Roll = 0.0°
    cam_obj.rotation_euler = (math.radians(102.5), math.radians(0.0), math.radians(-13.0))

    bpy.context.scene.camera = cam_obj

    bpy.context.scene.render.engine = 'BLENDER_EEVEE'
    bpy.context.scene.render.resolution_x = 1920
    bpy.context.scene.render.resolution_y = 1080
    bpy.context.scene.view_settings.view_transform = 'Standard'

    return sun_obj, cam_obj

# ==============================================================================
# 11. MAIN SCENE ASSEMBLY & EXECUTION
# ==============================================================================
def main():
    print("--- Building Midsummer Knoll Environment ---")
    st.reset()

    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_veg = st.ensure_collection("ENV_VEGETATION")
    col_rocks = st.ensure_collection("ENV_ROCKS")
    col_props = st.ensure_collection("ENV_PROPS")
    col_sky = st.ensure_collection("ENV_SKY")
    col_light = st.ensure_collection("ENV_LIGHTING")
    col_cam = st.ensure_collection("ENV_CAMERA")

    print("1. Generating Expansive Terrain Knoll...")
    terrain_obj = build_terrain_mesh(col_terrain)

    print("2. Generating Hero Anime Camphor Tree...")
    trunk_obj, foliage_objs = build_hero_anime_tree(col_veg)

    print("3. Generating Root-Anchor Limestone Boulder...")
    boulder_obj = build_anchor_boulder(col_rocks)

    print("4. Generating Weathered Bench & Straw Hat Props...")
    bench_obj, hat_obj, ribbon_obj = build_bench_and_hat(col_props)

    print("5. Scattering Multi-Tier Understory Flora...")
    turf, fescue, poppies, dandelions, clocks = build_understory_flora(col_veg)

    print("6. Generating Sky Clouds (Nyuudougumo) & Airborne Motes...")
    cloud_obj, motes_obj = build_sky_and_clouds(col_sky)

    print("7. Setting Up Lighting Rig & Hero 28mm Camera...")
    sun_obj, cam_obj = setup_lighting_and_camera(col_light, col_cam)

    print("8. Exporting scene.blend...")
    st.export_blend("scene.blend")

    # Render Diagnostic Hero Preview
    preview_path = os.path.abspath("preview_hero_cam.png")
    bpy.context.scene.render.filepath = preview_path
    print(f"9. Rendering Hero Camera Preview to {preview_path}...")
    bpy.ops.render.render(write_still=True)
    print("=== Midsummer Knoll Environment Build Complete ===")

if __name__ == "__main__":
    main()
