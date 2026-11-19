"""
Test script to calibrate sofa orientation, fireplace wall, and mountain vista.
"""

import math
import random
import os
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import mathutils.noise as mn
import shape_tools as st

def setup_render_settings():
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    
    cycles = scene.cycles
    cycles.device = 'CPU'
    cycles.samples = 24
    cycles.preview_samples = 12
    cycles.use_adaptive_sampling = True
    cycles.adaptive_threshold = 0.015
    cycles.max_bounces = 8
    cycles.diffuse_bounces = 4
    cycles.glossy_bounces = 4
    cycles.transmission_bounces = 8
    cycles.volume_bounces = 1
    cycles.transparent_max_bounces = 12
    cycles.use_light_tree = True
    
    # Denoising
    cycles.use_denoising = True
    cycles.denoiser = 'OPENIMAGEDENOISE'
    
    # Color Management (AgX High Contrast)
    scene.display_settings.display_device = 'sRGB'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = -0.30
    scene.view_settings.gamma = 1.0

    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100

def create_camera():
    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = 19.5
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 20.25
    cam_data.shift_y = 0.038
    cam_data.shift_x = 0.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 5000.0
    
    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    cam_obj.location = (-0.15, -4.90, 1.15)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, math.radians(0.0))
    
    col = st.ensure_collection("ENV_CAMERA")
    col.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    return cam_obj

# -------------------------------------------------------------------------
# SHADERS
# -------------------------------------------------------------------------

def create_microcement_material():
    mat = bpy.data.materials.new("M_Floor_Microcement")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.64, 0.62, 0.59, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.20
    bsdf.inputs['Specular IOR Level'].default_value = 0.55
    bsdf.inputs['Coat Weight'].default_value = 0.25
    bsdf.inputs['Coat Roughness'].default_value = 0.06
    bsdf.inputs['Anisotropic'].default_value = 0.15
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise1 = nodes.new('ShaderNodeTexNoise')
    noise1.inputs['Scale'].default_value = 14.0
    noise1.inputs['Detail'].default_value = 6.0
    
    cramp = nodes.new('ShaderNodeValToRGB')
    cramp.color_ramp.elements[0].position = 0.2
    cramp.color_ramp.elements[0].color = (0.58, 0.56, 0.53, 1.0)
    cramp.color_ramp.elements[1].position = 0.8
    cramp.color_ramp.elements[1].color = (0.70, 0.68, 0.65, 1.0)
    
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.006
    bump.inputs['Distance'].default_value = 0.002
    
    links.new(tex_coord.outputs['Object'], noise1.inputs['Vector'])
    links.new(noise1.outputs['Fac'], cramp.inputs['Fac'])
    links.new(cramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(noise1.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

def create_satin_brass_material():
    mat = bpy.data.materials.new("M_Satin_Brass")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.86, 0.70, 0.32, 1.0)
        bsdf.inputs['Metallic'].default_value = 1.0
        bsdf.inputs['Roughness'].default_value = 0.28
    return mat

def create_lime_plaster_material():
    mat = bpy.data.materials.new("M_Lime_Plaster")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.90, 0.88, 0.85, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.90
    bsdf.inputs['Subsurface Weight'].default_value = 0.03
    bsdf.inputs['Subsurface Radius'].default_value = (0.08, 0.06, 0.04)
    bsdf.inputs['Subsurface Scale'].default_value = 0.05
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 55.0
    noise.inputs['Detail'].default_value = 6.0
    
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.02
    bump.inputs['Distance'].default_value = 0.002
    
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

def create_dark_mullion_material():
    mat = bpy.data.materials.new("M_Dark_Bronze_Mullion")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.04, 0.04, 0.045, 1.0)
        bsdf.inputs['Metallic'].default_value = 0.92
        bsdf.inputs['Roughness'].default_value = 0.32
    return mat

def create_clear_architectural_glass_material():
    mat = bpy.data.materials.new("M_Clear_Glass")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    mix = nodes.new('ShaderNodeMixShader')
    light_path = nodes.new('ShaderNodeLightPath')
    glass_bsdf = nodes.new('ShaderNodeBsdfGlass')
    glass_bsdf.inputs['Color'].default_value = (0.99, 1.0, 1.0, 1.0)
    glass_bsdf.inputs['Roughness'].default_value = 0.0
    glass_bsdf.inputs['IOR'].default_value = 1.50
    
    transparent_bsdf = nodes.new('ShaderNodeBsdfTransparent')
    transparent_bsdf.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    
    math_add = nodes.new('ShaderNodeMath')
    math_add.operation = 'ADD'
    links.new(light_path.outputs['Is Shadow Ray'], math_add.inputs[0])
    links.new(light_path.outputs['Is Diffuse Ray'], math_add.inputs[1])
    
    links.new(math_add.outputs['Value'], mix.inputs['Fac'])
    links.new(glass_bsdf.outputs['BSDF'], mix.inputs[1])
    links.new(transparent_bsdf.outputs['BSDF'], mix.inputs[2])
    links.new(mix.outputs['Shader'], out_node.inputs['Surface'])
    return mat

