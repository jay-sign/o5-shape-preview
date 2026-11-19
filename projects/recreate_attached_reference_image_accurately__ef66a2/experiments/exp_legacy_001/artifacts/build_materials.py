import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for block in bpy.data.meshes:
        bpy.data.meshes.remove(block)
    for block in bpy.data.materials:
        bpy.data.materials.remove(block)
    for block in bpy.data.textures:
        bpy.data.textures.remove(block)
    for block in bpy.data.images:
        bpy.data.images.remove(block)
    for block in bpy.data.lights:
        bpy.data.lights.remove(block)
    for block in bpy.data.cameras:
        bpy.data.cameras.remove(block)
    for block in bpy.data.collections:
        bpy.data.collections.remove(block)

def create_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    if parent:
        parent.children.link(col)
    else:
        bpy.context.scene.collection.children.link(col)
    return col

# --- MATERIAL BUILDERS ---

def create_white_pvdf_material():
    mat = bpy.data.materials.new(name="Mat_PVDF_Wall_Panels")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (0.88, 0.90, 0.93, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.12
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['IOR'].default_value = 1.52
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.85
        bsdf.inputs['Coat Roughness'].default_value = 0.04
    elif 'Clearcoat' in bsdf.inputs:
        bsdf.inputs['Clearcoat'].default_value = 0.85
        bsdf.inputs['Clearcoat Roughness'].default_value = 0.04
        
    # Procedural micro orange peel
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-400, -200)
    
    noise = nodes.new(type='ShaderNodeTexNoise')
    noise.location = (-200, -200)
    noise.inputs['Scale'].default_value = 350.0
    noise.inputs['Detail'].default_value = 4.0
    noise.inputs['Roughness'].default_value = 0.5
    
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (50, -200)
    bump.inputs['Strength'].default_value = 0.015
    bump.inputs['Distance'].default_value = 0.002
    
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    
    return mat

def create_epoxy_floor_material():
    mat = bpy.data.materials.new(name="Mat_Epoxy_Floor_Deck")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (0.69, 0.72, 0.75, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.02
    bsdf.inputs['IOR'].default_value = 1.54
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.6
        bsdf.inputs['Coat Roughness'].default_value = 0.06
    elif 'Clearcoat' in bsdf.inputs:
        bsdf.inputs['Clearcoat'].default_value = 0.6
        bsdf.inputs['Clearcoat Roughness'].default_value = 0.06
        
    # Dual-zone roughness & subtle pedestrian wear
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-600, 0)
    
    sep_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_xyz.location = (-400, 100)
    
    ramp = nodes.new(type='ShaderNodeValToRGB')
    ramp.location = (-200, 100)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.13, 0.13, 0.13, 1.0) # center wear lane: glossier
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.24, 0.24, 0.24, 1.0) # edges: satin
    
    # Noise for micro scratches / buffing marks
    noise = nodes.new(type='ShaderNodeTexNoise')
    noise.location = (-400, -200)
    noise.inputs['Scale'].default_value = 180.0
    noise.inputs['Detail'].default_value = 6.0
    noise.inputs['Roughness'].default_value = 0.6
    
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (50, -200)
    bump.inputs['Strength'].default_value = 0.008
    bump.inputs['Distance'].default_value = 0.001
    
    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    # Map X distance from center (X=0.32)
    links.new(sep_xyz.outputs['X'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Roughness'])
    
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    
    return mat

def create_copper_trim_material():
    mat = bpy.data.materials.new(name="Mat_Safety_Copper_Trim")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (400, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 0)
    bsdf.inputs['Base Color'].default_value = (0.88, 0.32, 0.08, 1.0) # Vivid safety orange / anodized copper
    bsdf.inputs['Metallic'].default_value = 0.85
    bsdf.inputs['Roughness'].default_value = 0.28
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_dark_rubber_material():
    mat = bpy.data.materials.new(name="Mat_Dark_Rubber_Gasket")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (400, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 0)
    bsdf.inputs['Base Color'].default_value = (0.03, 0.03, 0.035, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = 0.65
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_brushed_titanium_material():
    mat = bpy.data.materials.new(name="Mat_Brushed_Titanium")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (400, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 0)
    bsdf.inputs['Base Color'].default_value = (0.75, 0.78, 0.80, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.88
    bsdf.inputs['Roughness'].default_value = 0.22
    if 'Anisotropic' in bsdf.inputs:
        bsdf.inputs['Anisotropic'].default_value = 0.6
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_window_glass_material():
    mat = bpy.data.materials.new(name="Mat_Fused_Silica_Glass")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    mix = nodes.new(type='ShaderNodeMixShader')
    mix.location = (350, 0)
    
    light_path = nodes.new(type='ShaderNodeLightPath')
    light_path.location = (100, 200)
    
    transparent = nodes.new(type='ShaderNodeBsdfTransparent')
    transparent.location = (100, -100)
    transparent.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 50)
    bsdf.inputs['Base Color'].default_value = (0.98, 1.0, 0.99, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.002
    bsdf.inputs['IOR'].default_value = 1.458
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 0.995
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 0.995
        
    links.new(light_path.outputs['Is Shadow Ray'], mix.inputs['Fac'])
    links.new(bsdf.outputs['BSDF'], mix.inputs[1])
    links.new(transparent.outputs['BSDF'], mix.inputs[2])
    links.new(mix.outputs['Shader'], output.inputs['Surface'])
    
    mat.blend_method = 'OPAQUE'
    return mat

def create_led_light_material(strength=22.0):
    mat = bpy.data.materials.new(name="Mat_LED_Diffuser")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (400, 0)
    
    emission = nodes.new(type='ShaderNodeEmission')
    emission.location = (150, 0)
    # 6000K clean white
    emission.inputs['Color'].default_value = (0.95, 0.97, 1.00, 1.0)
    emission.inputs['Strength'].default_value = strength
    
    links.new(emission.outputs['Emission'], output.inputs['Surface'])
    return mat

def create_earth_material():
    mat = bpy.data.materials.new(name="Mat_Realistic_Earth")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (1000, 0)
    
    add_shader = nodes.new(type='ShaderNodeAddShader')
    add_shader.location = (750, 0)
    
    # Base Surface Principled BSDF
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (450, 200)
    bsdf.inputs['Roughness'].default_value = 0.7
    
    # Texture Coordinate & Mapping
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-1000, 0)
    
    mapping = nodes.new(type='ShaderNodeMapping')
    mapping.location = (-800, 0)
    # Rotate texture so oceans and continents align beautifully with camera
    mapping.inputs['Rotation'].default_value = (0.0, 0.0, math.radians(205.0))
    
    links.new(tex_coord.outputs['Generated'], mapping.inputs['Vector'])
    
    # Earth Day Map
    day_tex_path = os.path.abspath("textures/sss_earth_8k.jpg")
    day_img = bpy.data.images.load(day_tex_path)
    day_node = nodes.new(type='ShaderNodeTexImage')
    day_node.location = (-550, 400)
    day_node.image = day_img
    links.new(mapping.outputs['Vector'], day_node.inputs['Vector'])
    
    # Earth Cloud Map
    cloud_tex_path = os.path.abspath("textures/sss_clouds_8k.jpg")
    cloud_img = bpy.data.images.load(cloud_tex_path)
    cloud_node = nodes.new(type='ShaderNodeTexImage')
    cloud_node.location = (-550, 100)
    cloud_node.image = cloud_img
    links.new(mapping.outputs['Vector'], cloud_node.inputs['Vector'])
    
    # Specular Map
    spec_tex_path = os.path.abspath("textures/sss_specular_8k.tif")
    if os.path.exists(spec_tex_path):
        spec_img = bpy.data.images.load(spec_tex_path)
        spec_node = nodes.new(type='ShaderNodeTexImage')
        spec_node.location = (-550, -200)
        spec_node.image = spec_img
        links.new(mapping.outputs['Vector'], spec_node.inputs['Vector'])
    else:
        spec_node = None
        
    # Mix Surface and Clouds
    mix_rgb = nodes.new(type='ShaderNodeMixRGB')
    mix_rgb.location = (-150, 300)
    mix_rgb.blend_type = 'MIX'
    
    # Color Ramp for cloud density & brilliance
    cloud_ramp = nodes.new(type='ShaderNodeValToRGB')
    cloud_ramp.location = (-300, 100)
    cloud_ramp.color_ramp.elements[0].position = 0.08
    cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cloud_ramp.color_ramp.elements[1].position = 0.85
    cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    
    links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])
    links.new(cloud_ramp.outputs['Color'], mix_rgb.inputs['Fac'])
    links.new(day_node.outputs['Color'], mix_rgb.inputs['Color1'])
    # Cloud color: crisp bright white with slight warm sunlit cast
    white_cloud = nodes.new(type='ShaderNodeRGB')
    white_cloud.location = (-350, -50)
    white_cloud.outputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    links.new(white_cloud.outputs['Color'], mix_rgb.inputs['Color2'])
    
    links.new(mix_rgb.outputs['Color'], bsdf.inputs['Base Color'])
    
    # Normal / Bump for cloud topography
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (200, -100)
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.05
    links.new(cloud_ramp.outputs['Color'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    # Atmospheric Rayleigh Scattering Fringe (Emission + Layer Weight / Fresnel)
    layer_weight = nodes.new(type='ShaderNodeLayerWeight')
    layer_weight.location = (0, -350)
    layer_weight.inputs['Blend'].default_value = 0.18
    
    atmo_ramp = nodes.new(type='ShaderNodeValToRGB')
    atmo_ramp.location = (250, -350)
    atmo_ramp.color_ramp.elements.new(0.5)
    # 0.0: exosphere / deep space
    atmo_ramp.color_ramp.elements[0].position = 0.0
    atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    # 0.65: Rayleigh azure
    atmo_ramp.color_ramp.elements[1].position = 0.65
    atmo_ramp.color_ramp.elements[1].color = (0.04, 0.30, 0.85, 1.0)
    # 0.92: Brilliant electric cyan limb
    atmo_ramp.color_ramp.elements[2].position = 0.92
    atmo_ramp.color_ramp.elements[2].color = (0.18, 0.72, 1.0, 1.0)
    
    links.new(layer_weight.outputs['Facing'], atmo_ramp.inputs['Fac'])
    
    # Invert / scale facing so limb glows
    fresnel_limb = nodes.new(type='ShaderNodeFresnel')
    fresnel_limb.location = (0, -550)
    fresnel_limb.inputs['IOR'].default_value = 1.25
    
    atmo_emission = nodes.new(type='ShaderNodeEmission')
    atmo_emission.location = (500, -350)
    atmo_emission.inputs['Strength'].default_value = 4.5
    links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])
    
    links.new(bsdf.outputs['BSDF'], add_shader.inputs[0])
    links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
    links.new(add_shader.outputs['Shader'], output.inputs['Surface'])
    
    return mat

print("Materials module defined.")
