"""
Test mountain shader and raking lighting.
"""

import math
import random
import os
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import mathutils.noise as mn
import shape_tools as st

def update_mountain_shader_and_light():
    bpy.ops.wm.open_mainfile(filepath='scene.blend')
    
    # 1. Update Mountain Material
    mat = bpy.data.materials.get("M_Mountain_Slope_RockSnow")
    if mat:
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new('ShaderNodeOutputMaterial')
        
        # Pure Alpine Snow
        bsdf_snow = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf_snow.inputs['Base Color'].default_value = (0.95, 0.97, 1.0, 1.0)
        bsdf_snow.inputs['Roughness'].default_value = 0.38
        bsdf_snow.inputs['Subsurface Weight'].default_value = 0.35
        bsdf_snow.inputs['Subsurface Radius'].default_value = (0.85, 0.90, 0.98)
        
        # Dark Stratified Granite Rock
        bsdf_rock = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf_rock.inputs['Base Color'].default_value = (0.07, 0.08, 0.10, 1.0)
        bsdf_rock.inputs['Roughness'].default_value = 0.85
        
        geometry = nodes.new('ShaderNodeNewGeometry')
        sep_norm = nodes.new('ShaderNodeSeparateXYZ')
        links.new(geometry.outputs['Normal'], sep_norm.inputs['Vector'])
        
        tex_coord = nodes.new('ShaderNodeTexCoord')
        
        # Rock strata & micro fracture noise
        noise_strata = nodes.new('ShaderNodeTexNoise')
        noise_strata.inputs['Scale'].default_value = 0.12
        noise_strata.inputs['Detail'].default_value = 10.0
        noise_strata.inputs['Roughness'].default_value = 0.75
        links.new(tex_coord.outputs['Object'], noise_strata.inputs['Vector'])
        
        # Fine snow couloir noise
        noise_gully = nodes.new('ShaderNodeTexNoise')
        noise_gully.inputs['Scale'].default_value = 0.45
        noise_gully.inputs['Detail'].default_value = 8.0
        noise_gully.inputs['Roughness'].default_value = 0.65
        links.new(tex_coord.outputs['Object'], noise_gully.inputs['Vector'])
        
        # Slope blending: Normal.Z
        # Any slope steeper than 25 deg (Normal.Z < 0.90) shows rock & snow strata
        math_mult = nodes.new('ShaderNodeMath')
        math_mult.operation = 'MULTIPLY'
        links.new(sep_norm.outputs['Z'], math_mult.inputs[0])
        links.new(noise_strata.outputs['Fac'], math_mult.inputs[1])
        
        cramp = nodes.new('ShaderNodeValToRGB')
        cramp.color_ramp.elements[0].position = 0.38
        cramp.color_ramp.elements[0].color = (0, 0, 0, 1)  # Steep/rock = 0
        cramp.color_ramp.elements[1].position = 0.55
        cramp.color_ramp.elements[1].color = (1, 1, 1, 1)  # Snow = 1
        links.new(math_mult.outputs['Value'], cramp.inputs['Fac'])
        
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = 0.90
        bump.inputs['Distance'].default_value = 1.8
        links.new(noise_strata.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bsdf_rock.inputs['Normal'])
        
        mix_shader = nodes.new('ShaderNodeMixShader')
        links.new(cramp.outputs['Color'], mix_shader.inputs['Fac'])
        links.new(bsdf_rock.outputs['BSDF'], mix_shader.inputs[1])
        links.new(bsdf_snow.outputs['BSDF'], mix_shader.inputs[2])
        links.new(mix_shader.outputs['Shader'], out.inputs['Surface'])
        
    # 2. Update Directional Moon / Twilight Light for raking side shadows
    moon_light = bpy.data.objects.get("Exterior_Moon_SunLight")
    if moon_light:
        moon_light.data.energy = 4.5
        moon_light.data.color = (0.85, 0.92, 1.0)
        moon_light.data.angle = math.radians(2.5)
        # Raking light from upper-left casting dramatic shadows on the mountain ridges
        moon_light.rotation_euler = (math.radians(-38.0), math.radians(-32.0), math.radians(55.0))
        
    # 3. Render test frame
    scene = bpy.context.scene
    scene.cycles.samples = 24
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.filepath = os.path.abspath('preview_perspective.png')
    bpy.ops.render.render(write_still=True)
    print("Shader and lighting test complete!")

if __name__ == "__main__":
    update_mountain_shader_and_light()