def create_boucle_fabric_material():
    mat = bpy.data.materials.new("M_Boucle_Cream")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.93, 0.91, 0.87, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.85
    bsdf.inputs['Sheen Weight'].default_value = 0.80
    bsdf.inputs['Sheen Tint'].default_value = (1.0, 0.98, 0.95, 1.0)
    bsdf.inputs['Sheen Roughness'].default_value = 0.50
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    voronoi = nodes.new('ShaderNodeTexVoronoi')
    voronoi.inputs['Scale'].default_value = 220.0
    
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.04
    bump.inputs['Distance'].default_value = 0.001
    
    links.new(tex_coord.outputs['Object'], voronoi.inputs['Vector'])
    links.new(voronoi.outputs['Distance'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

def create_flokati_rug_material():
    mat = bpy.data.materials.new("M_Flokati_Rug")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.92, 0.90, 0.86, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.88
    bsdf.inputs['Sheen Weight'].default_value = 0.95
    bsdf.inputs['Sheen Tint'].default_value = (1.0, 0.98, 0.93, 1.0)
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise1 = nodes.new('ShaderNodeTexNoise')
    noise1.inputs['Scale'].default_value = 30.0
    noise1.inputs['Detail'].default_value = 6.0
    
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.14
    bump.inputs['Distance'].default_value = 0.006
    
    links.new(tex_coord.outputs['Object'], noise1.inputs['Vector'])
    links.new(noise1.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

def create_smoked_oak_material():
    mat = bpy.data.materials.new("M_Smoked_Oak")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.11, 0.09, 0.08, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.44
    return mat

def create_basalt_hearth_material():
    mat = bpy.data.materials.new("M_Basalt_Hearth")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.85, 0.84, 0.81, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.65
    return mat

def create_flame_material():
    mat = bpy.data.materials.new("M_Linear_Flame")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Strength'].default_value = 45.0
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    sep_xyz = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tex_coord.outputs['Generated'], sep_xyz.inputs['Vector'])
    
    cramp = nodes.new('ShaderNodeValToRGB')
    cramp.color_ramp.elements[0].position = 0.0
    cramp.color_ramp.elements[0].color = (1.0, 0.98, 0.90, 1.0)
    cramp.color_ramp.elements[1].position = 0.45
    cramp.color_ramp.elements[1].color = (1.0, 0.45, 0.05, 1.0)
    el = cramp.color_ramp.elements.new(0.88)
    el.color = (0.80, 0.10, 0.01, 1.0)
    
    links.new(sep_xyz.outputs['Z'], cramp.inputs['Fac'])
    links.new(cramp.outputs['Color'], emission.inputs['Color'])
    links.new(emission.outputs['Emission'], out_node.inputs['Surface'])
    return mat

def create_bronze_totem_material():
    mat = bpy.data.materials.new("M_Bronze_Totem")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.13, 0.11, 0.09, 1.0)
        bsdf.inputs['Metallic'].default_value = 0.95
        bsdf.inputs['Roughness'].default_value = 0.35
    return mat

def create_mountain_rock_snow_material():
    mat = bpy.data.materials.new("M_Mountain_Slope_RockSnow")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    
    # Snow BSDF
    bsdf_snow = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf_snow.inputs['Base Color'].default_value = (0.92, 0.94, 0.98, 1.0)
    bsdf_snow.inputs['Roughness'].default_value = 0.50
    bsdf_snow.inputs['Subsurface Weight'].default_value = 0.35
    bsdf_snow.inputs['Subsurface Radius'].default_value = (0.8, 0.85, 0.95)
    
    # Dark Granite Rock BSDF
    bsdf_rock = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf_rock.inputs['Base Color'].default_value = (0.09, 0.10, 0.13, 1.0)
    bsdf_rock.inputs['Roughness'].default_value = 0.88
    
    # Slope and altitude blending
    geometry = nodes.new('ShaderNodeNewGeometry')
    sep_norm = nodes.new('ShaderNodeSeparateXYZ')
    links.new(geometry.outputs['Normal'], sep_norm.inputs['Vector'])
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    
    # High-frequency rock strata noise
    noise_strata = nodes.new('ShaderNodeTexNoise')
    noise_strata.inputs['Scale'].default_value = 0.15
    noise_strata.inputs['Detail'].default_value = 8.0
    noise_strata.inputs['Roughness'].default_value = 0.75
    links.new(tex_coord.outputs['Object'], noise_strata.inputs['Vector'])
    
    mix_slope = nodes.new('ShaderNodeMix')
    mix_slope.data_type = 'FLOAT'
    mix_slope.inputs['Factor'].default_value = 0.35
    links.new(sep_norm.outputs['Z'], mix_slope.inputs[2])
    links.new(noise_strata.outputs['Fac'], mix_slope.inputs[3])
    
    cramp = nodes.new('ShaderNodeValToRGB')
    cramp.color_ramp.elements[0].position = 0.52
    cramp.color_ramp.elements[0].color = (0, 0, 0, 1)  # Steep = Rock
    cramp.color_ramp.elements[1].position = 0.72
    cramp.color_ramp.elements[1].color = (1, 1, 1, 1)  # Flat = Snow
    links.new(mix_slope.outputs['Result'], cramp.inputs['Fac'])
    
    # Rock bump for rugged craggy displacement
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.65
    bump.inputs['Distance'].default_value = 2.0
    links.new(noise_strata.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf_rock.inputs['Normal'])
    
    mix_shader = nodes.new('ShaderNodeMixShader')
    links.new(cramp.outputs['Color'], mix_shader.inputs['Fac'])
    links.new(bsdf_rock.outputs['BSDF'], mix_shader.inputs[1])
    links.new(bsdf_snow.outputs['BSDF'], mix_shader.inputs[2])
    links.new(mix_shader.outputs['Shader'], out_node.inputs['Surface'])
    return mat

def create_cushion_materials():
    colors = [
        ("M_Cushion_Linen", (0.88, 0.84, 0.78, 1.0), 0.85),
        ("M_Cushion_TaupeAlpaca", (0.72, 0.68, 0.62, 1.0), 0.90),
        ("M_Cushion_CamelBoucle", (0.78, 0.70, 0.58, 1.0), 0.85),
        ("M_Cushion_BiscuitLumbar", (0.90, 0.86, 0.80, 1.0), 0.80),
        ("M_Cushion_WarmStone", (0.65, 0.61, 0.57, 1.0), 0.85),
    ]
    mats = {}
    for name, col, rough in colors:
        mat = bpy.data.materials.new(name)
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs['Base Color'].default_value = col
            bsdf.inputs['Roughness'].default_value = rough
            bsdf.inputs['Sheen Weight'].default_value = 0.6
        mats[name] = mat
    return mats

def create_glass_bottle_materials():
    bottles = {}
    for name, col, r in [
        ('amber', (0.95, 0.65, 0.25, 1.0), 0.05),
        ('olive', (0.45, 0.55, 0.30, 1.0), 0.08),
        ('flint', (0.90, 0.95, 0.98, 1.0), 0.15)
    ]:
        mat = bpy.data.materials.new(f"M_Glass_{name}")
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs['Base Color'].default_value = col
            bsdf.inputs['Roughness'].default_value = r
            bsdf.inputs['Transmission Weight'].default_value = 0.95
            bsdf.inputs['IOR'].default_value = 1.50
        bottles[name] = mat
    return bottles

# -------------------------------------------------------------------------
# GEOMETRY
# -------------------------------------------------------------------------

def add_box(bm, center, size):
    cx, cy, cz = center
    sx, sy, sz = size[0]/2, size[1]/2, size[2]/2
    verts = [
        bm.verts.new((cx - sx, cy - sy, cz - sz)),
        bm.verts.new((cx + sx, cy - sy, cz - sz)),
        bm.verts.new((cx + sx, cy + sy, cz - sz)),
        bm.verts.new((cx - sx, cy + sy, cz - sz)),
        bm.verts.new((cx - sx, cy - sy, cz + sz)),
        bm.verts.new((cx + sx, cy - sy, cz + sz)),
        bm.verts.new((cx + sx, cy + sy, cz + sz)),
        bm.verts.new((cx - sx, cy + sy, cz + sz)),
    ]
    bm.faces.new((verts[0], verts[1], verts[2], verts[3]))
    bm.faces.new((verts[4], verts[7], verts[6], verts[5]))
    bm.faces.new((verts[0], verts[4], verts[5], verts[1]))
    bm.faces.new((verts[1], verts[5], verts[6], verts[2]))
    bm.faces.new((verts[2], verts[6], verts[7], verts[3]))
    bm.faces.new((verts[3], verts[7], verts[4], verts[0]))

def build_architectural_shell(col):
    floor_mat = create_microcement_material()
    brass_mat = create_satin_brass_material()
    plaster_mat = create_lime_plaster_material()
    
    mesh = bpy.data.meshes.new("Floor_Microcement")
    bm = bmesh.new()
    add_box(bm, (0.0, -3.0, -0.50), (12.0, 8.0, 1.0))
    bm.to_mesh(mesh)
    bm.free()
    
    floor_obj = bpy.data.objects.new("Floor_Microcement", mesh)
    floor_obj.data.materials.append(floor_mat)
    col.objects.link(floor_obj)
    
    brass_mesh = bpy.data.meshes.new("Brass_Inlay_Strip")
    bm = bmesh.new()
    add_box(bm, (0.0, -2.10, 0.0005), (12.0, 0.008, 0.001))
    bm.to_mesh(brass_mesh)
    bm.free()
    brass_obj = bpy.data.objects.new("Brass_Inlay_Strip", brass_mesh)
    brass_obj.data.materials.append(brass_mat)
    col.objects.link(brass_obj)
    
    ceil_mesh = bpy.data.meshes.new("Ceiling_Plaster")
    bm = bmesh.new()
    add_box(bm, (0.0, -3.0, 3.85), (12.0, 8.0, 0.20))
    bm.to_mesh(ceil_mesh)
    bm.free()
    ceil_obj = bpy.data.objects.new("Ceiling_Plaster", ceil_mesh)
    ceil_obj.data.materials.append(plaster_mat)
    col.objects.link(ceil_obj)
    
    rear_mesh = bpy.data.meshes.new("Rear_Wall")
    bm = bmesh.new()
    add_box(bm, (0.0, -6.5, 1.875), (12.0, 0.2, 3.75))
    bm.to_mesh(rear_mesh)
    bm.free()
    rear_obj = bpy.data.objects.new("Rear_Wall", rear_mesh)
    rear_obj.data.materials.append(plaster_mat)
    col.objects.link(rear_obj)

def build_feature_fireplace_wall(col):
    plaster_mat = bpy.data.materials.get("M_Lime_Plaster")
    hearth_mat = create_basalt_hearth_material()
    flame_mat = create_flame_material()
    
    wall_mesh = bpy.data.meshes.new("Fireplace_Chimney_Wall")
    bm = bmesh.new()
    
    # Feature right wall standing at X = 2.95 to 4.20
    # Recessed horizontal firebox at Z = 0.45 to 0.88, Y = -2.85 to -1.05
    add_box(bm, (3.50, -2.40, (3.75 + 0.88)/2), (0.90, 4.8, 3.75 - 0.88)) # Upper wall above firebox
    add_box(bm, (3.50, -2.40, 0.225), (0.90, 4.8, 0.45))                  # Lower wall under firebox
    add_box(bm, (3.75, -1.95, (0.88 + 0.45)/2), (0.35, 1.80, 0.43))       # Back wall inside firebox recess
    add_box(bm, (3.50, (-0.05 - 1.05)/2, (0.88 + 0.45)/2), (0.90, 1.00, 0.43)) # Front wall right of firebox
    add_box(bm, (3.50, (-2.85 - 4.80)/2, (0.88 + 0.45)/2), (0.90, 1.95, 0.43))  # Rear wall left of firebox
    
    bm.to_mesh(wall_mesh)
    bm.free()
    wall_obj = bpy.data.objects.new("Fireplace_Chimney_Wall", wall_mesh)
    wall_obj.data.materials.append(plaster_mat)
    col.objects.link(wall_obj)
    
    # Cantilevered Stone Plinth Bench under fireplace
    hearth_mesh = bpy.data.meshes.new("Hearth_Plinth_Bench")
    bm = bmesh.new()
    add_box(bm, (3.05, -1.95, 0.13), (0.95, 2.70, 0.26))
    bm.to_mesh(hearth_mesh)
    bm.free()
    hearth_obj = bpy.data.objects.new("Hearth_Plinth_Bench", hearth_mesh)
    hearth_obj.data.materials.append(hearth_mat)
    bev = hearth_obj.modifiers.new("Bevel", 'BEVEL')
    bev.width = 0.008
    bev.segments = 2
    col.objects.link(hearth_obj)
    
    # Pebbles inside firebox
    pebble_mesh = bpy.data.meshes.new("Fireplace_Pebble_Bed")
    bm = bmesh.new()
    random.seed(42)
    for i in range(40):
        px = 3.30 + random.uniform(-0.06, 0.06)
        py = -1.15 - (i / 40.0) * 1.60 + random.uniform(-0.02, 0.02)
        pz = 0.465
        rad = random.uniform(0.022, 0.042)
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad, matrix=Matrix.Translation((px, py, pz)) @ Matrix.Scale(random.uniform(0.8, 1.3), 4, (1, 0, 0)))
    bm.to_mesh(pebble_mesh)
    bm.free()
    pebble_obj = bpy.data.objects.new("Fireplace_Pebble_Bed", pebble_mesh)
    pebble_obj.data.materials.append(hearth_mat)
    col.objects.link(pebble_obj)
    
    # Linear flame mesh
    flame_mesh = bpy.data.meshes.new("Linear_Flame_Ribbon")
    bm = bmesh.new()
    for layer in range(3):
        dx = (layer - 1) * 0.03
        for jet in range(24):
            jy = -1.15 - (jet / 24.0) * 1.60 + random.uniform(-0.02, 0.02)
            jx = 3.30 + dx + random.uniform(-0.01, 0.01)
            h = random.uniform(0.22, 0.38)
            w = random.uniform(0.04, 0.07)
            
            v0 = bm.verts.new((jx - w/2, jy, 0.47))
            v1 = bm.verts.new((jx + w/2, jy, 0.47))
            v2 = bm.verts.new((jx + w/4, jy, 0.47 + h))
            v3 = bm.verts.new((jx - w/4, jy, 0.47 + h))
            bm.faces.new((v0, v1, v2, v3))
            
    bm.to_mesh(flame_mesh)
    bm.free()
    flame_obj = bpy.data.objects.new("Linear_Flame_Ribbon", flame_mesh)
    flame_obj.data.materials.append(flame_mat)
    col.objects.link(flame_obj)
    
    # Fireplace lights
    fire_light_data = bpy.data.lights.new("Hearth_Warm_KeyLight", 'POINT')
    fire_light_data.energy = 240.0
    fire_light_data.color = (1.0, 0.52, 0.15)
    fire_light_data.shadow_soft_size = 0.25
    fire_light = bpy.data.objects.new("Hearth_Warm_KeyLight", fire_light_data)
    fire_light.location = (3.00, -1.95, 0.65)
    col.objects.link(fire_light)
    
    floor_glow_data = bpy.data.lights.new("Hearth_Floor_Glow", 'AREA')
    floor_glow_data.energy = 150.0
    floor_glow_data.color = (1.0, 0.48, 0.12)
    floor_glow_data.size = 2.0
    floor_glow_data.size_y = 0.5
    floor_glow = bpy.data.objects.new("Hearth_Floor_Glow", floor_glow_data)
    floor_glow.location = (2.80, -1.95, 0.35)
    floor_glow.rotation_euler = (0, math.radians(-45), 0)
    col.objects.link(floor_glow)
    
    # Delicate branch on left ledge of hearth plinth
    branch_mesh = bpy.data.meshes.new("Hearth_Larch_Branch")
    bm = bmesh.new()
    curve_pts = [
        (2.82, -0.75, 0.265),
        (2.86, -0.85, 0.30),
        (2.84, -0.98, 0.34),
        (2.79, -1.05, 0.40),
        (2.74, -1.12, 0.46),
    ]
    for k in range(len(curve_pts) - 1):
        p0 = Vector(curve_pts[k])
        p1 = Vector(curve_pts[k+1])
        mid = (p0 + p1) / 2
        vec = p1 - p0
        length = vec.length
        add_box(bm, mid, (0.015, 0.015, length))
    bm.to_mesh(branch_mesh)
    bm.free()
    branch_obj = bpy.data.objects.new("Hearth_Larch_Branch", branch_mesh)
    wood_mat = bpy.data.materials.get("M_Smoked_Oak")
    branch_obj.data.materials.append(wood_mat)
    col.objects.link(branch_obj)

