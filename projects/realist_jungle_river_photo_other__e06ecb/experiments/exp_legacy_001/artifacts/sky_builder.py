"""
Sky Dome and Atmospheric Environment Builder for Blender 5.0
Creates a rich 3000K early-morning sky dome and sun glow.
"""

import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler
import materials_lib

def create_sky_dome_shader(name="Mat_Sky_Dome_Sunrise"):
    mat = materials_lib.get_or_create_material(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (800, 0)
    
    emission = nodes.new(type='ShaderNodeEmission')
    emission.location = (500, 0)
    emission.inputs['Strength'].default_value = 1.35
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-900, 0)
    
    sep_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_xyz.location = (-700, 0)
    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    
    # 1. Vertical Sky Gradient: Horizon Golden-Peach -> Mid Sky Warm Cyan -> Zenith Deep Blue
    map_z = nodes.new(type='ShaderNodeMapRange')
    map_z.location = (-500, 100)
    map_z.inputs['From Min'].default_value = 0.0
    map_z.inputs['From Max'].default_value = 250.0
    map_z.inputs['To Min'].default_value = 0.0
    map_z.inputs['To Max'].default_value = 1.0
    links.new(sep_xyz.outputs['Z'], map_z.inputs['Value'])
    
    ramp_sky = nodes.new(type='ShaderNodeValToRGB')
    ramp_sky.location = (-250, 100)
    ramp_sky.color_ramp.elements[0].position = 0.02
    ramp_sky.color_ramp.elements[0].color = (1.0, 0.72, 0.44, 1.0) # warm golden sunrise horizon
    
    e1 = ramp_sky.color_ramp.elements.new(0.25)
    e1.color = (0.65, 0.78, 0.88, 1.0) # warm atmospheric haze
    
    ramp_sky.color_ramp.elements[1].position = 0.85
    ramp_sky.color_ramp.elements[1].color = (0.16, 0.42, 0.82, 1.0) # deep morning blue zenith
    
    links.new(map_z.outputs['Result'], ramp_sky.inputs['Fac'])
    
    # 2. Sun Disk & Golden Corona at Azimuth 238°, Elevation 14.5°
    # Convert azimuth 238 deg (from North/Y, or standard polar) to direction vector:
    sun_elev_rad = math.radians(14.5)
    sun_azim_rad = math.radians(238.0)
    sun_dir = Vector((
        math.cos(sun_elev_rad) * math.sin(sun_azim_rad),
        math.cos(sun_elev_rad) * math.cos(sun_azim_rad),
        math.sin(sun_elev_rad)
    )).normalized()
    
    # Dot product with normalized object coords to find sun halo
    vec_math_norm = nodes.new(type='ShaderNodeVectorMath')
    vec_math_norm.operation = 'NORMALIZE'
    vec_math_norm.location = (-700, -250)
    links.new(tex_coord.outputs['Object'], vec_math_norm.inputs[0])
    
    sun_vec_node = nodes.new(type='ShaderNodeCombineXYZ')
    sun_vec_node.location = (-700, -400)
    sun_vec_node.inputs['X'].default_value = sun_dir.x
    sun_vec_node.inputs['Y'].default_value = sun_dir.y
    sun_vec_node.inputs['Z'].default_value = sun_dir.z
    
    vec_dot = nodes.new(type='ShaderNodeVectorMath')
    vec_dot.operation = 'DOT_PRODUCT'
    vec_dot.location = (-500, -300)
    links.new(vec_math_norm.outputs['Vector'], vec_dot.inputs[0])
    links.new(sun_vec_node.outputs['Vector'], vec_dot.inputs[1])
    
    # Sun corona glow ramp
    ramp_sun = nodes.new(type='ShaderNodeValToRGB')
    ramp_sun.location = (-250, -300)
    ramp_sun.color_ramp.elements[0].position = 0.70
    ramp_sun.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    
    e_sun = ramp_sun.color_ramp.elements.new(0.96)
    e_sun.color = (0.85, 0.55, 0.20, 1.0) # golden halo
    
    ramp_sun.color_ramp.elements[1].position = 0.995
    ramp_sun.color_ramp.elements[1].color = (2.5, 1.8, 1.1, 1.0) # bright sun disk
    
    links.new(vec_dot.outputs['Value'], ramp_sun.inputs['Fac'])
    
    # Add sky color + sun glow
    add_sky = nodes.new(type='ShaderNodeMix')
    add_sky.data_type = 'RGBA'
    add_sky.blend_type = 'ADD'
    add_sky.location = (150, 0)
    add_sky.inputs['Factor'].default_value = 1.0
    links.new(ramp_sky.outputs['Color'], add_sky.inputs[6])
    links.new(ramp_sun.outputs['Color'], add_sky.inputs[7])
    
    links.new(add_sky.outputs[2], emission.inputs['Color'])
    links.new(emission.outputs['Emission'], output.inputs['Surface'])
    return mat

def build_sky_dome(collection, radius=320.0):
    """Create a massive sky dome hemisphere with inverted normals surrounding the scene."""
    bm = bmesh.new()
    # Create icosphere for dome
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=radius)
    
    # Remove bottom half (below Z = -10.0)
    verts_to_delete = [v for v in bm.verts if v.co.z < -10.0]
    bmesh.ops.delete(bm, geom=verts_to_delete, context='VERTS')
    
    # Flip normals inwards towards scene center
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    
    mesh = bpy.data.meshes.new("Mesh_Sky_Dome")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    
    obj = bpy.data.objects.new("Sky_Dome_Hemisphere", mesh)
    mat = create_sky_dome_shader()
    obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj
