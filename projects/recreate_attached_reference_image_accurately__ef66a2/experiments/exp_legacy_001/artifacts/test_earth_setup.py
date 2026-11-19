import bpy
import bmesh
import math
import os

def create_photorealistic_earth_shader():
    mat = bpy.data.materials.new(name="Mat_Ultra_Realistic_Earth")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (1400, 0)
    
    add_shader = nodes.new(type='ShaderNodeAddShader')
    add_shader.location = (1150, 0)
    
    # --- 1. Base Hydrosphere & Ocean / Continents ---
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (850, 200)
    bsdf.inputs['Roughness'].default_value = 0.4
    bsdf.inputs['IOR'].default_value = 1.333
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-1400, 0)
    
    mapping = nodes.new(type='ShaderNodeMapping')
    mapping.location = (-1200, 0)
    # Rotation to frame the deep ocean and swirling cloud bands in the window
    mapping.inputs['Rotation'].default_value = (math.radians(22.0), math.radians(-15.0), math.radians(140.0))
    links.new(tex_coord.outputs['Generated'], mapping.inputs['Vector'])
    
    # 8K Day Texture
    day_img = bpy.data.images.load(os.path.abspath("textures/sss_earth_8k.jpg"))
    day_node = nodes.new(type='ShaderNodeTexImage')
    day_node.location = (-950, 450)
    day_node.image = day_img
    links.new(mapping.outputs['Vector'], day_node.inputs['Vector'])
    
    # 8K Specular Mask
    spec_img = bpy.data.images.load(os.path.abspath("textures/sss_specular_8k.tif"))
    spec_node = nodes.new(type='ShaderNodeTexImage')
    spec_node.location = (-950, -250)
    spec_node.image = spec_img
    links.new(mapping.outputs['Vector'], spec_node.inputs['Vector'])
    
    # 8K Cloud Texture
    cloud_img = bpy.data.images.load(os.path.abspath("textures/sss_clouds_8k.jpg"))
    cloud_node = nodes.new(type='ShaderNodeTexImage')
    cloud_node.location = (-950, 150)
    cloud_node.image = cloud_img
    links.new(mapping.outputs['Vector'], cloud_node.inputs['Vector'])
    
    # Deep ocean color grading
    ocean_tint = nodes.new(type='ShaderNodeMixRGB')
    ocean_tint.location = (-650, 450)
    ocean_tint.blend_type = 'MULTIPLY'
    ocean_tint.inputs['Fac'].default_value = 0.65
    ocean_tint.inputs['Color2'].default_value = (0.02, 0.12, 0.35, 1.0) # Deep oceanic blue
    links.new(day_node.outputs['Color'], ocean_tint.inputs['Color1'])
    
    # Cloud density ramp
    cloud_ramp = nodes.new(type='ShaderNodeValToRGB')
    cloud_ramp.location = (-650, 150)
    cloud_ramp.color_ramp.elements[0].position = 0.04
    cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cloud_ramp.color_ramp.elements[1].position = 0.70
    cloud_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(cloud_node.outputs['Color'], cloud_ramp.inputs['Fac'])
    
    # Procedural cloud detail noise
    noise1 = nodes.new(type='ShaderNodeTexNoise')
    noise1.location = (-950, -50)
    noise1.inputs['Scale'].default_value = 120.0
    noise1.inputs['Detail'].default_value = 8.0
    noise1.inputs['Roughness'].default_value = 0.7
    links.new(mapping.outputs['Vector'], noise1.inputs['Vector'])
    
    # Combine cloud texture with fine noise
    cloud_detail = nodes.new(type='ShaderNodeMixRGB')
    cloud_detail.location = (-400, 150)
    cloud_detail.blend_type = 'OVERLAY'
    cloud_detail.inputs['Fac'].default_value = 0.35
    links.new(cloud_ramp.outputs['Color'], cloud_detail.inputs['Color1'])
    links.new(noise1.outputs['Color'], cloud_detail.inputs['Color2'])
    
    # Mix Ocean Surface with Clouds
    mix_surface = nodes.new(type='ShaderNodeMixRGB')
    mix_surface.location = (-150, 350)
    mix_surface.blend_type = 'MIX'
    links.new(cloud_ramp.outputs['Color'], mix_surface.inputs['Fac'])
    links.new(ocean_tint.outputs['Color'], mix_surface.inputs['Color1'])
    
    # Pure white/sunlit cloud color
    sunlit_cloud = nodes.new(type='ShaderNodeRGB')
    sunlit_cloud.location = (-400, 350)
    sunlit_cloud.outputs['Color'].default_value = (1.1, 1.15, 1.2, 1.0)
    links.new(sunlit_cloud.outputs['Color'], mix_surface.inputs['Color2'])
    
    links.new(mix_surface.outputs['Color'], bsdf.inputs['Base Color'])
    
    # Cloud Relief & Shadow Bump
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (500, 50)
    bump.inputs['Strength'].default_value = 0.65
    bump.inputs['Distance'].default_value = 0.12
    links.new(cloud_detail.outputs['Color'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    # --- 2. Multi-Layer Rayleigh Scattering Atmospheric Fringe ---
    layer_weight = nodes.new(type='ShaderNodeLayerWeight')
    layer_weight.location = (150, -350)
    layer_weight.inputs['Blend'].default_value = 0.22
    
    atmo_ramp = nodes.new(type='ShaderNodeValToRGB')
    atmo_ramp.location = (450, -350)
    # Stop 0: 0.0 -> pitch black
    atmo_ramp.color_ramp.elements[0].position = 0.0
    atmo_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    # Stop 1: 0.35 -> deep royal blue
    s1 = atmo_ramp.color_ramp.elements.new(0.35)
    s1.color = (0.02, 0.18, 0.70, 1.0)
    # Stop 2: 0.72 -> electric azure / cyan
    s2 = atmo_ramp.color_ramp.elements.new(0.72)
    s2.color = (0.10, 0.58, 0.98, 1.0)
    # Stop 3: 0.94 -> brilliant electric cyan / white halo
    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].position = 0.95
    atmo_ramp.color_ramp.elements[len(atmo_ramp.color_ramp.elements)-1].color = (0.45, 0.88, 1.0, 1.0)
    
    links.new(layer_weight.outputs['Facing'], atmo_ramp.inputs['Fac'])
    
    atmo_emission = nodes.new(type='ShaderNodeEmission')
    atmo_emission.location = (750, -350)
    atmo_emission.inputs['Strength'].default_value = 6.0
    links.new(atmo_ramp.outputs['Color'], atmo_emission.inputs['Color'])
    
    # Combine BSDF + Atmosphere
    links.new(bsdf.outputs['BSDF'], add_shader.inputs[0])
    links.new(atmo_emission.outputs['Emission'], add_shader.inputs[1])
    links.new(add_shader.outputs['Shader'], output.inputs['Surface'])
    
    return mat

print("Updated earth shader ready.")