def build_glass_curtain_wall(col):
    mullion_mat = create_dark_mullion_material()
    glass_mat = create_clear_architectural_glass_material()
    
    mull_mesh = bpy.data.meshes.new("Window_Mullions")
    bm = bmesh.new()
    
    mw = 0.032
    md = 0.070
    
    # Front ceiling & floor tracks
    add_box(bm, ((-3.60 + 3.05)/2, 0.0, 3.75 - mw/2), (3.05 - (-3.60), md, mw))
    add_box(bm, ((-3.60 + 3.05)/2, 0.0, mw/2), (3.05 - (-3.60), md, mw))
    
    # Left ceiling & floor tracks
    add_box(bm, (-3.60, (0.0 - 4.50)/2, 3.75 - mw/2), (md, 4.50, mw))
    add_box(bm, (-3.60, (0.0 - 4.50)/2, mw/2), (md, 4.50, mw))
    
    # Vertical posts
    front_posts = [-3.60, -1.35, 1.05, 3.05]
    for px in front_posts:
        add_box(bm, (px, 0.0, 3.75/2), (mw, md, 3.75))
        
    left_posts = [-2.25, -4.50]
    for py in left_posts:
        add_box(bm, (-3.60, py, 3.75/2), (md, mw, 3.75))
        
    bm.to_mesh(mull_mesh)
    bm.free()
    mull_obj = bpy.data.objects.new("Window_Mullions", mull_mesh)
    mull_obj.data.materials.append(mullion_mat)
    col.objects.link(mull_obj)
    
    # Single 2D glass planes
    glass_mesh = bpy.data.meshes.new("Window_Glass_Panes")
    bm = bmesh.new()
    
    # Pane 1 (left bay): [-3.60, -1.35]
    bm.faces.new([
        bm.verts.new((-3.60 + mw/2, 0.0, mw)),
        bm.verts.new((-1.35 - mw/2, 0.0, mw)),
        bm.verts.new((-1.35 - mw/2, 0.0, 3.75 - mw)),
        bm.verts.new((-3.60 + mw/2, 0.0, 3.75 - mw))
    ])
    # Pane 2 (center bay): [-1.35, 1.05]
    bm.faces.new([
        bm.verts.new((-1.35 + mw/2, 0.0, mw)),
        bm.verts.new((1.05 - mw/2, 0.0, mw)),
        bm.verts.new((1.05 - mw/2, 0.0, 3.75 - mw)),
        bm.verts.new((-1.35 + mw/2, 0.0, 3.75 - mw))
    ])
    # Pane 3 (right bay): [1.05, 3.05]
    bm.faces.new([
        bm.verts.new((1.05 + mw/2, 0.0, mw)),
        bm.verts.new((3.05 - mw/2, 0.0, mw)),
        bm.verts.new((3.05 - mw/2, 0.0, 3.75 - mw)),
        bm.verts.new((1.05 + mw/2, 0.0, 3.75 - mw))
    ])
    # Left return panes
    bm.faces.new([
        bm.verts.new((-3.60, 0.0 - mw/2, mw)),
        bm.verts.new((-3.60, -2.25 + mw/2, mw)),
        bm.verts.new((-3.60, -2.25 + mw/2, 3.75 - mw)),
        bm.verts.new((-3.60, 0.0 - mw/2, 3.75 - mw))
    ])
    bm.faces.new([
        bm.verts.new((-3.60, -2.25 - mw/2, mw)),
        bm.verts.new((-3.60, -4.50 + mw/2, mw)),
        bm.verts.new((-3.60, -4.50 + mw/2, 3.75 - mw)),
        bm.verts.new((-3.60, -2.25 - mw/2, 3.75 - mw))
    ])
    
    bm.to_mesh(glass_mesh)
    bm.free()
    glass_obj = bpy.data.objects.new("Window_Glass_Panes", glass_mesh)
    glass_obj.data.materials.append(glass_mat)
    col.objects.link(glass_obj)

