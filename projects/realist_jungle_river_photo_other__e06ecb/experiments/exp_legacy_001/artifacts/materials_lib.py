"""
High-fidelity PBR Shader Library for the Fluvial Ecotone
Targeting Blender 5.0 with full Principled BSDF v2, SSS, Transmission, and Volume Absorption.
"""

import bpy
import math

def get_or_create_material(name):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    return mat

def create_terrain_shader(name="Mat_Terrain_Master"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (900, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (600, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-1100, 0)
    
    geo = nodes.new(type='ShaderNodeNewGeometry')
    geo.location = (-1100, -300)
    
    # Noise textures
    noise_macro = nodes.new(type='ShaderNodeTexNoise')
    noise_macro.location = (-900, 200)
    noise_macro.inputs['Scale'].default_value = 0.05
    noise_macro.inputs['Detail'].default_value = 4.0
    noise_macro.inputs['Roughness'].default_value = 0.6
    links.new(tex_coord.outputs['Object'], noise_macro.inputs['Vector'])
    
    noise_detail = nodes.new(type='ShaderNodeTexNoise')
    noise_detail.location = (-900, -100)
    noise_detail.inputs['Scale'].default_value = 0.8
    noise_detail.inputs['Detail'].default_value = 8.0
    noise_detail.inputs['Roughness'].default_value = 0.7
    links.new(tex_coord.outputs['Object'], noise_detail.inputs['Vector'])
    
    noise_micro = nodes.new(type='ShaderNodeTexNoise')
    noise_micro.location = (-900, -350)
    noise_micro.inputs['Scale'].default_value = 6.0
    noise_micro.inputs['Detail'].default_value = 6.0
    links.new(tex_coord.outputs['Object'], noise_micro.inputs['Vector'])
    
    sep_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_xyz.location = (-900, 0)
    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    
    sep_norm = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_norm.location = (-900, -500)
    links.new(geo.outputs['Normal'], sep_norm.inputs['Vector'])
    
    # 1. Ferruginous Oxisol Clay for Cliff Faces
    ramp_cliff = nodes.new(type='ShaderNodeValToRGB')
    ramp_cliff.location = (-600, 300)
    ramp_cliff.color_ramp.elements[0].position = 0.0
    ramp_cliff.color_ramp.elements[0].color = (0.28, 0.11, 0.06, 1.0) # deep red oxisol
    ramp_cliff.color_ramp.elements[1].position = 1.0
    ramp_cliff.color_ramp.elements[1].color = (0.45, 0.22, 0.11, 1.0) # terracotta clay
    links.new(noise_detail.outputs['Fac'], ramp_cliff.inputs['Fac'])
    
    # 2. Humus-rich Rainforest Topsoil with Moss
    ramp_jungle = nodes.new(type='ShaderNodeValToRGB')
    ramp_jungle.location = (-600, 100)
    ramp_jungle.color_ramp.elements[0].position = 0.25
    ramp_jungle.color_ramp.elements[0].color = (0.13, 0.09, 0.05, 1.0) # dark humus
    ramp_jungle.color_ramp.elements[1].position = 0.75
    ramp_jungle.color_ramp.elements[1].color = (0.16, 0.28, 0.10, 1.0) # emerald moss
    links.new(noise_macro.outputs['Fac'], ramp_jungle.inputs['Fac'])
    
    # 3. Savanna Quartz Sand & Golden Loamy Thatch
    ramp_savanna = nodes.new(type='ShaderNodeValToRGB')
    ramp_savanna.location = (-600, -100)
    ramp_savanna.color_ramp.elements[0].position = 0.2
    ramp_savanna.color_ramp.elements[0].color = (0.52, 0.44, 0.32, 1.0) # clean sand
    ramp_savanna.color_ramp.elements[1].position = 0.8
    ramp_savanna.color_ramp.elements[1].color = (0.45, 0.39, 0.22, 1.0) # golden loamy thatch
    links.new(noise_macro.outputs['Fac'], ramp_savanna.inputs['Fac'])
    
    # Mix Cliff vs Jungle Flat based on slope (Normal Z)
    mix_cliff = nodes.new(type='ShaderNodeMix')
    mix_cliff.data_type = 'RGBA'
    mix_cliff.location = (-300, 200)
    links.new(sep_norm.outputs['Z'], mix_cliff.inputs['Factor'])
    links.new(ramp_cliff.outputs['Color'], mix_cliff.inputs[6])
    links.new(ramp_jungle.outputs['Color'], mix_cliff.inputs[7])
    
    # Mix Left Bank vs Right Bank based on X
    map_x = nodes.new(type='ShaderNodeMapRange')
    map_x.location = (-500, -250)
    map_x.inputs['From Min'].default_value = -6.0
    map_x.inputs['From Max'].default_value = 12.0
    map_x.inputs['To Min'].default_value = 0.0
    map_x.inputs['To Max'].default_value = 1.0
    links.new(sep_xyz.outputs['X'], map_x.inputs['Value'])
    
    mix_banks = nodes.new(type='ShaderNodeMix')
    mix_banks.data_type = 'RGBA'
    mix_banks.location = (-50, 100)
    links.new(map_x.outputs['Result'], mix_banks.inputs['Factor'])
    links.new(mix_cliff.outputs[2], mix_banks.inputs[6])
    links.new(ramp_savanna.outputs['Color'], mix_banks.inputs[7])
    
    # 4. Riverbed Dark Silt for Submerged Areas (Z < 0.15m)
    map_z = nodes.new(type='ShaderNodeMapRange')
    map_z.location = (-300, -400)
    map_z.inputs['From Min'].default_value = -2.5
    map_z.inputs['From Max'].default_value = 0.15
    map_z.inputs['To Min'].default_value = 1.0
    map_z.inputs['To Max'].default_value = 0.0
    links.new(sep_xyz.outputs['Z'], map_z.inputs['Value'])
    
    mix_riverbed = nodes.new(type='ShaderNodeMix')
    mix_riverbed.data_type = 'RGBA'
    mix_riverbed.location = (150, 0)
    links.new(map_z.outputs['Result'], mix_riverbed.inputs['Factor'])
    links.new(mix_banks.outputs[2], mix_riverbed.inputs[6])
    
    silt_col = nodes.new(type='ShaderNodeRGB')
    silt_col.location = (-50, -400)
    silt_col.outputs['Color'].default_value = (0.08, 0.07, 0.06, 1.0)
    links.new(silt_col.outputs['Color'], mix_riverbed.inputs[7])
    
    # 5. Capillary Wetness at Shoreline (Z in [0.0m, 0.45m])
    wet_mask = nodes.new(type='ShaderNodeMapRange')
    wet_mask.location = (-100, -200)
    wet_mask.inputs['From Min'].default_value = 0.45
    wet_mask.inputs['From Max'].default_value = 0.0
    wet_mask.inputs['To Min'].default_value = 0.0
    wet_mask.inputs['To Max'].default_value = 0.85
    links.new(sep_xyz.outputs['Z'], wet_mask.inputs['Value'])
    
    darken_wet = nodes.new(type='ShaderNodeMix')
    darken_wet.data_type = 'RGBA'
    darken_wet.location = (350, -100)
    darken_wet.inputs[7].default_value = (0.32, 0.30, 0.28, 1.0)
    links.new(wet_mask.outputs['Result'], darken_wet.inputs['Factor'])
    links.new(mix_riverbed.outputs[2], darken_wet.inputs[6])
    
    links.new(darken_wet.outputs[2], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.82
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.35
    if 'Coat Weight' in bsdf.inputs:
        links.new(wet_mask.outputs['Result'], bsdf.inputs['Coat Weight'])
        if 'Coat Roughness' in bsdf.inputs:
            bsdf.inputs['Coat Roughness'].default_value = 0.03
            
    # Surface bump
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (350, -350)
    bump.inputs['Strength'].default_value = 0.4
    bump.inputs['Distance'].default_value = 0.1
    links.new(noise_detail.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_river_water_shader(name="Mat_River_Water"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (700, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (400, 100)
    bsdf.inputs['Base Color'].default_value = (0.90, 0.95, 0.93, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.02
    bsdf.inputs['IOR'].default_value = 1.333
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 0.98
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 0.98
        
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-600, 0)
    
    noise_macro = nodes.new(type='ShaderNodeTexNoise')
    noise_macro.location = (-400, 100)
    noise_macro.inputs['Scale'].default_value = 0.4
    noise_macro.inputs['Detail'].default_value = 3.0
    links.new(tex_coord.outputs['Object'], noise_macro.inputs['Vector'])
    
    noise_micro = nodes.new(type='ShaderNodeTexNoise')
    noise_micro.location = (-400, -100)
    noise_micro.inputs['Scale'].default_value = 7.0
    noise_micro.inputs['Detail'].default_value = 4.0
    links.new(tex_coord.outputs['Object'], noise_micro.inputs['Vector'])
    
    mix_waves = nodes.new(type='ShaderNodeMix')
    mix_waves.data_type = 'FLOAT'
    mix_waves.location = (-200, 0)
    mix_waves.inputs['Factor'].default_value = 0.4
    links.new(noise_macro.outputs['Fac'], mix_waves.inputs[2])
    links.new(noise_micro.outputs['Fac'], mix_waves.inputs[3])
    
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (100, 0)
    bump.inputs['Strength'].default_value = 0.05
    bump.inputs['Distance'].default_value = 0.04
    links.new(mix_waves.outputs[0], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    
    # Beer-Lambert tannin volume absorption
    vol_absorb = nodes.new(type='ShaderNodeVolumeAbsorption')
    vol_absorb.location = (400, -200)
    vol_absorb.inputs['Color'].default_value = (0.82, 0.52, 0.25, 1.0)
    vol_absorb.inputs['Density'].default_value = 0.65
    links.new(vol_absorb.outputs['Volume'], output.inputs['Volume'])
    return mat

def create_tallgrass_shader(name="Mat_Savanna_Tallgrass"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (700, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (400, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-700, 0)
    
    sep_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_xyz.location = (-500, 0)
    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    
    ramp_grass = nodes.new(type='ShaderNodeValToRGB')
    ramp_grass.location = (-250, 0)
    ramp_grass.color_ramp.elements[0].position = 0.05
    ramp_grass.color_ramp.elements[0].color = (0.22, 0.28, 0.10, 1.0) # olive base
    
    e1 = ramp_grass.color_ramp.elements.new(0.40)
    e1.color = (0.35, 0.56, 0.18, 1.0) # chlorophyll green
    
    ramp_grass.color_ramp.elements[1].position = 0.88
    ramp_grass.color_ramp.elements[1].color = (0.90, 0.76, 0.40, 1.0) # flaxen gold plume
    
    links.new(sep_xyz.outputs['Z'], ramp_grass.inputs['Fac'])
    links.new(ramp_grass.outputs['Color'], bsdf.inputs['Base Color'])
    
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.65
        if 'Subsurface Color' in bsdf.inputs:
            bsdf.inputs['Subsurface Color'].default_value = (0.72, 0.85, 0.22, 1.0)
        if 'Subsurface Radius' in bsdf.inputs:
            bsdf.inputs['Subsurface Radius'].default_value = (0.15, 0.35, 0.05)
    elif 'Subsurface' in bsdf.inputs:
        bsdf.inputs['Subsurface'].default_value = 0.65
        
    bsdf.inputs['Roughness'].default_value = 0.26
    if 'Anisotropic' in bsdf.inputs:
        bsdf.inputs['Anisotropic'].default_value = 0.65
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.45
        
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_broadleaf_shader(name="Mat_Alocasia_Broadleaf"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (700, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (400, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-700, 0)
    
    noise_veins = nodes.new(type='ShaderNodeTexNoise')
    noise_veins.location = (-500, 0)
    noise_veins.inputs['Scale'].default_value = 12.0
    noise_veins.inputs['Detail'].default_value = 4.0
    links.new(tex_coord.outputs['Object'], noise_veins.inputs['Vector'])
    
    ramp_leaf = nodes.new(type='ShaderNodeValToRGB')
    ramp_leaf.location = (-250, 0)
    ramp_leaf.color_ramp.elements[0].position = 0.2
    ramp_leaf.color_ramp.elements[0].color = (0.07, 0.22, 0.10, 1.0) # deep emerald
    ramp_leaf.color_ramp.elements[1].position = 0.8
    ramp_leaf.color_ramp.elements[1].color = (0.16, 0.42, 0.18, 1.0) # lighter green
    links.new(noise_veins.outputs['Fac'], ramp_leaf.inputs['Fac'])
    
    links.new(ramp_leaf.outputs['Color'], bsdf.inputs['Base Color'])
    
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.45
        if 'Subsurface Color' in bsdf.inputs:
            bsdf.inputs['Subsurface Color'].default_value = (0.28, 0.68, 0.22, 1.0)
    elif 'Subsurface' in bsdf.inputs:
        bsdf.inputs['Subsurface'].default_value = 0.45
        
    bsdf.inputs['Roughness'].default_value = 0.20
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.65
        if 'Coat Roughness' in bsdf.inputs:
            bsdf.inputs['Coat Roughness'].default_value = 0.04
    elif 'Clearcoat' in bsdf.inputs:
        bsdf.inputs['Clearcoat'].default_value = 0.65
        
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_bark_shader(name="Mat_Rainforest_Bark"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (800, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (500, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-1000, 0)
    
    geo = nodes.new(type='ShaderNodeNewGeometry')
    geo.location = (-1000, -300)
    
    mapping = nodes.new(type='ShaderNodeMapping')
    mapping.location = (-800, 0)
    mapping.inputs['Scale'].default_value = (1.0, 1.0, 5.0)
    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    
    noise_bark = nodes.new(type='ShaderNodeTexNoise')
    noise_bark.location = (-600, 0)
    noise_bark.inputs['Scale'].default_value = 4.0
    noise_bark.inputs['Detail'].default_value = 6.0
    links.new(mapping.outputs['Vector'], noise_bark.inputs['Vector'])
    
    ramp_bark = nodes.new(type='ShaderNodeValToRGB')
    ramp_bark.location = (-400, 0)
    ramp_bark.color_ramp.elements[0].position = 0.2
    ramp_bark.color_ramp.elements[0].color = (0.12, 0.08, 0.05, 1.0)
    ramp_bark.color_ramp.elements[1].position = 0.8
    ramp_bark.color_ramp.elements[1].color = (0.25, 0.18, 0.12, 1.0)
    links.new(noise_bark.outputs['Fac'], ramp_bark.inputs['Fac'])
    
    # Moss on upward facing surface
    sep_norm = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_norm.location = (-800, -300)
    links.new(geo.outputs['Normal'], sep_norm.inputs['Vector'])
    
    ramp_moss = nodes.new(type='ShaderNodeValToRGB')
    ramp_moss.location = (-500, -300)
    ramp_moss.color_ramp.elements[0].position = 0.35
    ramp_moss.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_moss.color_ramp.elements[1].position = 0.75
    ramp_moss.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(sep_norm.outputs['Z'], ramp_moss.inputs['Fac'])
    
    moss_color = nodes.new(type='ShaderNodeRGB')
    moss_color.location = (-400, -450)
    moss_color.outputs['Color'].default_value = (0.14, 0.30, 0.10, 1.0)
    
    mix_moss = nodes.new(type='ShaderNodeMix')
    mix_moss.data_type = 'RGBA'
    mix_moss.location = (-100, 0)
    links.new(ramp_moss.outputs['Color'], mix_moss.inputs['Factor'])
    links.new(ramp_bark.outputs['Color'], mix_moss.inputs[6])
    links.new(moss_color.outputs['Color'], mix_moss.inputs[7])
    
    links.new(mix_moss.outputs[2], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.85
    
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (200, -200)
    bump.inputs['Strength'].default_value = 0.6
    bump.inputs['Distance'].default_value = 0.1
    links.new(noise_bark.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_fungi_shader(name="Mat_Ganoderma_Fungi"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (700, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (400, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-700, 0)
    
    wave = nodes.new(type='ShaderNodeTexWave')
    wave.location = (-500, 0)
    wave.wave_type = 'RINGS'
    wave.rings_direction = 'SPHERICAL'
    wave.inputs['Scale'].default_value = 16.0
    wave.inputs['Distortion'].default_value = 2.0
    links.new(tex_coord.outputs['Object'], wave.inputs['Vector'])
    
    ramp_fungi = nodes.new(type='ShaderNodeValToRGB')
    ramp_fungi.location = (-200, 0)
    ramp_fungi.color_ramp.elements[0].position = 0.1
    ramp_fungi.color_ramp.elements[0].color = (0.24, 0.11, 0.05, 1.0) # dark brown
    
    e1 = ramp_fungi.color_ramp.elements.new(0.5)
    e1.color = (0.48, 0.26, 0.11, 1.0) # ochre spore
    
    ramp_fungi.color_ramp.elements[1].position = 0.92
    ramp_fungi.color_ramp.elements[1].color = (0.78, 0.72, 0.55, 1.0) # cream edge
    
    links.new(wave.outputs['Color'], ramp_fungi.inputs['Fac'])
    links.new(ramp_fungi.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.65
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_fern_shader(name="Mat_Fern_Frond"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (0.16, 0.45, 0.14, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.30
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.60
        if 'Subsurface Color' in bsdf.inputs:
            bsdf.inputs['Subsurface Color'].default_value = (0.38, 0.78, 0.18, 1.0)
    elif 'Subsurface' in bsdf.inputs:
        bsdf.inputs['Subsurface'].default_value = 0.60
        
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_flower_shader(name="Mat_Heliconia_Flower"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (700, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (400, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-700, 0)
    
    sep_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_xyz.location = (-500, 0)
    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    
    ramp_flower = nodes.new(type='ShaderNodeValToRGB')
    ramp_flower.location = (-250, 0)
    ramp_flower.color_ramp.elements[0].position = 0.3
    ramp_flower.color_ramp.elements[0].color = (0.88, 0.07, 0.05, 1.0) # scarlet red
    ramp_flower.color_ramp.elements[1].position = 0.85
    ramp_flower.color_ramp.elements[1].color = (0.90, 0.88, 0.10, 1.0) # chartreuse yellow
    
    links.new(sep_xyz.outputs['X'], ramp_flower.inputs['Fac'])
    links.new(ramp_flower.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.32
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.45
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_foam_shader(name="Mat_River_Foam"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (0.94, 0.92, 0.88, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.22
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 0.45
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 0.45
        
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_hyacinth_shader(name="Mat_Water_Hyacinth"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (0.12, 0.42, 0.18, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.18
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.75
    elif 'Clearcoat' in bsdf.inputs:
        bsdf.inputs['Clearcoat'].default_value = 0.75
        
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_mist_shader(name="Mat_River_Mist"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    vol = nodes.new(type='ShaderNodeVolumeScatter')
    vol.location = (300, 0)
    vol.inputs['Color'].default_value = (0.95, 0.97, 1.0, 1.0)
    vol.inputs['Density'].default_value = 0.040
    vol.inputs['Anisotropy'].default_value = 0.72 # strong forward crepuscular god rays
    
    links.new(vol.outputs['Volume'], output.inputs['Volume'])
    return mat

def create_damselfly_shader(name="Mat_Damselfly"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (0.04, 0.48, 0.98, 1.0) # electric blue
    bsdf.inputs['Metallic'].default_value = 0.88
    bsdf.inputs['Roughness'].default_value = 0.12
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_dew_shader(name="Mat_Dew_Droplet"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.0
    bsdf.inputs['IOR'].default_value = 1.333
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 1.0
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 1.0
        
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def create_pebble_shader(name="Mat_River_Pebble"):
    mat = get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = (0.48, 0.42, 0.36, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.45
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat
