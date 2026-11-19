"""
Hillside Village After Rain - Complete 3D Environment Generator
Target: Blender 5.0 / shape_tools
"""
import math
import random
import bpy
import bmesh
import mathutils
from mathutils import Vector, Euler, Matrix
import shape_tools as st

def setup_clean_scene():
    st.reset()
    # Set render engine to BLENDER_EEVEE
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    
    # Color management for rich anime look
    if hasattr(scene, "view_settings"):
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'Medium High Contrast'
        scene.view_settings.exposure = 0.2

# -------------------------------------------------------------------------
# Material Library Builder (Full procedural shaders)
# -------------------------------------------------------------------------
def create_materials():
    mats = {}
    
    # 1. Wet Cobblestone with Dynamic Puddles & Clamped Roughness
    mat_cobble = bpy.data.materials.new("Mat_WetCobblestone")
    mat_cobble.use_nodes = True
    nodes = mat_cobble.node_tree.nodes
    links = mat_cobble.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (5.0, 5.0, 5.0)
    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    
    # Voronoi for stone cells
    voro = nodes.new('ShaderNodeTexVoronoi')
    voro.voronoi_dimensions = '3D'
    voro.feature = 'F1'
    voro.distance = 'EUCLIDEAN'
    voro.inputs['Scale'].default_value = 3.2
    voro.inputs['Randomness'].default_value = 0.85
    links.new(mapping.outputs['Vector'], voro.inputs['Vector'])
    
    # Stone Color Variation
    ramp_color = nodes.new('ShaderNodeValToRGB')
    ramp_color.color_ramp.elements[0].position = 0.0
    ramp_color.color_ramp.elements[0].color = (0.16, 0.14, 0.12, 1.0) # Dark wet mortar
    ramp_color.color_ramp.elements.new(0.35)
    ramp_color.color_ramp.elements[1].color = (0.28, 0.24, 0.21, 1.0) # Wet charcoal stone
    ramp_color.color_ramp.elements[2].position = 1.0
    ramp_color.color_ramp.elements[2].color = (0.45, 0.38, 0.32, 1.0) # Warm sandstone highlight
    links.new(voro.outputs['Distance'], ramp_color.inputs['Fac'])
    
    # Wet Puddle Noise
    noise_puddle = nodes.new('ShaderNodeTexNoise')
    noise_puddle.inputs['Scale'].default_value = 0.8
    noise_puddle.inputs['Detail'].default_value = 2.0
    noise_puddle.inputs['Roughness'].default_value = 0.4
    links.new(tex_coord.outputs['Object'], noise_puddle.inputs['Vector'])
    
    puddle_ramp = nodes.new('ShaderNodeValToRGB')
    puddle_ramp.color_ramp.elements[0].position = 0.42
    puddle_ramp.color_ramp.elements[0].color = (0.06, 0.06, 0.06, 1.0) # Ultra-glossy puddle (clamped 0.06)
    puddle_ramp.color_ramp.elements[1].position = 0.65
    puddle_ramp.color_ramp.elements[1].color = (0.28, 0.28, 0.28, 1.0) # Damp stone (0.28)
    links.new(noise_puddle.outputs['Fac'], puddle_ramp.inputs['Fac'])
    
    # Bump / Normal for cobblestone pillowing
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.45
    bump.inputs['Distance'].default_value = 0.04
    links.new(voro.outputs['Distance'], bump.inputs['Height'])
    
    links.new(ramp_color.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(puddle_ramp.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Specular IOR Level'].default_value = 0.65
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['cobble'] = mat_cobble
    
    # 2. Ashlar Masonry & Retaining Wall Stone
    mat_stone = bpy.data.materials.new("Mat_AshlarStone")
    mat_stone.use_nodes = True
    nodes = mat_stone.node_tree.nodes
    links = mat_stone.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 4.5
    noise.inputs['Detail'].default_value = 4.0
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.1
    ramp.color_ramp.elements[0].color = (0.24, 0.21, 0.18, 1.0)
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (0.52, 0.45, 0.38, 1.0)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.35 # Wet damp stone
    bsdf.inputs['Specular IOR Level'].default_value = 0.5
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['stone'] = mat_stone

    # 3. Terracotta Roof Tiles (Rich burnt sienna with wet rain sheen)
    mat_roof = bpy.data.materials.new("Mat_TerracottaRoof")
    mat_roof.use_nodes = True
    nodes = mat_roof.node_tree.nodes
    links = mat_roof.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 8.0
    noise.inputs['Detail'].default_value = 3.0
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.38, 0.14, 0.07, 1.0) # Deep burnt terracotta
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.62, 0.28, 0.15, 1.0) # Warm clay sienna
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.15
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.15 # Rain-slick sheen
    bsdf.inputs['Specular IOR Level'].default_value = 0.6
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['roof'] = mat_roof

    # 4. Aged Dark Oak Timber
    mat_wood = bpy.data.materials.new("Mat_AgedTimber")
    mat_wood.use_nodes = True
    nodes = mat_wood.node_tree.nodes
    links = mat_wood.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1.0, 1.0, 8.0) # Wood grain stretch
    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 6.0
    noise.inputs['Detail'].default_value = 4.0
    links.new(mapping.outputs['Vector'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.1
    ramp.color_ramp.elements[0].color = (0.12, 0.08, 0.05, 1.0) # Deep espresso
    ramp.color_ramp.elements[1].position = 0.9
    ramp.color_ramp.elements[1].color = (0.24, 0.16, 0.10, 1.0) # Dark aged wood
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = 0.38
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['wood'] = mat_wood

    # 5. Stucco Plaster (Cream / Ocher)
    mat_stucco = bpy.data.materials.new("Mat_StuccoCream")
    mat_stucco.use_nodes = True
    nodes = mat_stucco.node_tree.nodes
    links = mat_stucco.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 12.0
    noise.inputs['Detail'].default_value = 2.0
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.75, 0.68, 0.58, 1.0) # Damp warm plaster
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (0.88, 0.82, 0.72, 1.0) # Cream ocher
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.55
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['stucco'] = mat_stucco

    # 6. Lit Window (Warm Golden 2700K Emission with subtle mullion glow)
    mat_win = bpy.data.materials.new("Mat_WindowLit")
    mat_win.use_nodes = True
    nodes = mat_win.node_tree.nodes
    links = mat_win.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (1.0, 0.72, 0.32, 1.0) # Amber gold
    bsdf.inputs['Emission Color'].default_value = (1.0, 0.68, 0.28, 1.0) # 2700K warm
    bsdf.inputs['Emission Strength'].default_value = 3.5
    bsdf.inputs['Roughness'].default_value = 0.1
    bsdf.inputs['Specular IOR Level'].default_value = 0.8
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['window_lit'] = mat_win

    # 7. Wrought Iron / Dark Metal
    mat_iron = bpy.data.materials.new("Mat_WroughtIron")
    mat_iron.use_nodes = True
    nodes = mat_iron.node_tree.nodes
    links = mat_iron.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.10, 0.10, 0.11, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.85
    bsdf.inputs['Roughness'].default_value = 0.25
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['iron'] = mat_iron

    # 8. Copper Patina (Verdigris Turquoise)
    mat_copper = bpy.data.materials.new("Mat_CopperPatina")
    mat_copper.use_nodes = True
    nodes = mat_copper.node_tree.nodes
    links = mat_copper.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.28, 0.52, 0.48, 1.0) # Weathered turquoise
    bsdf.inputs['Roughness'].default_value = 0.45
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['copper'] = mat_copper

    # 9. Hydrangea Dual-Tone (Blue / Periwinkle / Cyan)
    mat_hyd_blue = bpy.data.materials.new("Mat_HydrangeaBlue")
    mat_hyd_blue.use_nodes = True
    nodes = mat_hyd_blue.node_tree.nodes
    links = mat_hyd_blue.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 15.0
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.22, 0.40, 0.72, 1.0) # Deep periwinkle blue
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.35, 0.72, 0.72, 1.0) # Soft cyan
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.3
    bsdf.inputs['Subsurface Weight'].default_value = 0.25
    bsdf.inputs['Subsurface Radius'].default_value = (0.3, 0.5, 0.7)
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['hyd_blue'] = mat_hyd_blue

    # 10. Hydrangea Dual-Tone (Magenta / Rose Pink / Lilac)
    mat_hyd_pink = bpy.data.materials.new("Mat_HydrangeaPink")
    mat_hyd_pink.use_nodes = True
    nodes = mat_hyd_pink.node_tree.nodes
    links = mat_hyd_pink.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 15.0
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.78, 0.22, 0.48, 1.0) # Vivid magenta
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.95, 0.52, 0.65, 1.0) # Rose pink
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.3
    bsdf.inputs['Subsurface Weight'].default_value = 0.25
    bsdf.inputs['Subsurface Radius'].default_value = (0.7, 0.3, 0.4)
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['hyd_pink'] = mat_hyd_pink

    # 11. Lush Green Leaves (Hydrangea & Ivy)
    mat_leaves = bpy.data.materials.new("Mat_LushLeaves")
    mat_leaves.use_nodes = True
    nodes = mat_leaves.node_tree.nodes
    links = mat_leaves.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 8.0
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.10, 0.26, 0.08, 1.0) # Forest green
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (0.24, 0.48, 0.14, 1.0) # Saturated anime foliage
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.22 # Wet sheen
    bsdf.inputs['Subsurface Weight'].default_value = 0.35
    bsdf.inputs['Subsurface Radius'].default_value = (0.2, 0.6, 0.1)
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['leaves'] = mat_leaves

    # 12. Terracotta Flower Pot
    mat_pot = bpy.data.materials.new("Mat_ClayPot")
    mat_pot.use_nodes = True
    nodes = mat_pot.node_tree.nodes
    links = mat_pot.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.58, 0.28, 0.16, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.42
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['pot'] = mat_pot

    # 13. Blue Umbrella Fabric
    mat_umb_blue = bpy.data.materials.new("Mat_UmbrellaBlue")
    mat_umb_blue.use_nodes = True
    nodes = mat_umb_blue.node_tree.nodes
    links = mat_umb_blue.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.12, 0.42, 0.72, 1.0) # Cerulean blue (#2B7DB8)
    bsdf.inputs['Roughness'].default_value = 0.15 # Rain-slicked silk
    bsdf.inputs['Specular IOR Level'].default_value = 0.7
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['umb_blue'] = mat_umb_blue

    # 14. Pink Umbrella Fabric
    mat_umb_pink = bpy.data.materials.new("Mat_UmbrellaPink")
    mat_umb_pink.use_nodes = True
    nodes = mat_umb_pink.node_tree.nodes
    links = mat_umb_pink.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.82, 0.28, 0.45, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.15
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['umb_pink'] = mat_umb_pink

    # 15. Coat Fabric (Ocher Trench Coat)
    mat_coat = bpy.data.materials.new("Mat_CoatOcher")
    mat_coat.use_nodes = True
    nodes = mat_coat.node_tree.nodes
    links = mat_coat.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.76, 0.54, 0.22, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.65
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['coat'] = mat_coat

    # 16. Distant Green Hill / Mountain Shader (Atmospheric anime depth)
    mat_hill = bpy.data.materials.new("Mat_DistantHills")
    mat_hill.use_nodes = True
    nodes = mat_hill.node_tree.nodes
    links = mat_hill.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 2.0
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.14, 0.32, 0.18, 1.0) # Deep mountain pine green
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (0.28, 0.55, 0.26, 1.0) # Soft sunlit green
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.75
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['hill'] = mat_hill

    # 17. Atmospheric Sky Dome Shader
    mat_sky = bpy.data.materials.new("Mat_SkyBackdrop")
    mat_sky.use_nodes = True
    nodes = mat_sky.node_tree.nodes
    links = mat_sky.node_tree.links
    nodes.clear()
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (1.0, 0.82, 0.55, 1.0) # Golden horizon glow
    ramp.color_ramp.elements.new(0.4)
    ramp.color_ramp.elements[1].color = (0.75, 0.85, 0.95, 1.0) # Soft clearing cloud
    ramp.color_ramp.elements[2].position = 1.0
    ramp.color_ramp.elements[2].color = (0.42, 0.62, 0.82, 1.0) # Post-rain blue sky
    
    # Map Z coordinate to gradient
    sep = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tex_coord.outputs['Generated'], sep.inputs['Vector'])
    links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Emission Color'].default_value = (0.9, 0.85, 0.75, 1.0)
    bsdf.inputs['Emission Strength'].default_value = 0.4
    bsdf.inputs['Roughness'].default_value = 1.0
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    mats['sky'] = mat_sky

    return mats

print("Material module ready.")