# -------------------------------------------------------------------------
# ACCURATE SOFA ORIENTATION (Facing camera and fireplace)
# -------------------------------------------------------------------------

def build_boucle_l_sofa(col):
    boucle_mat = create_boucle_fabric_material()
    oak_mat = bpy.data.materials.get("M_Smoked_Oak")
    cushion_mats = create_cushion_materials()
    
    sofa_mesh = bpy.data.meshes.new("Sofa_Boucle_Body")
    bm = bmesh.new()
    
    # In the reference image:
    # The sofa is an L-shape situated on the left:
    # 1. Left section extending along the left window wall (X = -3.40 to -2.40, Y = -3.80 to -1.80)
    #    The backrest is along the LEFT wall (X = -3.40 to -3.20).
    # 2. Main section turning along the back (X = -2.40 to -0.70, Y = -2.80 to -1.80)
    #    The backrest is along the REAR (Y = -1.80 to -2.00).
    # The open seat faces the camera (at Y = -4.90) and the fireplace!
    
    # Left seat base & cushion
    add_box(bm, (-2.85, -3.20, 0.10), (0.95, 1.80, 0.16)) # Base
    add_box(bm, (-2.85, -3.20, 0.27), (0.92, 1.76, 0.18)) # Cushion
    
    # Back seat base & cushion
    add_box(bm, (-1.55, -2.35, 0.10), (1.65, 0.95, 0.16)) # Base
    add_box(bm, (-1.55, -2.35, 0.27), (1.60, 0.92, 0.18)) # Cushion
    
    # Backrest along left wall (X = -3.35)
    add_box(bm, (-3.32, -3.00, 0.48), (0.18, 2.20, 0.36))
    
    # Backrest along rear wall (Y = -1.90)
    add_box(bm, (-1.90, -1.90, 0.48), (2.80, 0.18, 0.36))
    
    bm.to_mesh(sofa_mesh)
    bm.free()
    sofa_obj = bpy.data.objects.new("Sofa_Boucle_Body", sofa_mesh)
    sofa_obj.data.materials.append(boucle_mat)
    
    bev = sofa_obj.modifiers.new("Bevel", 'BEVEL')
    bev.width = 0.045
    bev.segments = 3
    col.objects.link(sofa_obj)
    
    # Sofa block legs
    legs_mesh = bpy.data.meshes.new("Sofa_Legs")
    bm = bmesh.new()
    leg_coords = [
        (-3.25, -4.00), (-2.45, -4.00),
        (-3.25, -2.00), (-0.80, -2.00),
        (-0.80, -2.75), (-2.45, -2.75)
    ]
    for lx, ly in leg_coords:
        add_box(bm, (lx, ly, 0.01), (0.05, 0.05, 0.02))
    bm.to_mesh(legs_mesh)
    bm.free()
    legs_obj = bpy.data.objects.new("Sofa_Legs", legs_mesh)
    legs_obj.data.materials.append(oak_mat)
    col.objects.link(legs_obj)
    
    # Cushions styled along backrests
    cushion_data = [
        ("Cushion_Linen_Corner", (-3.10, -2.15, 0.44), (12, 10, -25), (0.45, 0.45, 0.15), "M_Cushion_Linen"),
        ("Cushion_Taupe_Mid", (-2.50, -2.12, 0.43), (15, -6, 5), (0.42, 0.42, 0.14), "M_Cushion_TaupeAlpaca"),
        ("Cushion_Camel_Boucle", (-1.95, -2.12, 0.43), (14, 5, -8), (0.40, 0.40, 0.15), "M_Cushion_CamelBoucle"),
        ("Cushion_Biscuit_Lumbar", (-1.40, -2.15, 0.40), (10, 0, 0), (0.52, 0.28, 0.13), "M_Cushion_BiscuitLumbar"),
        ("Cushion_Stone_End", (-3.15, -2.85, 0.43), (8, 12, -80), (0.42, 0.42, 0.14), "M_Cushion_WarmStone"),
    ]
    
    for c_name, c_pos, c_rot, c_size, m_name in cushion_data:
        c_mesh = bpy.data.meshes.new(c_name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=c_size, verts=bm.verts)
        bm.to_mesh(c_mesh)
        bm.free()
        
        c_obj = bpy.data.objects.new(c_name, c_mesh)
        c_obj.location = c_pos
        c_obj.rotation_euler = (math.radians(c_rot[0]), math.radians(c_rot[1]), math.radians(c_rot[2]))
        c_obj.data.materials.append(cushion_mats[m_name])
        
        bev = c_obj.modifiers.new("Bevel", 'BEVEL')
        bev.width = 0.055
        bev.segments = 3
        sub = c_obj.modifiers.new("Subsurf", 'SUBSURF')
        sub.levels = 1
        col.objects.link(c_obj)
        
    # Throw blanket draped over foreground chaise terminal
    throw_mesh = bpy.data.meshes.new("Sofa_Chunky_Throw")
    bm = bmesh.new()
    grid_res = 12
    for ix in range(grid_res):
        for iy in range(grid_res):
            gx = -3.25 + (ix / (grid_res - 1)) * 0.65
            gy = -3.65 - (iy / (grid_res - 1)) * 0.55
            if gy > -4.00:
                gz = 0.38 + 0.015 * math.sin(ix * 1.5) + 0.012 * math.cos(iy * 2.0)
            else:
                t = (-4.00 - gy) / 0.20
                gz = 0.38 - t * 0.28 + 0.015 * math.sin(ix * 2.0)
            bm.verts.new((gx, gy, gz))
            
    bm.verts.ensure_lookup_table()
    for ix in range(grid_res - 1):
        for iy in range(grid_res - 1):
            i0 = ix * grid_res + iy
            i1 = (ix + 1) * grid_res + iy
            i2 = (ix + 1) * grid_res + (iy + 1)
            i3 = ix * grid_res + (iy + 1)
            bm.faces.new((bm.verts[i0], bm.verts[i1], bm.verts[i2], bm.verts[i3]))
            
    bm.to_mesh(throw_mesh)
    bm.free()
    throw_obj = bpy.data.objects.new("Sofa_Chunky_Throw", throw_mesh)
    throw_obj.data.materials.append(boucle_mat)
    
    sol = throw_obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol.thickness = 0.016
    sub = throw_obj.modifiers.new("Subsurf", 'SUBSURF')
    sub.levels = 1
    col.objects.link(throw_obj)
    
    # Pouf next to sofa foreground
    pouf_mesh = bpy.data.meshes.new("Boiled_Wool_Pouf")
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.25, matrix=Matrix.Scale(1.0, 4, (1, 1, 0.7)))
    bm.to_mesh(pouf_mesh)
    bm.free()
    pouf_obj = bpy.data.objects.new("Boiled_Wool_Pouf", pouf_mesh)
    pouf_obj.location = (-3.35, -4.35, 0.175)
    pouf_obj.data.materials.append(cushion_mats["M_Cushion_TaupeAlpaca"])
    col.objects.link(pouf_obj)

