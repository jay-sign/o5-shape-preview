"""
Ultra-Luxury Alpine Sanctuary Living Room
Exact 1:1 photorealistic procedural recreation of the reference image.
Target: Blender 5.0 / Cycles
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
    cycles.samples = 48
    cycles.preview_samples = 16
    cycles.use_adaptive_sampling = True
    cycles.adaptive_threshold = 0.010
    cycles.max_bounces = 12
    cycles.diffuse_bounces = 6
    cycles.glossy_bounces = 6
    cycles.transmission_bounces = 12
    cycles.volume_bounces = 2
    cycles.transparent_max_bounces = 16
    cycles.use_light_tree = True
    
    # Denoising
    cycles.use_denoising = True
    cycles.denoiser = 'OPENIMAGEDENOISE'
    
    # Color Management (AgX High Contrast)
    scene.display_settings.display_device = 'sRGB'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = -0.12
    scene.view_settings.gamma = 1.0

    # Resolution (16:9 1080p)
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100

def create_camera():
    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = 21.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 20.25  # Exact 16:9 sensor aspect ratio
    cam_data.shift_y = 0.038        # Perfectly frames floor, furniture, and mountains
    cam_data.shift_x = 0.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 5000.0
    
    # Depth of Field
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 3.60
    cam_data.dof.aperture_fstop = 8.0
    
    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    cam_obj.location = (-0.18, -5.60, 1.15)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, math.radians(0.0))
    
    col = st.ensure_collection("ENV_CAMERA")
    col.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    return cam_obj

# -------------------------------------------------------------------------
# MASTER MATERIALS & SHADERS
# -------------------------------------------------------------------------

def build_all_materials():
    mats = {}
    
    # 1. Microcement Floor (Diamond-honed semi-gloss with anisotropic sheen)
    m_floor = bpy.data.materials.new("M_Floor_Microcement")
    nodes = m_floor.node_tree.nodes
    links = m_floor.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.65, 0.63, 0.60, 1.0)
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
    cramp.color_ramp.elements[0].color = (0.59, 0.57, 0.54, 1.0)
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
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['floor'] = m_floor
    
    # 2. Satin Brass Expansion Inlay
    m_brass = bpy.data.materials.new("M_Satin_Brass")
    bsdf = m_brass.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.86, 0.70, 0.32, 1.0)
        bsdf.inputs['Metallic'].default_value = 1.0
        bsdf.inputs['Roughness'].default_value = 0.28
    mats['brass'] = m_brass
    
    # 3. Lime Plaster (Hand-troweled slaked Roman lime plaster)
    m_plaster = bpy.data.materials.new("M_Lime_Plaster")
    nodes = m_plaster.node_tree.nodes
    links = m_plaster.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.91, 0.89, 0.86, 1.0)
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
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['plaster'] = m_plaster
    
    # 4. Anodized Dark Bronze Mullions
    m_mull = bpy.data.materials.new("M_Dark_Bronze_Mullion")
    bsdf = m_mull.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.04, 0.04, 0.045, 1.0)
        bsdf.inputs['Metallic'].default_value = 0.92
        bsdf.inputs['Roughness'].default_value = 0.32
    mats['mullion'] = m_mull
    
    # 5. Ray-Switch Ultra-Clear Glass
    m_glass = bpy.data.materials.new("M_Clear_Glass")
    nodes = m_glass.node_tree.nodes
    links = m_glass.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    mix = nodes.new('ShaderNodeMixShader')
    light_path = nodes.new('ShaderNodeLightPath')
    glass_bsdf = nodes.new('ShaderNodeBsdfGlass')
    glass_bsdf.inputs['Color'].default_value = (0.99, 1.0, 1.0, 1.0)
    glass_bsdf.inputs['Roughness'].default_value = 0.0
    glass_bsdf.inputs['IOR'].default_value = 1.50
    transp = nodes.new('ShaderNodeBsdfTransparent')
    transp.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    math_add = nodes.new('ShaderNodeMath')
    math_add.operation = 'ADD'
    links.new(light_path.outputs['Is Shadow Ray'], math_add.inputs[0])
    links.new(light_path.outputs['Is Diffuse Ray'], math_add.inputs[1])
    links.new(math_add.outputs['Value'], mix.inputs['Fac'])
    links.new(glass_bsdf.outputs['BSDF'], mix.inputs[1])
    links.new(transp.outputs['BSDF'], mix.inputs[2])
    links.new(mix.outputs['Shader'], out.inputs['Surface'])
    mats['glass'] = m_glass
    
    # 6. Blackened Steel for Firebox Interior
    m_steel = bpy.data.materials.new("M_Blackened_Steel")
    bsdf = m_steel.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.035, 0.035, 0.04, 1.0)
        bsdf.inputs['Metallic'].default_value = 0.88
        bsdf.inputs['Roughness'].default_value = 0.45
    mats['steel'] = m_steel
    
    # 7. Smoked Oak (Coffee Table, Legs, Decor)
    m_oak = bpy.data.materials.new("M_Smoked_Oak")
    nodes = m_oak.node_tree.nodes
    links = m_oak.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.09, 0.07, 0.06, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.42
    bsdf.inputs['Specular IOR Level'].default_value = 0.50
    tex_coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1.0, 8.0, 1.0)
    wave = nodes.new('ShaderNodeTexWave')
    wave.inputs['Scale'].default_value = 6.0
    wave.inputs['Distortion'].default_value = 3.0
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.03
    bump.inputs['Distance'].default_value = 0.002
    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], wave.inputs['Vector'])
    links.new(wave.outputs['Color'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['smoked_oak'] = m_oak
    
    # 8. Basalt Stone Hearth & Ceramic Bowl
    m_hearth = bpy.data.materials.new("M_Basalt_Hearth")
    nodes = m_hearth.node_tree.nodes
    links = m_hearth.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.24, 0.23, 0.22, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.65
    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 40.0
    noise.inputs['Detail'].default_value = 6.0
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.035
    bump.inputs['Distance'].default_value = 0.002
    links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['basalt'] = m_hearth
    
    # 9. Bouclé Cream Fabric (Textured Italian wool bouclé)
    m_boucle = bpy.data.materials.new("M_Boucle_Cream")
    nodes = m_boucle.node_tree.nodes
    links = m_boucle.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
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
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['boucle'] = m_boucle
    
    # 10. Flokati Wool Area Rug
    m_rug = bpy.data.materials.new("M_Flokati_Rug")
    nodes = m_rug.node_tree.nodes
    links = m_rug.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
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
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mats['rug'] = m_rug
    
    # 11. Dark Bronze Totem Sculpture
    m_totem = bpy.data.materials.new("M_Bronze_Totem")
    bsdf = m_totem.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.12, 0.10, 0.08, 1.0)
        bsdf.inputs['Metallic'].default_value = 0.95
        bsdf.inputs['Roughness'].default_value = 0.35
    mats['totem'] = m_totem
    
    # 12. Linear Fireplace Flame (Blackbody radiation)
    m_flame = bpy.data.materials.new("M_Linear_Flame")
    nodes = m_flame.node_tree.nodes
    links = m_flame.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Strength'].default_value = 24.0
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
    links.new(emission.outputs['Emission'], out.inputs['Surface'])
    mats['flame'] = m_flame
    
    # 13. Mountain Rock & Snow PBR Master Material (High-contrast alpine slope)
    m_mtn = bpy.data.materials.new("M_Mountain_Slope_RockSnow")
    nodes = m_mtn.node_tree.nodes
    links = m_mtn.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    
    # Pure Alpine Snow
    bsdf_snow = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf_snow.inputs['Base Color'].default_value = (0.95, 0.97, 1.0, 1.0)
    bsdf_snow.inputs['Roughness'].default_value = 0.40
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
    noise_strata = nodes.new('ShaderNodeTexNoise')
    noise_strata.inputs['Scale'].default_value = 0.12
    noise_strata.inputs['Detail'].default_value = 10.0
    noise_strata.inputs['Roughness'].default_value = 0.75
    links.new(tex_coord.outputs['Object'], noise_strata.inputs['Vector'])
    
    math_mult = nodes.new('ShaderNodeMath')
    math_mult.operation = 'MULTIPLY'
    links.new(sep_norm.outputs['Z'], math_mult.inputs[0])
    links.new(noise_strata.outputs['Fac'], math_mult.inputs[1])
    
    cramp = nodes.new('ShaderNodeValToRGB')
    cramp.color_ramp.elements[0].position = 0.32
    cramp.color_ramp.elements[0].color = (0, 0, 0, 1)  # Steep cliffs = Rock
    cramp.color_ramp.elements[1].position = 0.48
    cramp.color_ramp.elements[1].color = (1, 1, 1, 1)  # Snowfields & ridges = Snow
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
    mats['mountain'] = m_mtn
    
    # 14. Cushions
    cushion_colors = [
        ("M_Cushion_Linen", (0.88, 0.84, 0.78, 1.0), 0.85),
        ("M_Cushion_TaupeAlpaca", (0.72, 0.68, 0.62, 1.0), 0.90),
        ("M_Cushion_CamelBoucle", (0.78, 0.70, 0.58, 1.0), 0.85),
        ("M_Cushion_BiscuitLumbar", (0.90, 0.86, 0.80, 1.0), 0.80),
        ("M_Cushion_WarmStone", (0.65, 0.61, 0.57, 1.0), 0.85),
    ]
    for name, col, rough in cushion_colors:
        mat = bpy.data.materials.new(name)
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs['Base Color'].default_value = col
            bsdf.inputs['Roughness'].default_value = rough
            bsdf.inputs['Sheen Weight'].default_value = 0.6
        mats[name] = mat
        
    # 15. Glass Bottles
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
        mats[f'bottle_{name}'] = mat
        
    # 16. Full Moon Emitter
    m_moon = bpy.data.materials.new("M_Full_Moon_Emitter")
    nodes = m_moon.node_tree.nodes
    links = m_moon.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = (0.96, 0.98, 1.0, 1.0)
    emission.inputs['Strength'].default_value = 18.0
    links.new(emission.outputs['Emission'], out.inputs['Surface'])
    mats['moon'] = m_moon
    
    return mats

# -------------------------------------------------------------------------
# GEOMETRY HELPERS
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

def build_architectural_shell(col, mats):
    mesh = bpy.data.meshes.new("Floor_Microcement")
    bm = bmesh.new()
    add_box(bm, (0.0, -3.5, -0.50), (14.0, 9.0, 1.0))
    bm.to_mesh(mesh)
    bm.free()
    floor_obj = bpy.data.objects.new("Floor_Microcement", mesh)
    floor_obj.data.materials.append(mats['floor'])
    col.objects.link(floor_obj)
    
    # Brass expansion divider strip in foreground
    brass_mesh = bpy.data.meshes.new("Brass_Inlay_Strip")
    bm = bmesh.new()
    add_box(bm, (0.0, -4.20, 0.0005), (14.0, 0.008, 0.001))
    bm.to_mesh(brass_mesh)
    bm.free()
    brass_obj = bpy.data.objects.new("Brass_Inlay_Strip", brass_mesh)
    brass_obj.data.materials.append(mats['brass'])
    col.objects.link(brass_obj)
    
    ceil_mesh = bpy.data.meshes.new("Ceiling_Plaster")
    bm = bmesh.new()
    add_box(bm, (0.0, -3.5, 3.85), (14.0, 9.0, 0.20))
    bm.to_mesh(ceil_mesh)
    bm.free()
    ceil_obj = bpy.data.objects.new("Ceiling_Plaster", ceil_mesh)
    ceil_obj.data.materials.append(mats['plaster'])
    col.objects.link(ceil_obj)
    
    rear_mesh = bpy.data.meshes.new("Rear_Wall")
    bm = bmesh.new()
    add_box(bm, (0.0, -7.0, 1.875), (14.0, 0.2, 3.75))
    bm.to_mesh(rear_mesh)
    bm.free()
    rear_obj = bpy.data.objects.new("Rear_Wall", rear_mesh)
    rear_obj.data.materials.append(mats['plaster'])
    col.objects.link(rear_obj)

def build_feature_fireplace_wall(col, mats):
    # Plaster feature wall with opening
    wall_mesh = bpy.data.meshes.new("Fireplace_Chimney_Wall")
    bm = bmesh.new()
    add_box(bm, (3.50, -2.40, (3.75 + 0.88)/2), (0.90, 4.8, 3.75 - 0.88)) # Upper wall
    add_box(bm, (3.50, -2.40, 0.225), (0.90, 4.8, 0.45))                  # Lower wall
    add_box(bm, (3.50, (-0.05 - 1.05)/2, (0.88 + 0.45)/2), (0.90, 1.00, 0.43)) # Front wall right
    add_box(bm, (3.50, (-2.85 - 4.80)/2, (0.88 + 0.45)/2), (0.90, 1.95, 0.43))  # Rear wall left
    bm.to_mesh(wall_mesh)
    bm.free()
    wall_obj = bpy.data.objects.new("Fireplace_Chimney_Wall", wall_mesh)
    wall_obj.data.materials.append(mats['plaster'])
    col.objects.link(wall_obj)
    
    # Blackened steel firebox interior cavity
    box_mesh = bpy.data.meshes.new("Firebox_Interior_Cavity")
    bm = bmesh.new()
    add_box(bm, (3.75, -1.95, (0.88 + 0.45)/2), (0.35, 1.80, 0.43)) # Back wall of firebox
    add_box(bm, (3.45, -1.95, 0.46), (0.30, 1.80, 0.02))            # Bottom plate
    add_box(bm, (3.45, -1.95, 0.87), (0.30, 1.80, 0.02))            # Top plate
    bm.to_mesh(box_mesh)
    bm.free()
    box_obj = bpy.data.objects.new("Firebox_Interior_Cavity", box_mesh)
    box_obj.data.materials.append(mats['steel'])
    col.objects.link(box_obj)
    
    # Cantilevered Stone Plinth Bench under fireplace
    hearth_mesh = bpy.data.meshes.new("Hearth_Plinth_Bench")
    bm = bmesh.new()
    add_box(bm, (3.00, -1.95, 0.13), (0.90, 2.70, 0.26))
    bm.to_mesh(hearth_mesh)
    bm.free()
    hearth_obj = bpy.data.objects.new("Hearth_Plinth_Bench", hearth_mesh)
    hearth_obj.data.materials.append(mats['basalt'])
    bev = hearth_obj.modifiers.new("Bevel", 'BEVEL')
    bev.width = 0.008
    bev.segments = 2
    col.objects.link(hearth_obj)
    
    # River pebbles inside firebox
    pebble_mesh = bpy.data.meshes.new("Fireplace_Pebble_Bed")
    bm = bmesh.new()
    random.seed(42)
    for i in range(40):
        px = 3.25 + random.uniform(-0.06, 0.06)
        py = -1.15 - (i / 40.0) * 1.60 + random.uniform(-0.02, 0.02)
        pz = 0.475
        rad = random.uniform(0.022, 0.042)
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad, matrix=Matrix.Translation((px, py, pz)) @ Matrix.Scale(random.uniform(0.8, 1.3), 4, (1, 0, 0)))
    bm.to_mesh(pebble_mesh)
    bm.free()
    pebble_obj = bpy.data.objects.new("Fireplace_Pebble_Bed", pebble_mesh)
    pebble_obj.data.materials.append(mats['basalt'])
    col.objects.link(pebble_obj)
    
    # Linear flame mesh
    flame_mesh = bpy.data.meshes.new("Linear_Flame_Ribbon")
    bm = bmesh.new()
    for layer in range(3):
        dx = (layer - 1) * 0.025
        for jet in range(24):
            jy = -1.15 - (jet / 24.0) * 1.60 + random.uniform(-0.02, 0.02)
            jx = 3.25 + dx + random.uniform(-0.01, 0.01)
            h = random.uniform(0.20, 0.35)
            w = random.uniform(0.04, 0.06)
            
            v0 = bm.verts.new((jx - w/2, jy, 0.48))
            v1 = bm.verts.new((jx + w/2, jy, 0.48))
            v2 = bm.verts.new((jx + w/4, jy, 0.48 + h))
            v3 = bm.verts.new((jx - w/4, jy, 0.48 + h))
            bm.faces.new((v0, v1, v2, v3))
            
    bm.to_mesh(flame_mesh)
    bm.free()
    flame_obj = bpy.data.objects.new("Linear_Flame_Ribbon", flame_mesh)
    flame_obj.data.materials.append(mats['flame'])
    col.objects.link(flame_obj)
    
    # Fireplace lights
    fire_light_data = bpy.data.lights.new("Hearth_Warm_KeyLight", 'POINT')
    fire_light_data.energy = 95.0
    fire_light_data.color = (1.0, 0.55, 0.18)
    fire_light_data.shadow_soft_size = 0.25
    fire_light = bpy.data.objects.new("Hearth_Warm_KeyLight", fire_light_data)
    fire_light.location = (2.95, -1.95, 0.65)
    col.objects.link(fire_light)
    
    floor_glow_data = bpy.data.lights.new("Hearth_Floor_Glow", 'AREA')
    floor_glow_data.energy = 55.0
    floor_glow_data.color = (1.0, 0.50, 0.15)
    floor_glow_data.size = 2.0
    floor_glow_data.size_y = 0.5
    floor_glow = bpy.data.objects.new("Hearth_Floor_Glow", floor_glow_data)
    floor_glow.location = (2.75, -1.95, 0.35)
    floor_glow.rotation_euler = (0, math.radians(-45), 0)
    col.objects.link(floor_glow)
    
    # Delicate branch on left ledge of hearth plinth
    branch_mesh = bpy.data.meshes.new("Hearth_Larch_Branch")
    bm = bmesh.new()
    curve_pts = [
        (2.78, -0.75, 0.265),
        (2.82, -0.85, 0.30),
        (2.80, -0.98, 0.34),
        (2.75, -1.05, 0.40),
        (2.70, -1.12, 0.46),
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
    branch_obj.data.materials.append(mats['smoked_oak'])
    col.objects.link(branch_obj)

def build_glass_curtain_wall(col, mats):
    mull_mesh = bpy.data.meshes.new("Window_Mullions")
    bm = bmesh.new()
    
    mw = 0.032
    md = 0.070
    
    # Front ceiling & floor tracks
    add_box(bm, ((-3.60 + 3.00)/2, 0.0, 3.75 - mw/2), (3.00 - (-3.60), md, mw))
    add_box(bm, ((-3.60 + 3.00)/2, 0.0, mw/2), (3.00 - (-3.60), md, mw))
    
    # Left ceiling & floor tracks
    add_box(bm, (-3.60, (0.0 - 4.50)/2, 3.75 - mw/2), (md, 4.50, mw))
    add_box(bm, (-3.60, (0.0 - 4.50)/2, mw/2), (md, 4.50, mw))
    
    # Vertical posts
    front_posts = [-3.60, -1.35, 1.05, 3.00]
    for px in front_posts:
        add_box(bm, (px, 0.0, 3.75/2), (mw, md, 3.75))
        
    left_posts = [-2.25, -4.50]
    for py in left_posts:
        add_box(bm, (-3.60, py, 3.75/2), (md, mw, 3.75))
        
    bm.to_mesh(mull_mesh)
    bm.free()
    mull_obj = bpy.data.objects.new("Window_Mullions", mull_mesh)
    mull_obj.data.materials.append(mats['mullion'])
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
    # Pane 3 (right bay): [1.05, 3.00]
    bm.faces.new([
        bm.verts.new((1.05 + mw/2, 0.0, mw)),
        bm.verts.new((3.00 - mw/2, 0.0, mw)),
        bm.verts.new((3.00 - mw/2, 0.0, 3.75 - mw)),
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
    glass_obj.data.materials.append(mats['glass'])
    col.objects.link(glass_obj)

# -------------------------------------------------------------------------
# ACCURATE SOFA ORIENTATION (Facing camera and fireplace)
# -------------------------------------------------------------------------

def build_boucle_l_sofa(col, mats):
    sofa_mesh = bpy.data.meshes.new("Sofa_Boucle_Body")
    bm = bmesh.new()
    
    # Left seat base & cushion (chaise along left: X = -3.35 to -2.35, Y = -4.30 to -2.30)
    add_box(bm, (-2.85, -3.30, 0.10), (1.00, 2.00, 0.16)) # Base
    add_box(bm, (-2.85, -3.30, 0.27), (0.96, 1.96, 0.18)) # Cushion
    
    # Back seat base & cushion (running along rear: X = -2.35 to -0.75, Y = -3.30 to -2.30)
    add_box(bm, (-1.55, -2.35, 0.10), (1.60, 0.95, 0.16)) # Base
    add_box(bm, (-1.55, -2.35, 0.27), (1.56, 0.92, 0.18)) # Cushion
    
    # Backrest along left wall (X = -3.32)
    add_box(bm, (-3.32, -3.15, 0.48), (0.18, 2.30, 0.36))
    
    # Backrest along rear wall (Y = -1.90)
    add_box(bm, (-1.90, -1.90, 0.48), (2.80, 0.18, 0.36))
    
    bm.to_mesh(sofa_mesh)
    bm.free()
    sofa_obj = bpy.data.objects.new("Sofa_Boucle_Body", sofa_mesh)
    sofa_obj.data.materials.append(mats['boucle'])
    
    bev = sofa_obj.modifiers.new("Bevel", 'BEVEL')
    bev.width = 0.045
    bev.segments = 3
    col.objects.link(sofa_obj)
    
    # Sofa block legs
    legs_mesh = bpy.data.meshes.new("Sofa_Legs")
    bm = bmesh.new()
    leg_coords = [
        (-3.25, -4.20), (-2.45, -4.20),
        (-3.25, -2.00), (-0.80, -2.00),
        (-0.80, -2.75), (-2.45, -2.75)
    ]
    for lx, ly in leg_coords:
        add_box(bm, (lx, ly, 0.01), (0.05, 0.05, 0.02))
    bm.to_mesh(legs_mesh)
    bm.free()
    legs_obj = bpy.data.objects.new("Sofa_Legs", legs_mesh)
    legs_obj.data.materials.append(mats['smoked_oak'])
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
        c_obj.data.materials.append(mats[m_name])
        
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
            gy = -3.95 - (iy / (grid_res - 1)) * 0.50
            if gy > -4.20:
                gz = 0.38 + 0.015 * math.sin(ix * 1.5) + 0.012 * math.cos(iy * 2.0)
            else:
                t = (-4.20 - gy) / 0.20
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
    throw_obj.data.materials.append(mats['boucle'])
    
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
    pouf_obj.location = (-3.35, -4.60, 0.175)
    pouf_obj.data.materials.append(mats["M_Cushion_TaupeAlpaca"])
    col.objects.link(pouf_obj)

def build_flokati_rug(col, mats):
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
            gy = -3.25 - ry/2 + v * ry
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
    rug_obj.data.materials.append(mats['rug'])
    
    sol = rug_obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol.thickness = 0.02
    sub = rug_obj.modifiers.new("Subsurf", 'SUBSURF')
    sub.levels = 1
    col.objects.link(rug_obj)

def build_coffee_table_and_decor(col, mats):
    tbl_mesh = bpy.data.meshes.new("Smoked_Oak_Coffee_Table")
    bm = bmesh.new()
    
    # Table top
    add_box(bm, (-0.35, -3.15, 0.21), (1.25, 0.82, 0.03))
    
    # Canted legs
    leg_offsets = [
        (-0.48, -0.30), (0.48, -0.30),
        (-0.48, 0.30), (0.48, 0.30)
    ]
    for lx, ly in leg_offsets:
        add_box(bm, (-0.35 + lx, -3.15 + ly, 0.095), (0.042, 0.042, 0.19))
        
    bm.to_mesh(tbl_mesh)
    bm.free()
    tbl_obj = bpy.data.objects.new("Smoked_Oak_Coffee_Table", tbl_mesh)
    tbl_obj.data.materials.append(mats['smoked_oak'])
    bev = tbl_obj.modifiers.new("Bevel", 'BEVEL')
    bev.width = 0.005
    bev.segments = 2
    col.objects.link(tbl_obj)
    
    # Ceramic bowl
    bowl_mesh = bpy.data.meshes.new("Table_Ceramic_Bowl")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.19, radius2=0.07, depth=0.065)
    bmesh.ops.translate(bm, vec=(-0.55, -3.15, 0.255), verts=bm.verts)
    bm.to_mesh(bowl_mesh)
    bm.free()
    bowl_obj = bpy.data.objects.new("Table_Ceramic_Bowl", bowl_mesh)
    bowl_obj.data.materials.append(mats['basalt'])
    col.objects.link(bowl_obj)
    
    bot_mesh = bpy.data.meshes.new("Bowl_Botanicals")
    bm = bmesh.new()
    for s in range(6):
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.020, matrix=Matrix.Translation((-0.55 + random.uniform(-0.05, 0.05), -3.15 + random.uniform(-0.05, 0.05), 0.265)))
    bm.to_mesh(bot_mesh)
    bm.free()
    bot_obj = bpy.data.objects.new("Bowl_Botanicals", bot_mesh)
    bot_obj.data.materials.append(mats['smoked_oak'])
    col.objects.link(bot_obj)
    
    # Bottles
    bottle_configs = [
        ("Bottle_Amber", (-0.18, -3.07, 0.225), 0.036, 0.13, mats['bottle_amber']),
        ("Bottle_Olive", (-0.12, -3.13, 0.225), 0.030, 0.095, mats['bottle_olive']),
        ("Bottle_Flint", (-0.15, -3.21, 0.225), 0.024, 0.065, mats['bottle_flint']),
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
    add_box(bm, (0.05, -3.15, 0.235), (0.24, 0.33, 0.020))
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.028, matrix=Matrix.Translation((0.05, -3.15, 0.265)) @ Matrix.Scale(1.3, 4, (1, 0.8, 0.5)))
    bm.to_mesh(book_mesh)
    bm.free()
    book_obj = bpy.data.objects.new("Table_Monograph_Book", book_mesh)
    book_obj.data.materials.append(mats['plaster'])
    col.objects.link(book_obj)

def build_bronze_totem_sculpture(col, mats):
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
    totem_obj.data.materials.append(mats['totem'])
    
    sub = totem_obj.modifiers.new("Subsurf", 'SUBSURF')
    sub.levels = 1
    col.objects.link(totem_obj)

# -------------------------------------------------------------------------
# CALIBRATED ALPINE MOUNTAIN VISTA & TOPOGRAPHY
# -------------------------------------------------------------------------

def get_terrain_elevation(x, y):
    """
    Photorealistic Alpine Glacial Cirque & Mountain Landscape
    """
    # 1. Immediate Snow Terrace outside window (y <= 3.0m)
    if y <= 3.0:
        base_z = -0.12 - 0.04 * max(0.0, y)
        sastrugi = 0.03 * math.sin(x * 1.5 + y * 1.0)
        drift = 0.08 * math.exp(-((x - (-3.8))**2 + y**2) / 4.0) + 0.06 * math.exp(-((x - 3.0)**2 + y**2) / 4.0)
        return base_z + sastrugi + drift
    
    t_edge = min(1.0, (y - 3.0) / 8.0)
    
    # 2. Deep Glacial Valley Basin in Center (x: -20 to +15, y: 10 to 65)
    val_u = (x / 22.0)**2
    valley_depth = -16.0 * (1.0 / (1.0 + math.exp(-(y - 10.0) / 5.0))) * math.exp(-val_u)
    moraine = 1.4 * math.sin(x * 0.12 + y * 0.08) + 0.8 * math.cos(x * 0.22 - y * 0.14)
    
    # 3. Left Mountain Massif (Peak at x = -42, y = 65, z ~ 22m)
    dist_left = math.sqrt((x - (-42.0))**2 + (y - 65.0)**2)
    left_peak = 24.0 * math.exp(-(dist_left / 26.0)**1.5)
    # Left descending ridge toward center
    d_ridge_l = abs((x - (-12.0)) + 0.55 * (y - 32.0)) / math.sqrt(1 + 0.55**2)
    left_ridge = 12.0 * math.exp(-(d_ridge_l / 10.0)**2) * (1.0 / (1.0 + math.exp(-(y - 16.0) / 8.0))) * (1.0 / (1.0 + math.exp((x - 0.0) / 5.0)))
    
    # 4. Right Towering Mountain Horn & Cliff (Horn at x = 45, y = 60, z ~ 28m)
    dist_right = math.sqrt((x - 45.0)**2 + (y - 60.0)**2)
    right_horn = 28.0 * math.exp(-(dist_right / 24.0)**1.5)
    # Sheer vertical cliff wall facing the valley
    right_cliff = 15.0 * (1.0 / (1.0 + math.exp(-(x - 22.0) / 4.0))) * (1.0 / (1.0 + math.exp(-(y - 20.0) / 10.0)))
    
    # 5. Distant Glacial Cirque Peaks (y ~ 85 to 160)
    dist_bg1 = math.sqrt((x - (-12.0))**2 + (y - 110.0)**2)
    dist_bg2 = math.sqrt((x - 6.0)**2 + (y - 125.0)**2)
    dist_bg3 = math.sqrt((x - 22.0)**2 + (y - 140.0)**2)
    bg_peaks = (
        16.0 * math.exp(-(dist_bg1 / 28.0)**1.6) +
        19.0 * math.exp(-(dist_bg2 / 30.0)**1.6) +
        22.0 * math.exp(-(dist_bg3 / 32.0)**1.6)
    )
    
    # 6. Sharp Alpine Crags & Couloirs
    crags = 0.0
    for freq, amp in [(0.10, 2.5), (0.24, 1.3), (0.55, 0.6)]:
        crags += amp * (1.0 - abs(math.sin(x * freq + y * freq * 0.6))) * (1.0 / (1.0 + math.exp(-(y - 16.0) / 8.0)))
        
    mountain_z = valley_depth + moraine + left_peak + left_ridge + right_horn + right_cliff + bg_peaks + crags
    terrace_z = -0.12 - 0.04 * 3.0
    return (1.0 - t_edge) * terrace_z + t_edge * mountain_z

def build_continuous_alpine_landscape(col, mats):
    grid_mesh = bpy.data.meshes.new("Alpine_Continuous_Landscape")
    bm = bmesh.new()
    
    res_x = 160
    res_y = 160
    
    for ix in range(res_x):
        u = ix / (res_x - 1)
        gx = -140.0 + u * 280.0
        for iy in range(res_y):
            v = iy / (res_y - 1)
            gy = -2.0 + (v**1.35) * 180.0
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
    land_obj.data.materials.append(mats['mountain'])
    col.objects.link(land_obj)
    return land_obj

def build_full_moon_and_sky(col, mats):
    moon_mesh = bpy.data.meshes.new("Full_Moon_Disk")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=32, radius=2.2)
    bmesh.ops.rotate(bm, cent=(0,0,0), matrix=Matrix.Rotation(math.radians(90), 3, 'X'), verts=bm.verts)
    bm.to_mesh(moon_mesh)
    bm.free()
    
    moon_obj = bpy.data.objects.new("Full_Moon_Disk", moon_mesh)
    moon_obj.location = (4.2, 95.0, 28.0)
    moon_obj.data.materials.append(mats['moon'])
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
    cramp.color_ramp.elements[0].color = (0.28, 0.38, 0.52, 1.0)  # Slate blue-grey horizon
    cramp.color_ramp.elements[1].position = 0.7
    cramp.color_ramp.elements[1].color = (0.05, 0.08, 0.20, 1.0)  # Deep indigo zenith
    
    links.new(sep_xyz.outputs['Z'], cramp.inputs['Fac'])
    links.new(cramp.outputs['Color'], bg_node.inputs['Color'])
    bg_node.inputs['Strength'].default_value = 1.15
    
    links.new(bg_node.outputs['Background'], out_node.inputs['Surface'])
    
    col_light = st.ensure_collection("ENV_LIGHTING")
    
    # Directional moonlight casting silver definition on peaks
    moon_light_data = bpy.data.lights.new("Exterior_Moon_SunLight", 'SUN')
    moon_light_data.energy = 4.2
    moon_light_data.color = (0.85, 0.92, 1.0)
    moon_light_data.angle = math.radians(2.5)
    
    moon_light = bpy.data.objects.new("Exterior_Moon_SunLight", moon_light_data)
    moon_light.rotation_euler = (math.radians(-38.0), math.radians(-32.0), math.radians(55.0))
    col_light.objects.link(moon_light)
    
    # Ceiling spotlights
    downlight_coords = [
        ("Downlight_Table", (-0.35, -3.15, 3.72), 55.0, (1.0, 0.90, 0.75)),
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

# -------------------------------------------------------------------------
# MASTER BUILD FUNCTION
# -------------------------------------------------------------------------

def build_scene():
    st.reset()
    setup_render_settings()
    
    create_camera()
    setup_world_and_lighting()
    
    mats = build_all_materials()
    
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_furn = st.ensure_collection("ENV_FURNITURE")
    col_ext  = st.ensure_collection("ENV_EXTERIOR")
    
    build_architectural_shell(col_arch, mats)
    build_glass_curtain_wall(col_arch, mats)
    build_feature_fireplace_wall(col_arch, mats)
    
    build_boucle_l_sofa(col_furn, mats)
    build_flokati_rug(col_furn, mats)
    build_coffee_table_and_decor(col_furn, mats)
    build_bronze_totem_sculpture(col_furn, mats)
    
    land_obj = build_continuous_alpine_landscape(col_ext, mats)
    build_full_moon_and_sky(col_ext, mats)
    
    print("Exporting scene.blend...")
    st.export_blend("scene.blend")
    print("Scene build complete and saved to scene.blend!")

if __name__ == "__main__":
    build_scene()
