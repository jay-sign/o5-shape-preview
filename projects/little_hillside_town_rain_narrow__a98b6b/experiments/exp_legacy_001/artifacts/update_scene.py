"""
Hillside Village After Rain - Master Procedural AAA Scene Generator
Art Direction: Cozy Hand-Painted Anime Aesthetic (Studio Ghibli / Makoto Shinkai)
Target: Blender 5.0 / Python bpy
"""
import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import shape_tools as st

random.seed(42)

# =========================================================================
# 0. MATHEMATICAL PATH & ELEVATION HELPERS
# =========================================================================

def get_upper_street_x(y):
    # S-curve path for upper promenade
    # y=-5 -> x=-0.80; y=0 -> x=-0.65; y=7 -> x=-0.25; y=15 -> x=+0.25; y=28 -> x=+0.80
    return -0.65 + 0.052 * y - 0.24 * math.sin(y * 0.14)

def get_upper_street_z(y):
    # Smooth descent for upper promenade
    return 0.70 - 0.070 * y + 0.012 * math.cos(y * 0.16)

def get_retaining_wall_x(y):
    # Retaining wall dividing upper promenade and lower alley
    return get_upper_street_x(y) + 1.15

def get_lower_alley_x(y):
    # Lower alley parallel on the right flank
    return get_retaining_wall_x(y) + 1.25

def get_lower_alley_z(y):
    # Grade offset ~1.20m tapering to ~0.75m
    offset = 1.20 - 0.014 * min(max(0.0, y + 4.0), 28.0)
    return get_upper_street_z(y) - offset

def get_terrain_elevation(x, y):
    if y > 26.0:
        dy = y - 26.0
        r = 12.0 * math.sin(dy * 0.040) * math.cos(x * 0.025) + 0.18 * dy
        return max(0.0, r)
    
    wall_x = get_retaining_wall_x(y)
    up_x = get_upper_street_x(y)
    low_x = get_lower_alley_x(y)
    
    if x < up_x - 1.4:
        dx = (up_x - 1.4) - x
        return get_upper_street_z(y) + dx * 0.18
    elif x < wall_x:
        return get_upper_street_z(y)
    elif x < low_x + 1.1:
        return get_lower_alley_z(y)
    else:
        dx = x - (low_x + 1.1)
        return get_lower_alley_z(y) + dx * 0.22

# =========================================================================
# 1. SHADER & MATERIAL PIPELINE (Painterly Anime Wet-Surface)
# =========================================================================