def build_flokati_rug(col):
    rug_mat = create_flokati_rug_material()
    
    rug_mesh = bpy.data.meshes.new("Flokati_Wool_Rug")
    bm = bmesh.new()
    
    rx, ry = 3.30, 2.30
    res_x, res_y = 32, 24
    random.seed(99)
    for ix in range(res_x):
        for iy in range(res_y):
            u = ix / (res_x - 1)
            v = iy / (res_y - 1)
            gx = -0.35 - rx/2 + u * rx
            gy = -3.10 - ry/2 + v * ry
            gz = 0.022 + 0.008 * math.sin(u * 16.0) * math.cos(v * 14.0) + random.uniform(-0.003, 0.003)
            bm.verts.new((gx, gy, gz))
            
    bm.verts.ensure_lookup_table()
    for ix in range(res_x - 1):
        for iy in range(res_y - 1):
            i0 = ix * res_y + iy
            i1 = (ix + 1) * res_y + iy
            i2 = (ix + 1) * res_y + (iy + 1)
            i3 = ix * res_y + (iy + 1)
            bm.faces.new((bm.verts[i0], bm.verts[i1], bm.verts[i2], bm.verts[i3]))
            
    bm.to_mesh(rug_mesh)
    bm.free()
    rug_obj = bpy.data.objects.new("Flokati_Wool_Rug", rug_mesh)
    rug_obj.data.materials.append(rug_mat)
    
    sol = rug_obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol.thickness = 0.02
    sub = rug_obj.modifiers.new("Subsurf", 'SUBSURF')
    sub.levels = 1
    col.objects.link(rug_obj)

def build_coffee_table_and_decor(col):
    oak_mat = bpy.data.materials.get("M_Smoked_Oak")
    bottles = create_glass_bottle_materials()
    hearth_mat = bpy.data.materials.get("M_Basalt_Hearth")
    
    tbl_mesh = bpy.data.meshes.new("Smoked_Oak_Coffee_Table")
    bm = bmesh.new()
    
    # Table top
    add_box(bm, (-0.35, -3.00, 0.21), (1.25, 0.82, 0.03))
    
    # Canted legs
    leg_offsets = [
        (-0.48, -0.30), (0.48, -0.30),
        (-0.48, 0.30), (0.48, 0.30)
    ]
    for lx, ly in leg_offsets:
        add_box(bm, (-0.35 + lx, -3.00 + ly, 0.095), (0.042, 0.042, 0.19))
        
    bm.to_mesh(tbl_mesh)
    bm.free()
    tbl_obj = bpy.data.objects.new("Smoked_Oak_Coffee_Table", tbl_mesh)
    tbl_obj.data.materials.append(oak_mat)
    bev = tbl_obj.modifiers.new("Bevel", 'BEVEL')
    bev.width = 0.005
    bev.segments = 2
    col.objects.link(tbl_obj)
    
    # Ceramic bowl
    bowl_mesh = bpy.data.meshes.new("Table_Ceramic_Bowl")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.19, radius2=0.07, depth=0.065)
    bmesh.ops.translate(bm, vec=(-0.55, -3.00, 0.255), verts=bm.verts)
    bm.to_mesh(bowl_mesh)
    bm.free()
    bowl_obj = bpy.data.objects.new("Table_Ceramic_Bowl", bowl_mesh)
    bowl_obj.data.materials.append(hearth_mat)
    col.objects.link(bowl_obj)
    
    bot_mesh = bpy.data.meshes.new("Bowl_Botanicals")
    bm = bmesh.new()
    for s in range(6):
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.020, matrix=Matrix.Translation((-0.55 + random.uniform(-0.05, 0.05), -3.00 + random.uniform(-0.05, 0.05), 0.265)))
    bm.to_mesh(bot_mesh)
    bm.free()
    bot_obj = bpy.data.objects.new("Bowl_Botanicals", bot_mesh)
    bot_obj.data.materials.append(oak_mat)
    col.objects.link(bot_obj)
    
    # Bottles
    bottle_configs = [
        ("Bottle_Amber", (-0.18, -2.92, 0.225), 0.036, 0.13, bottles['amber']),
        ("Bottle_Olive", (-0.12, -2.98, 0.225), 0.030, 0.095, bottles['olive']),
        ("Bottle_Flint", (-0.15, -3.06, 0.225), 0.024, 0.065, bottles['flint']),
    ]
    for b_name, b_pos, b_rad, b_h, b_mat in bottle_configs:
        b_mesh = bpy.data.meshes.new(b_name)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=b_rad, radius2=b_rad, depth=b_h*0.75)
        bmesh.ops.translate(bm, vec=(0, 0, b_h*0.375), verts=bm.verts)
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=b_rad*0.35, radius2=b_rad*0.35, depth=b_h*0.25)
        bmesh.ops.translate(bm, vec=(0, 0, b_h*0.875), verts=bm.verts)
        bmesh.ops.translate(bm, vec=b_pos, verts=bm.verts)
        bm.to_mesh(b_mesh)
        bm.free()
        b_obj = bpy.data.objects.new(b_name, b_mesh)
        b_obj.data.materials.append(b_mat)
        col.objects.link(b_obj)
        
    # Book
    book_mesh = bpy.data.meshes.new("Table_Monograph_Book")
    bm = bmesh.new()
    add_box(bm, (0.05, -3.00, 0.235), (0.24, 0.33, 0.020))
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.028, matrix=Matrix.Translation((0.05, -3.00, 0.265)) @ Matrix.Scale(1.3, 4, (1, 0.8, 0.5)))
    bm.to_mesh(book_mesh)
    bm.free()
    book_obj = bpy.data.objects.new("Table_Monograph_Book", book_mesh)
    book_obj.data.materials.append(bpy.data.materials.get("M_Lime_Plaster"))
    col.objects.link(book_obj)