def setup_materials():
    mats = {}
    
    # 1. Wet Cobblestones with Dynamic Reflective Puddles
    m_cobble = bpy.data.materials.new("Mat_WetCobblestone")
    nodes = m_cobble.node_tree.nodes
    links = m_cobble.node_tree.links
    nodes.clear()
    
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (5.2, 5.2, 5.2)
    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    
    voro_edge = nodes.new('ShaderNodeTexVoronoi')
    voro_edge.voronoi_dimensions = '3D'
    voro_edge.feature = 'DISTANCE_TO_EDGE'
    voro_edge.inputs['Scale'].default_value = 3.0
    voro_edge.inputs['Randomness'].default_value = 0.88
    links.new(mapping.outputs['Vector'], voro_edge.inputs['Vector'])
    
    voro_col = nodes.new('ShaderNodeTexVoronoi')
    voro_col.voronoi_dimensions = '3D'
    voro_col.feature = 'F1'
    voro_col.inputs['Scale'].default_value = 3.0
    voro_col.inputs['Randomness'].default_value = 0.88
    links.new(mapping.outputs['Vector'], voro_col.inputs['Vector'])
    
    ramp_stone_var = nodes.new('ShaderNodeValToRGB')
    ramp_stone_var.color_ramp.elements[0].position = 0.1
    ramp_stone_var.color_ramp.elements[0].color = (0.22, 0.19, 0.16, 1.0)
    ramp_stone_var.color_ramp.elements.new(0.5)
    ramp_stone_var.color_ramp.elements[1].color = (0.36, 0.30, 0.24, 1.0)
    ramp_stone_var.color_ramp.elements[2].position = 0.9
    ramp_stone_var.color_ramp.elements[2].color = (0.48, 0.40, 0.32, 1.0)
    links.new(voro_col.outputs['Distance'], ramp_stone_var.inputs['Fac'])
    
    ramp_mortar = nodes.new('ShaderNodeValToRGB')
    ramp_mortar.color_ramp.elements[0].position = 0.06
    ramp_mortar.color_ramp.elements[0].color = (0.09, 0.08, 0.07, 1.0)
    ramp_mortar.color_ramp.elements[1].position = 0.18
    ramp_mortar.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(voro_edge.outputs['Distance'], ramp_mortar.inputs['Fac'])
    
    mix_stone_mortar = nodes.new('ShaderNodeMix')
    mix_stone_mortar.data_type = 'RGBA'
    mix_stone_mortar.inputs['A'].default_value = (0.09, 0.08, 0.07, 1.0)
    links.new(ramp_stone_var.outputs['Color'], mix_stone_mortar.inputs['B'])
    links.new(ramp_mortar.outputs['Color'], mix_stone_mortar.inputs['Factor'])
    
    noise_puddle = nodes.new('ShaderNodeTexNoise')
    noise_puddle.inputs['Scale'].default_value = 0.60
    noise_puddle.inputs['Detail'].default_value = 2.0
    links.new(tex_coord.outputs['Object'], noise_puddle.inputs['Vector'])
    
    ramp_puddle = nodes.new('ShaderNodeValToRGB')
    ramp_puddle.color_ramp.elements[0].position = 0.36
    ramp_puddle.color_ramp.elements[0].color = (0.05, 0.05, 0.05, 1.0)
    ramp_puddle.color_ramp.elements[1].position = 0.62
    ramp_puddle.color_ramp.elements[1].color = (0.24, 0.24, 0.24, 1.0)
    links.new(noise_puddle.outputs['Fac'], ramp_puddle.inputs['Fac'])
    
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.035
    links.new(voro_edge.outputs['Distance'], bump.inputs['Height'])
    
    links.new(mix_stone_mortar.outputs['Result'], bsdf.inputs['Base Color'])
    links.new(ramp_puddle.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Specular IOR Level'].default_value = 0.75
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['cobble'] = m_cobble

    # 2. Ashlar Stone Masonry
    m_stone = bpy.data.materials.new("Mat_AshlarStone")
    nodes = m_stone.node_tree.nodes
    links = m_stone.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    
    brick = nodes.new('ShaderNodeTexBrick')
    brick.inputs['Scale'].default_value = 1.3
    brick.inputs['Mortar Size'].default_value = 0.025
    brick.inputs['Mortar Smooth'].default_value = 0.3
    brick.inputs['Row Height'].default_value = 0.40
    brick.inputs['Brick Width'].default_value = 0.90
    brick.inputs['Color1'].default_value = (0.36, 0.31, 0.25, 1.0)
    brick.inputs['Color2'].default_value = (0.52, 0.45, 0.36, 1.0)
    brick.inputs['Mortar'].default_value = (0.13, 0.11, 0.09, 1.0)
    links.new(tex.outputs['Object'], brick.inputs['Vector'])
    
    bump_s = nodes.new('ShaderNodeBump')
    bump_s.inputs['Strength'].default_value = 0.30
    bump_s.inputs['Distance'].default_value = 0.04
    links.new(brick.outputs['Color'], bump_s.inputs['Height'])
    
    links.new(brick.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump_s.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.30
    bsdf.inputs['Specular IOR Level'].default_value = 0.55
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['stone'] = m_stone

    # 3. Terracotta Roof Tiles
    m_roof = bpy.data.materials.new("Mat_TerracottaRoof")
    nodes = m_roof.node_tree.nodes
    links = m_roof.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 7.0
    links.new(tex.outputs['Object'], noise.inputs['Vector'])
    
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.1
    ramp.color_ramp.elements[0].color = (0.42, 0.16, 0.08, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.74, 0.32, 0.16, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.20
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.14
    bsdf.inputs['Specular IOR Level'].default_value = 0.70
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['roof'] = m_roof

    # 4. Aged Dark Oak Timber
    m_wood = bpy.data.materials.new("Mat_AgedTimber")
    nodes = m_wood.node_tree.nodes
    links = m_wood.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1.0, 1.0, 5.0)
    links.new(tex.outputs['Object'], mapping.inputs['Vector'])
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 5.0
    links.new(mapping.outputs['Vector'], noise.inputs['Vector'])
    
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.16, 0.10, 0.06, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.34, 0.22, 0.14, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.30
    bsdf.inputs['Specular IOR Level'].default_value = 0.55
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['wood'] = m_wood

    # 5. Stucco Plaster
    m_stucco = bpy.data.materials.new("Mat_StuccoCream")
    nodes = m_stucco.node_tree.nodes
    links = m_stucco.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 10.0
    links.new(tex.outputs['Object'], noise.inputs['Vector'])
    
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.80, 0.74, 0.64, 1.0)
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (0.92, 0.86, 0.76, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.48
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['stucco'] = m_stucco

    # 6. Lit Window (Warm Golden 2700K Luminous Glow)
    m_win = bpy.data.materials.new("Mat_WindowLit")
    nodes = m_win.node_tree.nodes
    links = m_win.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (1.0, 0.82, 0.45, 1.0)
    bsdf.inputs['Emission Color'].default_value = (1.0, 0.74, 0.32, 1.0)
    bsdf.inputs['Emission Strength'].default_value = 5.5
    bsdf.inputs['Roughness'].default_value = 0.08
    bsdf.inputs['Specular IOR Level'].default_value = 0.85
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['window_lit'] = m_win

    # 7. Wrought Iron
    m_iron = bpy.data.materials.new("Mat_WroughtIron")
    nodes = m_iron.node_tree.nodes
    links = m_iron.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.08, 0.08, 0.09, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.90
    bsdf.inputs['Roughness'].default_value = 0.25
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['iron'] = m_iron

    # 8. Hydrangea Materials: Vivid Blue & Magenta
    m_hyd_blue = bpy.data.materials.new("Mat_HydrangeaBlue")
    nodes = m_hyd_blue.node_tree.nodes
    links = m_hyd_blue.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 12.0
    links.new(tex.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.16, 0.36, 0.84, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.32, 0.78, 0.86, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.28
    bsdf.inputs['Subsurface Weight'].default_value = 0.30
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['hyd_blue'] = m_hyd_blue

    m_hyd_pink = bpy.data.materials.new("Mat_HydrangeaPink")
    nodes = m_hyd_pink.node_tree.nodes
    links = m_hyd_pink.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 12.0
    links.new(tex.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.86, 0.16, 0.44, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.98, 0.56, 0.70, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.28
    bsdf.inputs['Subsurface Weight'].default_value = 0.30
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['hyd_pink'] = m_hyd_pink

    # 9. Leaves
    m_leaves = bpy.data.materials.new("Mat_LushLeaves")
    nodes = m_leaves.node_tree.nodes
    links = m_leaves.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 8.0
    links.new(tex.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.08, 0.24, 0.07, 1.0)
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (0.28, 0.56, 0.16, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.18
    bsdf.inputs['Subsurface Weight'].default_value = 0.40
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['leaves'] = m_leaves

    # 10. Pot
    m_pot = bpy.data.materials.new("Mat_ClayPot")
    nodes = m_pot.node_tree.nodes
    links = m_pot.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.60, 0.28, 0.16, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.35
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['pot'] = m_pot

    # 11. Umbrellas & Pedestrian Materials
    m_umb_b = bpy.data.materials.new("Mat_UmbrellaBlue")
    nodes = m_umb_b.node_tree.nodes
    links = m_umb_b.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.10, 0.48, 0.86, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.10
    bsdf.inputs['Specular IOR Level'].default_value = 0.80
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['umb_blue'] = m_umb_b

    m_umb_p = bpy.data.materials.new("Mat_UmbrellaPink")
    nodes = m_umb_p.node_tree.nodes
    links = m_umb_p.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.88, 0.26, 0.48, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.10
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['umb_pink'] = m_umb_p

    m_coat = bpy.data.materials.new("Mat_CoatOcher")
    nodes = m_coat.node_tree.nodes
    links = m_coat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.82, 0.58, 0.24, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.60
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['coat'] = m_coat

    m_skirt = bpy.data.materials.new("Mat_SkirtNavy")
    nodes = m_skirt.node_tree.nodes
    links = m_skirt.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.12, 0.18, 0.32, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.65
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['skirt'] = m_skirt

    # 12. Distant Hills
    m_hill = bpy.data.materials.new("Mat_DistantHills")
    nodes = m_hill.node_tree.nodes
    links = m_hill.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 0.8
    links.new(tex.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.1
    ramp.color_ramp.elements[0].color = (0.12, 0.28, 0.14, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.28, 0.52, 0.24, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.70
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['hill'] = m_hill

    # 13. Sky
    m_sky = bpy.data.materials.new("Mat_SkyBackdrop")
    nodes = m_sky.node_tree.nodes
    links = m_sky.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex = nodes.new('ShaderNodeTexCoord')
    sep = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tex.outputs['Generated'], sep.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (1.0, 0.82, 0.55, 1.0)
    ramp.color_ramp.elements.new(0.35)
    ramp.color_ramp.elements[1].color = (0.85, 0.88, 0.94, 1.0)
    ramp.color_ramp.elements[2].position = 1.0
    ramp.color_ramp.elements[2].color = (0.42, 0.62, 0.82, 1.0)
    links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Emission Color'].default_value = (0.98, 0.90, 0.80, 1.0)
    bsdf.inputs['Emission Strength'].default_value = 0.65
    bsdf.inputs['Roughness'].default_value = 1.0
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['sky'] = m_sky

    # 14. Mist
    m_mist = bpy.data.materials.new("Mat_ValleyMist")
    nodes = m_mist.node_tree.nodes
    links = m_mist.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf_vol = nodes.new('ShaderNodeVolumePrincipled')
    bsdf_vol.inputs['Density'].default_value = 0.008
    bsdf_vol.inputs['Color'].default_value = (0.88, 0.93, 0.98, 1.0)
    links.new(bsdf_vol.outputs['Volume'], out.inputs['Volume'])
    mats['mist'] = m_mist

    return mats

# =========================================================================
# 2. STREETS, RETAINING WALL & STAIRCASE
# =========================================================================

def build_environment_ground(mats, collections):
    col = collections['ENV_TERRAIN']
    
    # 2.1 Upper Promenade
    bm_up = bmesh.new()
    y_steps = 70
    x_steps = 14
    y_min, y_max = -6.0, 38.0
    street_half_w = 1.65
    
    verts_grid = []
    for j in range(y_steps + 1):
        y = y_min + (y_max - y_min) * (j / y_steps)
        cx = get_upper_street_x(y)
        cz = get_upper_street_z(y)
        row = []
        for i in range(x_steps + 1):
            u = i / x_steps
            offset_x = (u - 0.5) * 2.0 * street_half_w
            crown = -0.030 * (offset_x ** 2)
            vx = cx + offset_x
            vz = cz + crown
            v = bm_up.verts.new((vx, y, vz))
            row.append(v)
        verts_grid.append(row)
        
    for j in range(y_steps):
        for i in range(x_steps):
            v1 = verts_grid[j][i]
            v2 = verts_grid[j][i+1]
            v3 = verts_grid[j+1][i+1]
            v4 = verts_grid[j+1][i]
            bm_up.faces.new((v1, v2, v3, v4))
            
    mesh_up = bpy.data.meshes.new("Mesh_UpperPromenade")
    bm_up.to_mesh(mesh_up)
    bm_up.free()
    obj_up = bpy.data.objects.new("Upper_Promenade", mesh_up)
    obj_up.data.materials.append(mats['cobble'])
    col.objects.link(obj_up)
    
    # 2.2 Lower Alleyway
    bm_low = bmesh.new()
    alley_half_w = 1.35
    verts_grid_low = []
    for j in range(y_steps + 1):
        y = y_min + (y_max - y_min) * (j / y_steps)
        cx = get_lower_alley_x(y)
        cz = get_lower_alley_z(y)
        row = []
        for i in range(x_steps + 1):
            u = i / x_steps
            offset_x = (u - 0.5) * 2.0 * alley_half_w
            gutter = 0.025 * (offset_x ** 2)
            vx = cx + offset_x
            vz = cz + gutter
            v = bm_low.verts.new((vx, y, vz))
            row.append(v)
        verts_grid_low.append(row)
        
    for j in range(y_steps):
        for i in range(x_steps):
            v1 = verts_grid_low[j][i]
            v2 = verts_grid_low[j][i+1]
            v3 = verts_grid_low[j+1][i+1]
            v4 = verts_grid_low[j+1][i]
            bm_low.faces.new((v1, v2, v3, v4))
            
    mesh_low = bpy.data.meshes.new("Mesh_LowerAlley")
    bm_low.to_mesh(mesh_low)
    bm_low.free()
    obj_low = bpy.data.objects.new("Lower_Alley", mesh_low)
    obj_low.data.materials.append(mats['cobble'])
    col.objects.link(obj_low)

    # 2.3 Retaining Wall & Capstone Parapet
    bm_wall = bmesh.new()
    wall_steps = 70
    wall_th = 0.36
    cap_w = 0.48
    cap_h = 0.14
    
    for j in range(wall_steps):
        y0 = y_min + (y_max - y_min) * (j / wall_steps)
        y1 = y_min + (y_max - y_min) * ((j + 1) / wall_steps)
        
        # Gap for connecting stairs at Y = 4.2 to 5.8
        if 4.2 <= y0 <= 5.8 or 4.2 <= y1 <= 5.8:
            continue
            
        wx0 = get_retaining_wall_x(y0)
        wx1 = get_retaining_wall_x(y1)
        
        z_bot0 = get_lower_alley_z(y0) - 0.5
        z_bot1 = get_lower_alley_z(y1) - 0.5
        z_top0 = get_upper_street_z(y0) + 0.34
        z_top1 = get_upper_street_z(y1) + 0.34
        
        v1 = bm_wall.verts.new((wx0 - wall_th * 0.5, y0, z_bot0))
        v2 = bm_wall.verts.new((wx0 + wall_th * 0.5, y0, z_bot0))
        v3 = bm_wall.verts.new((wx0 + wall_th * 0.5, y0, z_top0))
        v4 = bm_wall.verts.new((wx0 - wall_th * 0.5, y0, z_top0))
        
        v5 = bm_wall.verts.new((wx1 - wall_th * 0.5, y1, z_bot1))
        v6 = bm_wall.verts.new((wx1 + wall_th * 0.5, y1, z_bot1))
        v7 = bm_wall.verts.new((wx1 + wall_th * 0.5, y1, z_top1))
        v8 = bm_wall.verts.new((wx1 - wall_th * 0.5, y1, z_top1))
        
        bm_wall.faces.new((v2, v6, v7, v3))
        bm_wall.faces.new((v5, v1, v4, v8))
        
        # Capstone block
        c1 = bm_wall.verts.new((wx0 - cap_w * 0.5, y0, z_top0))
        c2 = bm_wall.verts.new((wx0 + cap_w * 0.5, y0, z_top0))
        c3 = bm_wall.verts.new((wx0 + cap_w * 0.5, y0, z_top0 + cap_h))
        c4 = bm_wall.verts.new((wx0 - cap_w * 0.5, y0, z_top0 + cap_h))
        
        c5 = bm_wall.verts.new((wx1 - cap_w * 0.5, y1, z_top1))
        c6 = bm_wall.verts.new((wx1 + cap_w * 0.5, y1, z_top1))
        c7 = bm_wall.verts.new((wx1 + cap_w * 0.5, y1, z_top1 + cap_h))
        c8 = bm_wall.verts.new((wx1 - cap_w * 0.5, y1, z_top1 + cap_h))
        
        bm_wall.faces.new((c2, c6, c7, c3))
        bm_wall.faces.new((c5, c1, c4, c8))
        bm_wall.faces.new((c4, c3, c7, c8))
        
    mesh_wall = bpy.data.meshes.new("Mesh_RetainingWall")
    bm_wall.to_mesh(mesh_wall)
    bm_wall.free()
    obj_wall = bpy.data.objects.new("Retaining_Wall_Parapet", mesh_wall)
    obj_wall.data.materials.append(mats['stone'])
    col.objects.link(obj_wall)

    # 2.4 Connecting Staircase at Y = 5.0m
    bm_stair = bmesh.new()
    y_stair = 5.0
    stair_w = 1.35
    n_steps = 8
    
    wx = get_retaining_wall_x(y_stair)
    x_start = wx - 0.20
    x_end = wx + 1.30
    z_start = get_upper_street_z(y_stair)
    z_end = get_lower_alley_z(y_stair)
    
    dx = (x_end - x_start) / n_steps
    dz = (z_end - z_start) / n_steps
    
    for i in range(n_steps):
        sx0 = x_start + i * dx
        sx1 = x_start + (i + 1) * dx
        sz_tread = z_start + i * dz
        
        bmesh.ops.create_cube(bm_stair, size=1.0, 
                              matrix=Matrix.Translation(((sx0 + sx1)*0.5, y_stair, sz_tread - 0.15)) @ 
                                     Matrix.Diagonal((dx + 0.02, stair_w, 0.40, 1.0)))
                                     
    for sy_off in [-stair_w*0.5, stair_w*0.5]:
        bmesh.ops.create_cube(bm_stair, size=1.0, 
                              matrix=Matrix.Translation(((x_start + x_end)*0.5, y_stair + sy_off, (z_start + z_end)*0.5 + 0.35)) @ 
                                     Matrix.Diagonal((x_end - x_start, 0.14, 0.70, 1.0)))

    mesh_stair = bpy.data.meshes.new("Mesh_ConnectingStairs")
    bm_stair.to_mesh(mesh_stair)
    bm_stair.free()
    obj_stair = bpy.data.objects.new("Connecting_Stairs", mesh_stair)
    obj_stair.data.materials.append(mats['stone'])
    col.objects.link(obj_stair)

    # 2.5 Hillside Ground Base
    bm_ground = bmesh.new()
    grid_res = 40
    t_size = 90.0
    for j in range(grid_res + 1):
        gy = -15.0 + t_size * (j / grid_res)
        for i in range(grid_res + 1):
            gx = -45.0 + t_size * (i / grid_res)
            gz = get_terrain_elevation(gx, gy) - 0.08
            bm_ground.verts.new((gx, gy, gz))
            
    bm_ground.verts.ensure_lookup_table()
    for j in range(grid_res):
        for i in range(grid_res):
            idx = j * (grid_res + 1) + i
            v1 = bm_ground.verts[idx]
            v2 = bm_ground.verts[idx + 1]
            v3 = bm_ground.verts[idx + (grid_res + 1) + 1]
            v4 = bm_ground.verts[idx + (grid_res + 1)]
            bm_ground.faces.new((v1, v2, v3, v4))
            
    mesh_ground = bpy.data.meshes.new("Mesh_VillageHillside")
    bm_ground.to_mesh(mesh_ground)
    bm_ground.free()
    obj_ground = bpy.data.objects.new("Village_Hillside", mesh_ground)
    obj_ground.data.materials.append(mats['hill'])
    col.objects.link(obj_ground)

# =========================================================================
# 3. DETAILED ARCHITECTURAL ASSETS
# =========================================================================

def build_roof_mesh(width, length, ridge_height=1.8, overhang=0.45):
    """Terracotta clay gable roof with overhangs and ridge cap tiles."""
    bm = bmesh.new()
    hw = width * 0.5 + overhang
    hl = length * 0.5 + overhang
    
    v_fl = bm.verts.new((-hw, -hl, 0.0))
    v_fr = bm.verts.new((hw, -hl, 0.0))
    v_bl = bm.verts.new((-hw, hl, 0.0))
    v_br = bm.verts.new((hw, hl, 0.0))
    v_rf = bm.verts.new((0.0, -hl, ridge_height))
    v_rb = bm.verts.new((0.0, hl, ridge_height))
    
    bm.faces.new((v_fl, v_rf, v_rb, v_bl))
    bm.faces.new((v_fr, v_br, v_rb, v_rf))
    bm.faces.new((v_fl, v_fr, v_rf))
    bm.faces.new((v_bl, v_rb, v_br))
    
    n_caps = max(4, int(hl * 2 / 0.35))
    for k in range(n_caps):
        yc = -hl + k * 0.35 + 0.17
        bmesh.ops.create_cube(bm, size=1.0, 
                              matrix=Matrix.Translation((0, yc, ridge_height + 0.06)) @ Matrix.Diagonal((0.26, 0.34, 0.12, 1.0)))
                              
    mesh = bpy.data.meshes.new("Mesh_Roof")
    bm.to_mesh(mesh)
    bm.free()
    return mesh

def build_window_unit(bm_wood, bm_win, pos_x, pos_y, pos_z, width=1.4, height=1.3, depth=0.12, is_shop=False):
    """
    Builds a 6-pane window with dark timber frame + cross mullions on top of glowing glass.
    """
    th = 0.07
    # 1. Dark Timber Outer Frame
    bmesh.ops.create_cube(bm_wood, size=1.0, 
                          matrix=Matrix.Translation((pos_x + 0.06, pos_y, pos_z + height*0.5 - th*0.5)) @ Matrix.Diagonal((depth, width + 0.10, th, 1.0)))
    bmesh.ops.create_cube(bm_wood, size=1.0, 
                          matrix=Matrix.Translation((pos_x + 0.08, pos_y, pos_z - height*0.5 + th*0.5)) @ Matrix.Diagonal((depth + 0.06, width + 0.16, th + 0.04, 1.0)))
    for jy in [-width*0.5 + th*0.5, width*0.5 - th*0.5]:
        bmesh.ops.create_cube(bm_wood, size=1.0, 
                              matrix=Matrix.Translation((pos_x + 0.06, pos_y + jy, pos_z)) @ Matrix.Diagonal((depth, th, height - th*2, 1.0)))
    
    # 2. Dark Timber Cross Mullions
    bmesh.ops.create_cube(bm_wood, size=1.0, 
                          matrix=Matrix.Translation((pos_x + 0.07, pos_y, pos_z)) @ Matrix.Diagonal((0.05, 0.045, height - th*2, 1.0)))
    for my_off in [-height*0.18, height*0.18]:
        bmesh.ops.create_cube(bm_wood, size=1.0, 
                              matrix=Matrix.Translation((pos_x + 0.07, pos_y, pos_z + my_off)) @ Matrix.Diagonal((0.05, width - th*2, 0.045, 1.0)))
                              
    # 3. Glowing Glass Pane (PROPERLY PLACED IN FRONT OF WALL AT pos_x + 0.03)
    bmesh.ops.create_cube(bm_win, size=1.0, 
                          matrix=Matrix.Translation((pos_x + 0.03, pos_y, pos_z)) @ Matrix.Diagonal((0.02, width - th*2, height - th*2, 1.0)))

def build_building_A(mats, collections):
    """
    Building A (Foreground Left - The Flower Shop & Apothecary)
    Placed at bx = -4.4, by = 3.6, angled ~8° to present its full facade to the street.
    """
    col = collections['ENV_ARCHITECTURE']
    
    bx, by = -4.4, 3.6
    bz = get_upper_street_z(by)
    w, l, h = 3.4, 5.4, 7.2
    rot_z = math.radians(8.0)
    
    # 1. Ground Floor Stone Wall (Z: 0 to 3.0m)
    bm_stone = bmesh.new()
    bmesh.ops.create_cube(bm_stone, size=1.0, 
                          matrix=Matrix.Translation((0, 0, 1.4)) @ Matrix.Diagonal((w, l, 3.0, 1.0)))
    # Entrance Steps on +X facade
    for si in range(3):
        bmesh.ops.create_cube(bm_stone, size=1.0, 
                              matrix=Matrix.Translation((w*0.5 + 0.18 + si*0.20, -1.1, 0.12 + si*0.15)) @ Matrix.Diagonal((0.34, 1.3, 0.15, 1.0)))
    mesh_stone = bpy.data.meshes.new("Mesh_BldgA_Stone")
    bm_stone.to_mesh(mesh_stone)
    bm_stone.free()
    obj_bldg_stone = bpy.data.objects.new("BldgA_GroundStone", mesh_stone)
    obj_bldg_stone.location = (bx, by, bz)
    obj_bldg_stone.rotation_euler = (0, 0, rot_z)
    obj_bldg_stone.data.materials.append(mats['stone'])
    col.objects.link(obj_bldg_stone)

    # 2. Upper Floors Stucco Wall (Z: 3.0 to 7.2m)
    bm_stucco = bmesh.new()
    bmesh.ops.create_cube(bm_stucco, size=1.0, 
                          matrix=Matrix.Translation((0, 0, 5.0)) @ Matrix.Diagonal((w - 0.1, l - 0.1, 4.4, 1.0)))
    mesh_stucco = bpy.data.meshes.new("Mesh_BldgA_Stucco")
    bm_stucco.to_mesh(mesh_stucco)
    bm_stucco.free()
    obj_bldg_stucco = bpy.data.objects.new("BldgA_UpperStucco", mesh_stucco)
    obj_bldg_stucco.location = (bx, by, bz)
    obj_bldg_stucco.rotation_euler = (0, 0, rot_z)
    obj_bldg_stucco.data.materials.append(mats['stucco'])
    col.objects.link(obj_bldg_stucco)

    # 3. Half-Timber Framing, Windows, Arched Door & Balcony on +X facade
    bm_wood = bmesh.new()
    bm_win = bmesh.new()
    
    # Horizontal beams
    for bz_pos in [2.9, 4.9, 6.9]:
        bmesh.ops.create_cube(bm_wood, size=1.0, 
                              matrix=Matrix.Translation((0, 0, bz_pos)) @ Matrix.Diagonal((w + 0.12, l + 0.12, 0.15, 1.0)))
    # Vertical posts
    for cx in [-w*0.5, w*0.5]:
        for cy in [-l*0.5, l*0.5]:
            bmesh.ops.create_cube(bm_wood, size=1.0, 
                                  matrix=Matrix.Translation((cx, cy, 4.9)) @ Matrix.Diagonal((0.16, 0.16, 4.2, 1.0)))

    # Cantilevered Dark Oak Balcony on +X facade
    balc_len = 4.0
    balc_proj = 1.05
    balc_z = 2.85
    balc_x = w*0.5 + balc_proj*0.5
    
    # Deck
    bmesh.ops.create_cube(bm_wood, size=1.0, 
                          matrix=Matrix.Translation((balc_x, 0.2, balc_z)) @ Matrix.Diagonal((balc_proj, balc_len, 0.12, 1.0)))
    # Corbels underneath
    for corbel_y in [-balc_len*0.35, 0.2, balc_len*0.35]:
        bmesh.ops.create_cube(bm_wood, size=1.0, 
                              matrix=Matrix.Translation((w*0.5 + 0.38, corbel_y, balc_z - 0.28)) @ Matrix.Diagonal((0.80, 0.15, 0.45, 1.0)))
    # Balcony Handrail
    rail_h = 0.90
    bmesh.ops.create_cube(bm_wood, size=1.0, 
                          matrix=Matrix.Translation((w*0.5 + balc_proj - 0.05, 0.2, balc_z + rail_h)) @ Matrix.Diagonal((0.08, balc_len, 0.08, 1.0)))
    for sy in [-balc_len*0.5 + 0.25, balc_len*0.5 + 0.15]:
        bmesh.ops.create_cube(bm_wood, size=1.0, 
                              matrix=Matrix.Translation((balc_x, sy, balc_z + rail_h)) @ Matrix.Diagonal((balc_proj, 0.08, 0.08, 1.0)))
    n_bal = 14
    for bi in range(n_bal + 1):
        by_pos = -balc_len*0.5 + 0.30 + bi * ((balc_len - 0.2) / n_bal)
        bmesh.ops.create_cube(bm_wood, size=1.0, 
                              matrix=Matrix.Translation((w*0.5 + balc_proj - 0.05, by_pos, balc_z + rail_h*0.5)) @ Matrix.Diagonal((0.05, 0.05, rail_h - 0.1, 1.0)))
    
    # 3 Integrated Wooden Flower Boxes
    trough_len = 1.15
    for ti, ty in enumerate([-1.10, 0.20, 1.50]):
        bmesh.ops.create_cube(bm_wood, size=1.0, 
                              matrix=Matrix.Translation((w*0.5 + balc_proj - 0.12, ty, balc_z + 0.20)) @ Matrix.Diagonal((0.26, trough_len, 0.20, 1.0)))

    # Windows on +X facade using multi-pane window unit
    build_window_unit(bm_wood, bm_win, pos_x=w*0.5, pos_y=0.6, pos_z=1.40, width=1.65, height=1.45, is_shop=True)
    build_window_unit(bm_wood, bm_win, pos_x=w*0.5, pos_y=-0.7, pos_z=4.10, width=0.95, height=1.25)
    build_window_unit(bm_wood, bm_win, pos_x=w*0.5, pos_y=1.1, pos_z=4.10, width=0.95, height=1.25)
    
    # Arched entrance wooden door
    bmesh.ops.create_cube(bm_wood, size=1.0, 
                          matrix=Matrix.Translation((w*0.5 + 0.04, -1.1, 1.10)) @ Matrix.Diagonal((0.10, 1.10, 2.20, 1.0)))
    bmesh.ops.create_cube(bm_win, size=1.0, 
                          matrix=Matrix.Translation((w*0.5 + 0.03, -1.1, 1.10)) @ Matrix.Diagonal((0.02, 0.85, 1.95, 1.0)))

    mesh_wood = bpy.data.meshes.new("Mesh_BldgA_Wood")
    bm_wood.to_mesh(mesh_wood)
    bm_wood.free()
    obj_bldg_wood = bpy.data.objects.new("BldgA_TimberAndBalcony", mesh_wood)
    obj_bldg_wood.location = (bx, by, bz)
    obj_bldg_wood.rotation_euler = (0, 0, rot_z)
    obj_bldg_wood.data.materials.append(mats['wood'])
    col.objects.link(obj_bldg_wood)

    mesh_win = bpy.data.meshes.new("Mesh_BldgA_LitWindows")
    bm_win.to_mesh(mesh_win)
    bm_win.free()
    obj_win = bpy.data.objects.new("BldgA_LitWindows", mesh_win)
    obj_win.location = (bx, by, bz)
    obj_win.rotation_euler = (0, 0, rot_z)
    obj_win.data.materials.append(mats['window_lit'])
    col.objects.link(obj_win)

    # 4. Roof & Chimney
    mesh_roof = build_roof_mesh(w + 0.3, l + 0.3, ridge_height=1.9, overhang=0.48)
    obj_roof = bpy.data.objects.new("BldgA_Roof", mesh_roof)
    obj_roof.location = (bx, by, bz + h - 0.2)
    obj_roof.rotation_euler = (0, 0, rot_z)
    obj_roof.data.materials.append(mats['roof'])
    col.objects.link(obj_roof)

    bm_chim = bmesh.new()
    bmesh.ops.create_cube(bm_chim, size=1.0, 
                          matrix=Matrix.Translation((-w*0.20, l*0.15, h + 1.0)) @ Matrix.Diagonal((0.60, 0.60, 1.9, 1.0)))
    mesh_chim = bpy.data.meshes.new("Mesh_BldgA_Chimney")
    bm_chim.to_mesh(mesh_chim)
    bm_chim.free()
    obj_chim = bpy.data.objects.new("BldgA_Chimney", mesh_chim)
    obj_chim.location = (bx, by, bz)
    obj_chim.rotation_euler = (0, 0, rot_z)
    obj_chim.data.materials.append(mats['stone'])
    col.objects.link(obj_chim)

    # Interior Warm Point Light
    light_data = bpy.data.lights.new(name="Light_BldgA_Interior", type='POINT')
    light_data.energy = 65.0
    light_data.color = (1.0, 0.72, 0.35)
    light_data.shadow_soft_size = 0.35
    obj_light = bpy.data.objects.new("Light_BldgA_Interior", light_data)
    l_local = Vector((w*0.5 - 0.4, 0.6, 1.5))
    l_world = Vector((bx, by, bz)) + Matrix.Rotation(rot_z, 4, 'Z') @ l_local
    obj_light.location = l_world
    col.objects.link(obj_light)

    # World coordinates for flower boxes
    balcony_boxes_world = []
    for ty in [-1.10, 0.20, 1.50]:
        p_loc = Vector((w*0.5 + balc_proj - 0.12, ty, balc_z + 0.18))
        p_world = Vector((bx, by, bz)) + Matrix.Rotation(rot_z, 4, 'Z') @ p_loc
        balcony_boxes_world.append(p_world)
        
    return obj_bldg_stone, balcony_boxes_world

def build_building_B(mats, collections):
    """
    Building B (Foreground Right - The Terrace Residence)
    Placed at bx = 4.8, by = 4.0, angled ~-8° to face the lower alley.
    """
    col = collections['ENV_ARCHITECTURE']
    
    bx, by = 4.8, 4.0
    bz = get_lower_alley_z(by)
    w, l, h = 3.4, 5.2, 7.2
    rot_z = math.radians(-8.0)
    
    # 1. Stone Body
    bm_stone = bmesh.new()
    bmesh.ops.create_cube(bm_stone, size=1.0, 
                          matrix=Matrix.Translation((0, 0, h*0.5 - 0.5)) @ Matrix.Diagonal((w, l, h + 1.0, 1.0)))
    for si in range(4):
        bmesh.ops.create_cube(bm_stone, size=1.0, 
                              matrix=Matrix.Translation((-w*0.5 - 0.18 - si*0.20, -1.0, 0.12 + si*0.15)) @ Matrix.Diagonal((0.34, 1.3, 0.15, 1.0)))
    mesh_stone = bpy.data.meshes.new("Mesh_BldgB_Stone")
    bm_stone.to_mesh(mesh_stone)
    bm_stone.free()
    obj_stone = bpy.data.objects.new("BldgB_StoneStructure", mesh_stone)
    obj_stone.location = (bx, by, bz)
    obj_stone.rotation_euler = (0, 0, rot_z)
    obj_stone.data.materials.append(mats['stone'])
    col.objects.link(obj_stone)

    # 2. Roof & Chimney
    mesh_roof = build_roof_mesh(w + 0.3, l + 0.3, ridge_height=1.8, overhang=0.45)
    obj_roof = bpy.data.objects.new("BldgB_Roof", mesh_roof)
    obj_roof.location = (bx, by, bz + h - 0.2)
    obj_roof.rotation_euler = (0, 0, rot_z)
    obj_roof.data.materials.append(mats['roof'])
    col.objects.link(obj_roof)

    bm_chim = bmesh.new()
    bmesh.ops.create_cube(bm_chim, size=1.0, 
                          matrix=Matrix.Translation((w*0.20, l*0.15, h + 0.9)) @ Matrix.Diagonal((0.55, 0.55, 1.8, 1.0)))
    mesh_chim = bpy.data.meshes.new("Mesh_BldgB_Chimney")
    bm_chim.to_mesh(mesh_chim)
    bm_chim.free()
    obj_chim = bpy.data.objects.new("BldgB_Chimney", mesh_chim)
    obj_chim.location = (bx, by, bz)
    obj_chim.rotation_euler = (0, 0, rot_z)
    obj_chim.data.materials.append(mats['stone'])
    col.objects.link(obj_chim)

    # 3. Curved Wrought-Iron Balcony on -X facade
    bm_balc = bmesh.new()
    balc_r = 1.15
    balc_z = 3.1
    balc_cx = -w * 0.5
    balc_cy = 0.2
    n_segs = 16
    v_center = bm_balc.verts.new((balc_cx, balc_cy, balc_z))
    rim_verts = []
    for s in range(n_segs + 1):
        ang = math.pi * 0.5 + (s / n_segs) * math.pi
        vx = balc_cx + balc_r * math.cos(ang)
        vy = balc_cy + balc_r * math.sin(ang)
        rim_verts.append(bm_balc.verts.new((vx, vy, balc_z)))
    for s in range(n_segs):
        bm_balc.faces.new((v_center, rim_verts[s], rim_verts[s+1]))
        
    rail_h = 0.90
    for s in range(n_segs):
        v1 = rim_verts[s]
        v2 = rim_verts[s+1]
        bmesh.ops.create_cube(bm_balc, size=1.0, 
                              matrix=Matrix.Translation(((v1.co.x+v2.co.x)*0.5, (v1.co.y+v2.co.y)*0.5, balc_z + rail_h*0.5)) @ Matrix.Diagonal((0.04, 0.04, rail_h, 1.0)))
    for s in range(n_segs):
        v1 = rim_verts[s]
        v2 = rim_verts[s+1]
        bmesh.ops.create_cube(bm_balc, size=1.0, 
                              matrix=Matrix.Translation(((v1.co.x+v2.co.x)*0.5, (v1.co.y+v2.co.y)*0.5, balc_z + rail_h)) @ Matrix.Diagonal((0.07, 0.07, 0.06, 1.0)))

    mesh_balc = bpy.data.meshes.new("Mesh_BldgB_Balcony")
    bm_balc.to_mesh(mesh_balc)
    bm_balc.free()
    obj_balc = bpy.data.objects.new("BldgB_IronBalcony", mesh_balc)
    obj_balc.location = (bx, by, bz)
    obj_balc.rotation_euler = (0, 0, rot_z)
    obj_balc.data.materials.append(mats['iron'])
    col.objects.link(obj_balc)

    # 4. Windows & Arched Entrance on -X facade
    bm_wood_b = bmesh.new()
    bm_win_b = bmesh.new()
    
    # Ground floor multi-pane window
    build_window_unit(bm_wood_b, bm_win_b, pos_x=-w*0.5, pos_y=0.8, pos_z=1.35, width=1.15, height=1.25)
    # 1st Floor casement windows
    build_window_unit(bm_wood_b, bm_win_b, pos_x=-w*0.5, pos_y=-0.6, pos_z=4.10, width=0.85, height=1.20)
    build_window_unit(bm_wood_b, bm_win_b, pos_x=-w*0.5, pos_y=1.0, pos_z=4.10, width=0.85, height=1.20)
    
    # Arched door
    bmesh.ops.create_cube(bm_wood_b, size=1.0, 
                          matrix=Matrix.Translation((-w*0.5 - 0.04, -1.0, 1.25)) @ Matrix.Diagonal((0.10, 1.05, 2.10, 1.0)))
    bmesh.ops.create_cube(bm_win_b, size=1.0, 
                          matrix=Matrix.Translation((-w*0.5 - 0.03, -1.0, 1.25)) @ Matrix.Diagonal((0.02, 0.85, 1.90, 1.0)))

    mesh_wood_b = bpy.data.meshes.new("Mesh_BldgB_Wood")
    bm_wood_b.to_mesh(mesh_wood_b)
    bm_wood_b.free()
    obj_wood_b = bpy.data.objects.new("BldgB_WoodFrames", mesh_wood_b)
    obj_wood_b.location = (bx, by, bz)
    obj_wood_b.rotation_euler = (0, 0, rot_z)
    obj_wood_b.data.materials.append(mats['wood'])
    col.objects.link(obj_wood_b)

    mesh_win_b = bpy.data.meshes.new("Mesh_BldgB_LitWindows")
    bm_win_b.to_mesh(mesh_win_b)
    bm_win_b.free()
    obj_win_b = bpy.data.objects.new("BldgB_LitWindows", mesh_win_b)
    obj_win_b.location = (bx, by, bz)
    obj_win_b.rotation_euler = (0, 0, rot_z)
    obj_win_b.data.materials.append(mats['window_lit'])
    col.objects.link(obj_win_b)

    # Interior Light
    light_data = bpy.data.lights.new(name="Light_BldgB_Interior", type='POINT')
    light_data.energy = 50.0
    light_data.color = (1.0, 0.70, 0.32)
    obj_light = bpy.data.objects.new("Light_BldgB_Interior", light_data)
    l_local = Vector((-w*0.5 + 0.4, -1.0, 1.4))
    l_world = Vector((bx, by, bz)) + Matrix.Rotation(rot_z, 4, 'Z') @ l_local
    obj_light.location = l_world
    col.objects.link(obj_light)

    balc_pos_world = Vector((bx, by, bz)) + Matrix.Rotation(rot_z, 4, 'Z') @ Vector((balc_cx - balc_r*0.55, balc_cy, balc_z + 0.15))
    return obj_stone, balc_pos_world

def build_midground_village(mats, collections):
    """Cascading village houses along the S-curve, plus the Romanesque Campanile Bell Tower."""
    col = collections['ENV_ARCHITECTURE']
    
    # 1. Romanesque Campanile Bell Tower (Building D - Midground Landmark)
    tx, ty = -1.5, 20.0
    tz = get_upper_street_z(ty)
    tw, tl, th = 2.6, 2.6, 13.5
    
    bm_tower = bmesh.new()
    bmesh.ops.create_cube(bm_tower, size=1.0, 
                          matrix=Matrix.Translation((0, 0, th*0.5)) @ Matrix.Diagonal((tw, tl, th, 1.0)))
    for cz_h in [4.0, 8.0, 11.0]:
        bmesh.ops.create_cube(bm_tower, size=1.0, 
                              matrix=Matrix.Translation((0, 0, cz_h)) @ Matrix.Diagonal((tw + 0.24, tl + 0.24, 0.16, 1.0)))
    # Open Belfry Arches
    bmesh.ops.create_cube(bm_tower, size=1.0, 
                          matrix=Matrix.Translation((0, 0, 12.0)) @ Matrix.Diagonal((tw - 0.5, tl + 0.1, 1.6, 1.0)))
    # Bronze Bell
    bmesh.ops.create_cube(bm_tower, size=1.0, 
                          matrix=Matrix.Translation((0, 0, 12.0)) @ Matrix.Diagonal((0.65, 0.65, 0.75, 1.0)))
    
    v_base = [
        bm_tower.verts.new((-tw*0.55, -tl*0.55, th)),
        bm_tower.verts.new((tw*0.55, -tl*0.55, th)),
        bm_tower.verts.new((tw*0.55, tl*0.55, th)),
        bm_tower.verts.new((-tw*0.55, tl*0.55, th))
    ]
    v_apex = bm_tower.verts.new((0.0, 0.0, th + 2.5))
    bm_tower.faces.new((v_base[0], v_base[1], v_apex))
    bm_tower.faces.new((v_base[1], v_base[2], v_apex))
    bm_tower.faces.new((v_base[2], v_base[3], v_apex))
    bm_tower.faces.new((v_base[3], v_base[0], v_apex))
    
    bmesh.ops.create_cube(bm_tower, size=1.0, 
                          matrix=Matrix.Translation((0, 0, th + 3.0)) @ Matrix.Diagonal((0.06, 0.06, 1.0, 1.0)))
    bmesh.ops.create_cube(bm_tower, size=1.0, 
                          matrix=Matrix.Translation((0, 0, th + 3.2)) @ Matrix.Diagonal((0.45, 0.06, 0.06, 1.0)))

    mesh_tower = bpy.data.meshes.new("Mesh_CampanileTower")
    bm_tower.to_mesh(mesh_tower)
    bm_tower.free()
    obj_tower = bpy.data.objects.new("Campanile_BellTower", mesh_tower)
    obj_tower.location = (tx, ty, tz)
    obj_tower.data.materials.append(mats['stone'])
    col.objects.link(obj_tower)

    # 2. Cascading Staggered Village Houses
    village_configs = [
        (-3.2, 8.5, 3.2, 4.0, 4.4, 0.16, 'stucco'),
        (-2.8, 14.5, 3.4, 4.2, 4.6, -0.06, 'stone'),
        (-2.4, 20.0, 3.0, 3.6, 4.2, 0.12, 'stucco'),
        (3.4, 9.5, 3.2, 3.8, 4.6, -0.14, 'stucco'),
        (3.0, 15.5, 3.2, 3.8, 4.4, 0.08, 'stone'),
        (2.6, 21.0, 3.0, 3.6, 4.2, -0.10, 'stucco'),
        (0.2, 26.0, 3.4, 4.0, 4.5, 0.04, 'stone'),
        (2.2, 25.0, 3.2, 3.8, 4.3, -0.04, 'stucco'),
    ]
    
    for idx, (hx, hy, hw, hl, hh, hrot, hmat) in enumerate(village_configs):
        hz = get_terrain_elevation(hx, hy)
        
        bm_h = bmesh.new()
        bmesh.ops.create_cube(bm_h, size=1.0, 
                              matrix=Matrix.Translation((0, 0, hh*0.5)) @ Matrix.Diagonal((hw, hl, hh, 1.0)))
        mesh_h = bpy.data.meshes.new(f"Mesh_House_{idx}")
        bm_h.to_mesh(mesh_h)
        bm_h.free()
        obj_h = bpy.data.objects.new(f"Village_House_{idx}", mesh_h)
        obj_h.location = (hx, hy, hz)
        obj_h.rotation_euler = (0, 0, hrot)
        obj_h.data.materials.append(mats[hmat])
        col.objects.link(obj_h)
        
        mesh_hr = build_roof_mesh(hw + 0.16, hl + 0.16, ridge_height=1.3, overhang=0.30)
        obj_hr = bpy.data.objects.new(f"Village_HouseRoof_{idx}", mesh_hr)
        obj_hr.location = (hx, hy, hz + hh - 0.15)
        obj_hr.rotation_euler = (0, 0, hrot)
        obj_hr.data.materials.append(mats['roof'])
        col.objects.link(obj_hr)
        
        # Windows with frames
        bm_hw_wood = bmesh.new()
        bm_hw_win = bmesh.new()
        build_window_unit(bm_hw_wood, bm_hw_win, pos_x=0, pos_y=-hl*0.5, pos_z=1.3, width=0.90, height=1.05)
        build_window_unit(bm_hw_wood, bm_hw_win, pos_x=0, pos_y=-hl*0.5, pos_z=3.0, width=0.80, height=0.95)
        
        mesh_hw_w = bpy.data.meshes.new(f"Mesh_HouseWood_{idx}")
        bm_hw_wood.to_mesh(mesh_hw_w)
        bm_hw_wood.free()
        obj_hw_w = bpy.data.objects.new(f"Village_HouseWood_{idx}", mesh_hw_w)
        obj_hw_w.location = (hx, hy, hz)
        obj_hw_w.rotation_euler = (0, 0, hrot)
        obj_hw_w.data.materials.append(mats['wood'])
        col.objects.link(obj_hw_w)

        mesh_hw_g = bpy.data.meshes.new(f"Mesh_HouseWindows_{idx}")
        bm_hw_win.to_mesh(mesh_hw_g)
        bm_hw_win.free()
        obj_hw_g = bpy.data.objects.new(f"Village_HouseWindows_{idx}", mesh_hw_g)
        obj_hw_g.location = (hx, hy, hz)
        obj_hw_g.rotation_euler = (0, 0, hrot)
        obj_hw_g.data.materials.append(mats['window_lit'])
        col.objects.link(obj_hw_g)

# =========================================================================
# 4. BOTANICAL FLORA: HYDRANGEAS, POTS & TREES
# =========================================================================

def create_potted_hydrangea_mesh(pot_radius_top=0.20, pot_radius_bot=0.14, pot_height=0.36, is_blue=True):
    """
    Builds a complete terracotta pot + lush hydrangea plant in ONE mesh with per-face material indices!
    Slot 0: Mat_ClayPot
    Slot 1: Mat_LushLeaves
    Slot 2: Mat_HydrangeaBlue or Mat_HydrangeaPink
    """
    bm = bmesh.new()
    
    # 1. Terracotta Pot Body (Z: 0 to pot_height, material_index = 0)
    n_segs = 18
    v_bot_center = bm.verts.new((0, 0, 0))
    v_bots = [bm.verts.new((pot_radius_bot * math.cos(i * math.pi * 2 / n_segs),
                            pot_radius_bot * math.sin(i * math.pi * 2 / n_segs), 0)) for i in range(n_segs)]
    for i in range(n_segs):
        f = bm.faces.new((v_bot_center, v_bots[(i+1)%n_segs], v_bots[i]))
        f.material_index = 0
        
    v_tops = [bm.verts.new((pot_radius_top * math.cos(i * math.pi * 2 / n_segs),
                            pot_radius_top * math.sin(i * math.pi * 2 / n_segs), pot_height)) for i in range(n_segs)]
    for i in range(n_segs):
        f = bm.faces.new((v_bots[i], v_bots[(i+1)%n_segs], v_tops[(i+1)%n_segs], v_tops[i]))
        f.material_index = 0
        
    # Collar rim ring
    v_collars = [bm.verts.new((pot_radius_top * 1.10 * math.cos(i * math.pi * 2 / n_segs),
                               pot_radius_top * 1.10 * math.sin(i * math.pi * 2 / n_segs), pot_height - 0.05)) for i in range(n_segs)]
    for i in range(n_segs):
        f = bm.faces.new((v_tops[i], v_tops[(i+1)%n_segs], v_collars[(i+1)%n_segs], v_collars[i]))
        f.material_index = 0
        
    # 2. Base Green Foliage Leaves (material_index = 1)
    n_leaves = 10
    for l_idx in range(n_leaves):
        lang = l_idx * (math.pi * 2.0 / n_leaves) + (0.1 if is_blue else 0.4)
        lx = (pot_radius_top * 1.15) * math.cos(lang)
        ly = (pot_radius_top * 1.15) * math.sin(lang)
        lz = pot_height + 0.02
        faces_before = set(bm.faces)
        bmesh.ops.create_cube(bm, size=1.0, 
                              matrix=Matrix.Translation((lx, ly, lz)) @ Matrix.Diagonal((0.14, 0.14, 0.02, 1.0)))
        for f in bm.faces:
            if f not in faces_before:
                f.material_index = 1

    # 3. Dense Hydrangea Flower Pom-Poms nestled directly onto the rim (material_index = 2)
    head_centers = [
        (0.0, 0.0, pot_height + 0.04, 0.16),
        (-0.08, -0.05, pot_height + 0.02, 0.12),
        (0.08, -0.04, pot_height + 0.03, 0.12),
        (0.0, 0.08, pot_height + 0.03, 0.12),
    ]
    
    for hx, hy, hz, hrad in head_centers:
        n_florets = 22
        for f_idx in range(n_florets):
            phi = math.acos(1.0 - (f_idx / n_florets) * 0.85)
            theta = math.pi * (1.0 + 5.0 ** 0.5) * f_idx
            r = hrad * (0.85 + 0.2 * random.random())
            fx = hx + r * math.sin(phi) * math.cos(theta)
            fy = hy + r * math.sin(phi) * math.sin(theta)
            fz = hz + r * math.cos(phi) * 0.85
            
            petal_r = 0.035
            rot_f = random.random() * math.pi * 2
            for p in range(4):
                pang = rot_f + p * (math.pi * 0.5)
                px = fx + petal_r * math.cos(pang)
                py = fy + petal_r * math.sin(pang)
                pz = fz
                faces_before = set(bm.faces)
                bmesh.ops.create_cube(bm, size=1.0, 
                                      matrix=Matrix.Translation((px, py, pz)) @ Matrix.Diagonal((0.032, 0.032, 0.010, 1.0)))
                for f in bm.faces:
                    if f not in faces_before:
                        f.material_index = 2
                                      
    mesh = bpy.data.meshes.new(f"Mesh_PottedHydrangea_{'Blue' if is_blue else 'Pink'}")
    bm.to_mesh(mesh)
    bm.free()
    return mesh

def create_anime_tree_mesh(height=9.0, crown_radius=3.5):
    """Anime tree mesh with voluminous cloud-like foliage canopies."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, segments=12, cap_ends=True, radius1=0.45, radius2=0.25, depth=height*0.6)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((0, 0, height*0.3)))
    f_offsets = [
        (0.0, 0.0, height*0.75, crown_radius*1.0),
        (-crown_radius*0.4, -crown_radius*0.3, height*0.65, crown_radius*0.75),
        (crown_radius*0.4, -crown_radius*0.2, height*0.70, crown_radius*0.8),
        (0.0, crown_radius*0.35, height*0.80, crown_radius*0.7),
        (crown_radius*0.2, crown_radius*0.3, height*0.60, crown_radius*0.65),
    ]
    for ox, oy, oz, orad in f_offsets:
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=orad, 
                                   matrix=Matrix.Translation((ox, oy, oz)))
    mesh = bpy.data.meshes.new("Mesh_AnimeTree")
    bm.to_mesh(mesh)
    bm.free()
    return mesh

def build_flora_and_gardens(mats, collections, bldg_a_boxes, bldg_b_balcony):
    col = collections['ENV_VEGETATION']
    
    mesh_pothyd_blue = create_potted_hydrangea_mesh(is_blue=True)
    mesh_pothyd_pink = create_potted_hydrangea_mesh(is_blue=False)
    mesh_tree = create_anime_tree_mesh(height=8.5, crown_radius=3.0)
    
    # 1. Balcony A Planter Boxes (Pink & Blue Hydrangeas)
    for bi, box_pos in enumerate(bldg_a_boxes):
        is_blue = (bi % 2 == 0)
        p_obj = bpy.data.objects.new(f"BalcHyd_A_{bi}", mesh_pothyd_blue if is_blue else mesh_pothyd_pink)
        p_obj.location = box_pos
        p_obj.scale = (1.0, 1.0, 1.0)
        p_obj.data.materials.append(mats['pot'])
        p_obj.data.materials.append(mats['leaves'])
        p_obj.data.materials.append(mats['hyd_blue'] if is_blue else mats['hyd_pink'])
        col.objects.link(p_obj)

    # 2. Balcony B Railing (Curved Planters)
    for ci in range(5):
        ang = (ci / 4.0) * math.pi * 0.8 + 0.1
        ox = 0.90 * math.cos(ang)
        oy = -0.50 * math.sin(ang)
        is_blue = (ci % 2 == 0)
        h_obj = bpy.data.objects.new(f"BalcHyd_B_{ci}", mesh_pothyd_blue if is_blue else mesh_pothyd_pink)
        h_obj.location = bldg_b_balcony + Vector((ox, oy, 0.0))
        h_obj.scale = (1.0, 1.0, 1.0)
        h_obj.data.materials.append(mats['pot'])
        h_obj.data.materials.append(mats['leaves'])
        h_obj.data.materials.append(mats['hyd_blue'] if is_blue else mats['hyd_pink'])
        col.objects.link(h_obj)

    # 3. Potted Plants on Retaining Wall Capstones & Steps
    pot_locations = [
        # Building A base (left side of street)
        (-2.2, 1.5, False, False),
        (-2.0, 3.0, True, False),
        (-1.8, 4.5, False, False),
        # Retaining wall capstones (Z = Z_up + 0.34 + 0.14)
        (None, 0.6, True, True),
        (None, 2.5, False, True),
        (None, 6.2, True, True),
        (None, 10.5, False, True),
        (None, 15.5, True, True),
        (None, 21.0, False, True),
        # Building B steps
        (3.4, 1.8, True, False),
        (3.6, 3.2, False, False),
        (3.8, 4.8, True, False),
    ]
    
    for pi, (px, py, is_blue, on_wall) in enumerate(pot_locations):
        if on_wall:
            px = get_retaining_wall_x(py)
            pz = get_upper_street_z(py) + 0.34 + 0.14
        else:
            pz = get_terrain_elevation(px, py)
            
        obj_p = bpy.data.objects.new(f"Street_PottedHydrangea_{pi}", mesh_pothyd_blue if is_blue else mesh_pothyd_pink)
        obj_p.location = (px, py, pz)
        obj_p.scale = (0.85, 0.85, 0.85)
        obj_p.data.materials.append(mats['pot'])
        obj_p.data.materials.append(mats['leaves'])
        obj_p.data.materials.append(mats['hyd_blue'] if is_blue else mats['hyd_pink'])
        col.objects.link(obj_p)

    # 4. Foreground Large Garden Bushes (Framing corners)
    for fi in range(4):
        fx = -2.0 - (fi % 2) * 0.35
        fy = -1.2 - (fi // 2) * 0.40
        fz = get_terrain_elevation(fx, fy)
        is_blue = (fi % 2 == 0)
        fbush = bpy.data.objects.new(f"FG_Bush_L_{fi}", mesh_pothyd_blue if is_blue else mesh_pothyd_pink)
        fbush.location = (fx, fy, fz)
        fbush.scale = (1.25, 1.25, 1.25)
        fbush.data.materials.append(mats['pot'])
        fbush.data.materials.append(mats['leaves'])
        fbush.data.materials.append(mats['hyd_blue'] if is_blue else mats['hyd_pink'])
        col.objects.link(fbush)
        
    for fi in range(4):
        fx = 2.5 + (fi % 2) * 0.35
        fy = -1.0 - (fi // 2) * 0.40
        fz = get_terrain_elevation(fx, fy)
        is_blue = (fi % 2 != 0)
        fbush = bpy.data.objects.new(f"FG_Bush_R_{fi}", mesh_pothyd_blue if is_blue else mesh_pothyd_pink)
        fbush.location = (fx, fy, fz)
        fbush.scale = (1.20, 1.20, 1.20)
        fbush.data.materials.append(mats['pot'])
        fbush.data.materials.append(mats['leaves'])
        fbush.data.materials.append(mats['hyd_blue'] if is_blue else mats['hyd_pink'])
        col.objects.link(fbush)

    # 5. Hillside Trees
    tree_spots = [
        (-10.0, 24.0, 1.0),
        (-14.0, 38.0, 1.2),
        (-8.0, 50.0, 1.4),
        (8.0, 26.0, 1.0),
        (14.0, 42.0, 1.3),
        (10.0, 55.0, 1.5),
        (-4.0, 68.0, 1.7),
        (6.0, 78.0, 1.8),
    ]
    for ti, (tx, ty, tscale) in enumerate(tree_spots):
        tz = get_terrain_elevation(tx, ty)
        t_obj = bpy.data.objects.new(f"Hill_Tree_{ti}", mesh_tree)
        t_obj.location = (tx, ty, tz)
        t_obj.scale = (tscale, tscale, tscale)
        t_obj.data.materials.append(mats['leaves'])
        col.objects.link(t_obj)

# =========================================================================
# 5. NARRATIVE CHARACTERS & STORYTELLING PROPS
# =========================================================================

def build_umbrella_pedestrian(mats, collections, pos=(-0.30, 6.8, 0.0), is_blue=True):
    """
    Detailed anime pedestrian figure holding an umbrella, seen from behind walking up the street.
    """
    col = collections['ENV_PROPS']
    
    # 1. Umbrella Canopy
    bm_umb = bmesh.new()
    umb_r = 0.68
    umb_h = 0.32
    n_ribs = 14
    v_top = bm_umb.verts.new((0.0, 0.0, 1.70 + umb_h))
    rim_verts = []
    for r in range(n_ribs):
        ang = r * (math.pi * 2.0 / n_ribs)
        vx = umb_r * math.cos(ang)
        vy = umb_r * math.sin(ang)
        vz = 1.70
        rim_verts.append(bm_umb.verts.new((vx, vy, vz)))
    for r in range(n_ribs):
        r_next = (r + 1) % n_ribs
        bm_umb.faces.new((v_top, rim_verts[r], rim_verts[r_next]))
    mesh_umb = bpy.data.meshes.new("Mesh_UmbrellaCanopy")
    bm_umb.to_mesh(mesh_umb)
    bm_umb.free()
    obj_umb = bpy.data.objects.new(f"Pedestrian_Umbrella_{'Blue' if is_blue else 'Pink'}", mesh_umb)
    obj_umb.location = pos
    obj_umb.rotation_euler = (0.10, 0, 0.05)
    obj_umb.data.materials.append(mats['umb_blue'] if is_blue else mats['umb_pink'])
    col.objects.link(obj_umb)

    # 2. Body (Trench Coat, Navy Skirt, Legs & Boots)
    bm_body = bmesh.new()
    bmesh.ops.create_cube(bm_body, size=1.0, 
                          matrix=Matrix.Translation((0, 0, 1.35)) @ Matrix.Diagonal((0.025, 0.025, 0.75, 1.0)))
    bmesh.ops.create_icosphere(bm_body, subdivisions=2, radius=0.13, 
                               matrix=Matrix.Translation((0, 0, 1.45)))
    bmesh.ops.create_cube(bm_body, size=1.0, 
                          matrix=Matrix.Translation((0, 0, 1.08)) @ Matrix.Diagonal((0.38, 0.22, 0.58, 1.0)))
    v_skirt_top = [bm_body.verts.new((0.15 * math.cos(i*math.pi/6), 0.12 * math.sin(i*math.pi/6), 0.82)) for i in range(12)]
    v_skirt_bot = [bm_body.verts.new((0.26 * math.cos(i*math.pi/6), 0.20 * math.sin(i*math.pi/6), 0.44)) for i in range(12)]
    for i in range(12):
        bm_body.faces.new((v_skirt_top[i], v_skirt_top[(i+1)%12], v_skirt_bot[(i+1)%12], v_skirt_bot[i]))
    for lx in [-0.07, 0.07]:
        bmesh.ops.create_cube(bm_body, size=1.0, 
                              matrix=Matrix.Translation((lx, 0, 0.20)) @ Matrix.Diagonal((0.07, 0.12, 0.40, 1.0)))
                              
    mesh_body = bpy.data.meshes.new("Mesh_PedestrianBody")
    bm_body.to_mesh(mesh_body)
    bm_body.free()
    obj_body = bpy.data.objects.new(f"Pedestrian_Body_{'Blue' if is_blue else 'Pink'}", mesh_body)
    obj_body.location = pos
    obj_body.data.materials.append(mats['coat'])
    col.objects.link(obj_body)

def build_vintage_bicycle(mats, collections, pos=(-2.5, 2.5, 0.85)):
    """Vintage delivery bicycle leaned against Building A wall."""
    col = collections['ENV_PROPS']
    bm = bmesh.new()
    for wx in [-0.40, 0.40]:
        bmesh.ops.create_cube(bm, size=1.0, 
                              matrix=Matrix.Translation((wx, 0, 0.26)) @ Matrix.Diagonal((0.52, 0.035, 0.52, 1.0)))
    bmesh.ops.create_cube(bm, size=1.0, 
                          matrix=Matrix.Translation((0, 0, 0.42)) @ Matrix.Diagonal((0.65, 0.03, 0.32, 1.0)))
    bmesh.ops.create_cube(bm, size=1.0, 
                          matrix=Matrix.Translation((-0.40, 0, 0.68)) @ Matrix.Diagonal((0.08, 0.38, 0.04, 1.0)))
    bmesh.ops.create_cube(bm, size=1.0, 
                          matrix=Matrix.Translation((-0.48, 0, 0.58)) @ Matrix.Diagonal((0.20, 0.30, 0.16, 1.0)))
    mesh_bike = bpy.data.meshes.new("Mesh_VintageBicycle")
    bm.to_mesh(mesh_bike)
    bm.free()
    obj_bike = bpy.data.objects.new("Vintage_Bicycle", mesh_bike)
    obj_bike.location = pos
    obj_bike.rotation_euler = (0.12, 0, 0.40)
    obj_bike.data.materials.append(mats['iron'])
    col.objects.link(obj_bike)

def build_street_lanterns(mats, collections):
    """Wrought-iron wall-mounted lanterns."""
    col = collections['ENV_LIGHTING']
    lantern_positions = [
        (-2.6, 2.0, 2.4, 0.06),
        (3.0, 2.2, 2.0, -0.08),
        (-1.0, 9.5, 1.8, 0.18),
        (2.2, 9.0, 0.6, -0.14),
        (-0.2, 18.5, 0.2, 0.08),
    ]
    for li, (lx, ly, lz, lrot) in enumerate(lantern_positions):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, 
                              matrix=Matrix.Translation((0, -0.18, 0)) @ Matrix.Diagonal((0.035, 0.36, 0.035, 1.0)))
        bmesh.ops.create_cube(bm, size=1.0, 
                              matrix=Matrix.Translation((0, -0.32, -0.14)) @ Matrix.Diagonal((0.16, 0.16, 0.25, 1.0)))
        mesh_l = bpy.data.meshes.new(f"Mesh_Lantern_{li}")
        bm.to_mesh(mesh_l)
        bm.free()
        obj_l = bpy.data.objects.new(f"Street_Lantern_{li}", mesh_l)
        obj_l.location = (lx, ly, lz)
        obj_l.rotation_euler = (0, 0, lrot)
        obj_l.data.materials.append(mats['window_lit'])
        col.objects.link(obj_l)
        
        light_data = bpy.data.lights.new(name=f"PointLight_Lantern_{li}", type='POINT')
        light_data.energy = 35.0
        light_data.color = (1.0, 0.68, 0.28)
        light_data.shadow_soft_size = 0.25
        obj_p = bpy.data.objects.new(f"PointLight_Lantern_{li}", light_data)
        p_world = Vector((lx, ly, lz)) + Matrix.Rotation(lrot, 4, 'Z') @ Vector((0, -0.32, -0.14))
        obj_p.location = p_world
        col.objects.link(obj_p)

# =========================================================================
# 6. ATMOSPHERE, BACKGROUND MOUNTAINS & SKY RIG
# =========================================================================

def build_atmosphere_and_sky(mats, collections):
    col = collections['ENV_LIGHTING']
    
    # 1. Distant Mountain Ridges
    ridge_specs = [
        (45.0, 4.0, 13.0, 160.0, 0.038, "Mountain_Ridge_Near"),
        (85.0, 9.0, 22.0, 240.0, 0.024, "Mountain_Ridge_Mid"),
        (160.0, 18.0, 38.0, 340.0, 0.015, "Mountain_Ridge_Far"),
    ]
    
    for ry, rz_base, rz_h, rw, rfreq, rname in ridge_specs:
        bm = bmesh.new()
        n_pts = 60
        verts = []
        for i in range(n_pts + 1):
            gx = -rw * 0.5 + rw * (i / n_pts)
            crest = rz_base + rz_h * (0.6 + 0.4 * math.sin(gx * rfreq) * math.cos(gx * rfreq * 1.7))
            v_top = bm.verts.new((gx, ry, crest))
            v_bot = bm.verts.new((gx, ry, -5.0))
            verts.append((v_top, v_bot))
            
        for i in range(n_pts):
            t1, b1 = verts[i]
            t2, b2 = verts[i+1]
            bm.faces.new((b1, b2, t2, t1))
            
        mesh_r = bpy.data.meshes.new(f"Mesh_{rname}")
        bm.to_mesh(mesh_r)
        bm.free()
        obj_r = bpy.data.objects.new(rname, mesh_r)
        obj_r.data.materials.append(mats['hill'])
        col.objects.link(obj_r)

    # 2. Valley Mist Sheets
    mist_boxes = [
        (0.0, 38.0, 3.5, 140.0, 20.0, 7.0),
        (0.0, 75.0, 7.5, 200.0, 30.0, 11.0),
        (0.0, 140.0, 14.0, 280.0, 42.0, 15.0),
    ]
    for mi, (mx, my, mz, mw, ml, mh) in enumerate(mist_boxes):
        bm_m = bmesh.new()
        bmesh.ops.create_cube(bm_m, size=1.0, 
                              matrix=Matrix.Translation((0, 0, 0)) @ Matrix.Diagonal((mw, ml, mh, 1.0)))
        mesh_m = bpy.data.meshes.new(f"Mesh_MistVolume_{mi}")
        bm_m.to_mesh(mesh_m)
        bm_m.free()
        obj_m = bpy.data.objects.new(f"Valley_Mist_Volume_{mi}", mesh_m)
        obj_m.location = (mx, my, mz)
        obj_m.data.materials.append(mats['mist'])
        col.objects.link(obj_m)

    # 3. Sky Dome
    bm_sky = bmesh.new()
    sky_r = 300.0
    sky_h = 140.0
    n_sky = 32
    v_top_list, v_bot_list = [], []
    for s in range(n_sky + 1):
        ang = math.pi * 0.15 + (s / n_sky) * math.pi * 0.7
        sx = sky_r * math.cos(ang)
        sy = sky_r * math.sin(ang)
        v_top_list.append(bm_sky.verts.new((sx, sy, sky_h)))
        v_bot_list.append(bm_sky.verts.new((sx, sy, -10.0)))
        
    for s in range(n_sky):
        bm_sky.faces.new((v_bot_list[s], v_bot_list[s+1], v_top_list[s+1], v_top_list[s]))
        
    mesh_sky = bpy.data.meshes.new("Mesh_SkyDome")
    bm_sky.to_mesh(mesh_sky)
    bm_sky.free()
    obj_sky = bpy.data.objects.new("Sky_Backdrop_Dome", mesh_sky)
    obj_sky.data.materials.append(mats['sky'])
    col.objects.link(obj_sky)

    # 4. Sunbreak Key Light (Warm Golden Sunset Glow)
    sun_data = bpy.data.lights.new(name="Sun_Sunbreak", type='SUN')
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.84, 0.58)
    sun_data.angle = math.radians(3.0)
    obj_sun = bpy.data.objects.new("Sun_KeyLight", sun_data)
    
    sun_rot_x = math.radians(90.0 - 24.0)
    sun_rot_z = math.radians(220.0 - 180.0)
    obj_sun.rotation_euler = (sun_rot_x, 0.0, sun_rot_z)
    obj_sun.location = (0.0, 0.0, 30.0)
    col.objects.link(obj_sun)

    # 5. Ambient Sky Fill Light
    fill_data = bpy.data.lights.new(name="Sun_SkyFill", type='SUN')
    fill_data.energy = 1.1
    fill_data.color = (0.65, 0.80, 0.95)
    fill_data.angle = math.radians(25.0)
    obj_fill = bpy.data.objects.new("Sun_SkyFillLight", fill_data)
    obj_fill.rotation_euler = (math.radians(30.0), 0.0, math.radians(-50.0))
    col.objects.link(obj_fill)

# =========================================================================
# 7. CAMERA SETUP (Cinematic Framing Look-At Matrix)
# =========================================================================

def setup_camera():
    cam_data = bpy.data.cameras.new("Main_Camera")
    cam_data.lens = 35.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 20.25
    
    cam_obj = bpy.data.objects.new("Main_Camera", cam_data)
    
    # Stand on the Upper Promenade at X = -0.50, Y = -3.80, Z = 1.95
    cam_loc = Vector((-0.50, -3.80, 1.95))
    # Look down the street toward the pedestrian, village roofs and church tower
    target_loc = Vector((0.08, 13.0, 0.65))
    
    direction = target_loc - cam_loc
    rot_quat = direction.to_track_quat('-Z', 'Y')
    
    cam_obj.location = cam_loc
    cam_obj.rotation_euler = rot_quat.to_euler()
    
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    return cam_obj

# =========================================================================
# 8. MASTER SCENE BUILDER ENTRY POINT
# =========================================================================

def build_scene():
    print("Beginning procedural generation of Hillside Village After Rain...")
    st.reset()
    
    scene = bpy.context.scene
    if hasattr(scene, "view_settings"):
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
        scene.view_settings.exposure = 0.0
    
    collections = {
        'ENV_TERRAIN': st.ensure_collection("ENV_TERRAIN"),
        'ENV_ARCHITECTURE': st.ensure_collection("ENV_ARCHITECTURE"),
        'ENV_VEGETATION': st.ensure_collection("ENV_VEGETATION"),
        'ENV_PROPS': st.ensure_collection("ENV_PROPS"),
        'ENV_LIGHTING': st.ensure_collection("ENV_LIGHTING"),
    }
    
    mats = setup_materials()
    build_environment_ground(mats, collections)
    
    bldg_a, bldg_a_boxes = build_building_A(mats, collections)
    bldg_b, bldg_b_balc = build_building_B(mats, collections)
    build_midground_village(mats, collections)
    
    build_flora_and_gardens(mats, collections, bldg_a_boxes, bldg_b_balc)
    
    # Primary pedestrian with blue umbrella walking up upper street
    ped_z = get_upper_street_z(6.8)
    build_umbrella_pedestrian(mats, collections, pos=(-0.30, 6.8, ped_z), is_blue=True)
    
    # Secondary pedestrian with pink umbrella walking in lower alleyway
    low_ped_z = get_lower_alley_z(13.0)
    build_umbrella_pedestrian(mats, collections, pos=(2.2, 13.0, low_ped_z), is_blue=False)
    
    build_vintage_bicycle(mats, collections, pos=(-2.5, 2.5, get_upper_street_z(2.5)))
    build_street_lanterns(mats, collections)
    build_atmosphere_and_sky(mats, collections)
    setup_camera()
    
    st.export_blend("scene.blend")
    print("Scene generated and saved successfully to scene.blend!")

if __name__ == "__main__":
    build_scene()