def build_bronze_totem_sculpture(col):
    totem_mat = create_bronze_totem_material()
    
    totem_mesh = bpy.data.meshes.new("Bronze_Totem_Sculpture")
    bm = bmesh.new()
    
    segments = 20
    height_steps = 18
    total_h = 1.30
    
    def profile_radius(z):
        t = z / total_h
        if t < 0.28:
            return 0.09 + 0.05 * math.sin((t / 0.28) * math.pi / 2)
        elif t < 0.78:
            tt = (t - 0.28) / 0.50
            return 0.14 - tt * 0.11
        else:
            tt = (t - 0.78) / 0.22
            return 0.03 + tt * 0.02
            
    rings = []
    for step in range(height_steps + 1):
        cz = (step / height_steps) * total_h
        cr = profile_radius(cz)
        ring_verts = []
        for s in range(segments):
            angle = (s / segments) * 2 * math.pi
            vx = 0.75 + cr * math.cos(angle)
            vy = -0.95 + cr * math.sin(angle)
            vz = cz
            ring_verts.append(bm.verts.new((vx, vy, vz)))
        rings.append(ring_verts)
        
    for step in range(height_steps):
        for s in range(segments):
            s_next = (s + 1) % segments
            v0 = rings[step][s]
            v1 = rings[step][s_next]
            v2 = rings[step+1][s_next]
            v3 = rings[step+1][s]
            bm.faces.new((v0, v1, v2, v3))
            
    bm.to_mesh(totem_mesh)
    bm.free()
    totem_obj = bpy.data.objects.new("Bronze_Totem_Sculpture", totem_mesh)
    totem_obj.data.materials.append(totem_mat)
    
    sub = totem_obj.modifiers.new("Subsurf", 'SUBSURF')
    sub.levels = 1
    col.objects.link(totem_obj)

# -------------------------------------------------------------------------
# ALPINE LANDSCAPE
# -------------------------------------------------------------------------

def get_terrain_elevation(x, y):
    # 1. Immediate snow terrace outside window (y <= 5.0)
    if y <= 5.0:
        base_z = -0.15 - 0.015 * max(0.0, y)
        sastrugi = 0.04 * math.sin(x * 0.8 + y * 0.6)
        return base_z + sastrugi * min(1.0, max(0.0, y) * 0.3)
    
    # 2. Midground Valley Basin (5.0 < y <= 35.0)
    val_t = (y - 5.0) / 30.0
    valley_base = -0.3 - 1.8 * math.sin(val_t * math.pi * 0.8) + (x / 35.0)**2 * 0.8
    moraine = 0.9 * math.sin(x * 0.18 + y * 0.12)
    
    # 3. Left Mountain Massif (x < 0.0, y > 8.0) - High rugged peak with couloirs
    dist_left = math.sqrt((x - (-24.0))**2 + (y - 32.0)**2)
    left_peak = 26.0 * math.exp(-(dist_left / 16.0)**1.5)
    left_ridge = 15.0 * math.exp(-((x - (-14.0)) / 9.0)**2) * (1.0 / (1.0 + math.exp(-(y - 12.0) / 5.0)))
    
    # 4. Right Towering Horn & Cliff Wall (x > 0.0, y > 10.0) - Massive sheer horn
    dist_right = math.sqrt((x - 22.0)**2 + (y - 28.0)**2)
    right_horn = 30.0 * math.exp(-(dist_right / 15.0)**1.5)
    right_cliff = 16.0 * (1.0 / (1.0 + math.exp(-(x - 10.0) / 3.0))) * (1.0 / (1.0 + math.exp(-(y - 10.0) / 6.0)))
    
    # 5. Distant Glacial Cirque & Saddle Peaks (y > 35.0)
    dist_cirque_l = math.sqrt((x - (-8.0))**2 + (y - 70.0)**2)
    dist_cirque_r = math.sqrt((x - 10.0)**2 + (y - 78.0)**2)
    cirque_p1 = 34.0 * math.exp(-(dist_cirque_l / 24.0)**1.7)
    cirque_p2 = 38.0 * math.exp(-(dist_cirque_r / 26.0)**1.7)
    cirque_saddle = 12.0 * (1.0 / (1.0 + math.exp(-(y - 38.0) / 14.0)))
    
    # 6. Crags & Ridges
    crags = 0.0
    for freq, amp in [(0.15, 2.2), (0.35, 1.1), (0.8, 0.45)]:
        crags += amp * math.sin(x * freq + 0.8) * math.cos(y * freq + 1.4)
        
    total_z = valley_base + moraine + left_peak + left_ridge + right_horn + right_cliff + cirque_p1 + cirque_p2 + cirque_saddle + crags
    
    # Smooth continuous blend
    blend_w = min(1.0, (y - 5.0) / 4.0)
    terrace_z = -0.15 - 0.015 * 5.0
    return (1.0 - blend_w) * terrace_z + blend_w * total_z

def build_continuous_alpine_landscape(col):
    mtn_mat = create_mountain_rock_snow_material()
    
    grid_mesh = bpy.data.meshes.new("Alpine_Continuous_Landscape")
    bm = bmesh.new()
    
    res_x = 140
    res_y = 140
    
    for ix in range(res_x):
        u = ix / (res_x - 1)
        gx = -100.0 + u * 200.0
        for iy in range(res_y):
            v = iy / (res_y - 1)
            gy = -3.0 + (v**1.25) * 160.0
            gz = get_terrain_elevation(gx, gy)
            bm.verts.new((gx, gy, gz))
            
    bm.verts.ensure_lookup_table()
    for ix in range(res_x - 1):
        for iy in range(res_y - 1):
            i0 = ix * res_y + iy
            i1 = (ix + 1) * res_y + iy
            i2 = (ix + 1) * res_y + (iy + 1)
            i3 = ix * res_y + (iy + 1)
            f = bm.faces.new((bm.verts[i0], bm.verts[i1], bm.verts[i2], bm.verts[i3]))
            f.smooth = True
            
    bm.to_mesh(grid_mesh)
    bm.free()
    
    for p in grid_mesh.polygons:
        p.use_smooth = True
        
    land_obj = bpy.data.objects.new("Alpine_Continuous_Landscape", grid_mesh)
    land_obj.data.materials.append(mtn_mat)
    col.objects.link(land_obj)
    return land_obj

def build_full_moon_and_sky(col):
    moon_mesh = bpy.data.meshes.new("Full_Moon_Disk")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=32, radius=1.8)
    bmesh.ops.rotate(bm, cent=(0,0,0), matrix=Matrix.Rotation(math.radians(90), 3, 'X'), verts=bm.verts)
    bm.to_mesh(moon_mesh)
    bm.free()
    
    moon_mat = bpy.data.materials.new("M_Full_Moon_Emitter")
    nodes = moon_mat.node_tree.nodes
    links = moon_mat.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputMaterial')
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = (0.95, 0.98, 1.0, 1.0)
    emission.inputs['Strength'].default_value = 14.0
    links.new(emission.outputs['Emission'], out_node.inputs['Surface'])
    
    moon_obj = bpy.data.objects.new("Full_Moon_Disk", moon_mesh)
    moon_obj.location = (2.8, 55.0, 24.0)
    moon_obj.data.materials.append(moon_mat)
    col.objects.link(moon_obj)

def setup_world_and_lighting():
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("Alpine_Twilight_World")
        bpy.context.scene.world = world
        
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()
    
    out_node = nodes.new('ShaderNodeOutputWorld')
    bg_node = nodes.new('ShaderNodeBackground')
    
    tex_coord = nodes.new('ShaderNodeTexCoord')
    sep_xyz = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tex_coord.outputs['Normal'], sep_xyz.inputs['Vector'])
    
    cramp = nodes.new('ShaderNodeValToRGB')
    cramp.color_ramp.elements[0].position = 0.0
    cramp.color_ramp.elements[0].color = (0.28, 0.38, 0.50, 1.0)  # Slate blue-grey horizon
    cramp.color_ramp.elements[1].position = 0.7
    cramp.color_ramp.elements[1].color = (0.07, 0.12, 0.24, 1.0)  # Deep indigo zenith
    
    links.new(sep_xyz.outputs['Z'], cramp.inputs['Fac'])
    links.new(cramp.outputs['Color'], bg_node.inputs['Color'])
    bg_node.inputs['Strength'].default_value = 1.10
    
    links.new(bg_node.outputs['Background'], out_node.inputs['Surface'])
    
    col_light = st.ensure_collection("ENV_LIGHTING")
    
    # Directional moonlight casting silver definition on peaks
    moon_light_data = bpy.data.lights.new("Exterior_Moon_SunLight", 'SUN')
    moon_light_data.energy = 2.8
    moon_light_data.color = (0.88, 0.94, 1.0)
    moon_light_data.angle = math.radians(3.0)
    
    moon_light = bpy.data.objects.new("Exterior_Moon_SunLight", moon_light_data)
    moon_light.rotation_euler = (math.radians(-32.0), math.radians(20.0), math.radians(184.0))
    col_light.objects.link(moon_light)
    
    # Ceiling spotlights
    downlight_coords = [
        ("Downlight_Table", (-0.35, -3.00, 3.72), 55.0, (1.0, 0.90, 0.75)),
        ("Downlight_PlasterWall", (2.80, -2.20, 3.72), 40.0, (1.0, 0.88, 0.72)),
        ("Downlight_Totem", (0.75, -0.95, 3.72), 35.0, (1.0, 0.90, 0.78)),
    ]
    for dl_name, dl_pos, dl_eng, dl_col in downlight_coords:
        dl_data = bpy.data.lights.new(dl_name, 'SPOT')
        dl_data.energy = dl_eng
        dl_data.color = dl_col
        dl_data.spot_size = math.radians(35.0)
        dl_data.spot_blend = 0.40
        dl_data.shadow_soft_size = 0.08
        
        dl_obj = bpy.data.objects.new(dl_name, dl_data)
        dl_obj.location = dl_pos
        dl_obj.rotation_euler = (math.radians(180.0), 0.0, 0.0)
        col_light.objects.link(dl_obj)

def build_scene():
    st.reset()
    setup_render_settings()
    
    create_camera()
    setup_world_and_lighting()
    
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_furn = st.ensure_collection("ENV_FURNITURE")
    col_ext  = st.ensure_collection("ENV_EXTERIOR")
    
    build_architectural_shell(col_arch)
    build_glass_curtain_wall(col_arch)
    build_feature_fireplace_wall(col_arch)
    
    build_boucle_l_sofa(col_furn)
    build_flokati_rug(col_furn)
    build_coffee_table_and_decor(col_furn)
    build_bronze_totem_sculpture(col_furn)
    
    land_obj = build_continuous_alpine_landscape(col_ext)
    build_full_moon_and_sky(col_ext)
    
    print("Exporting scene.blend...")
    st.export_blend("scene.blend")
    print("Scene build complete and saved to scene.blend!")

if __name__ == "__main__":
    build_scene()
