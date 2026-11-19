"""
Golden Summer Roadside Camper - Complete AAA Procedural Scene Script
Aesthetic: Makoto Shinkai & Studio Ghibli Anime Visuals fused with High-End Physical PBR
Deliverable: scene.blend
"""

import bpy
import bmesh
import math
import mathutils
from mathutils import Vector, Euler, Matrix
import random
import os
import shape_tools as st

def make_cylinder(bm, radius, depth, matrix=Matrix.Identity(4), cap_ends=True, segments=16):
    """Helper to create cylinders in bmesh."""
    return bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
        matrix=matrix
    )

def make_box(bm, size_x, size_y, size_z, matrix=Matrix.Identity(4)):
    """Helper to create transformed boxes in bmesh."""
    return bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=matrix @ Matrix.Diagonal(Vector((size_x, size_y, size_z, 1.0)))
    )

def build_scene():
    print("==================================================")
    print("Building AAA Golden Summer Roadside Camper Scene...")
    print("==================================================")
    st.reset()
    random.seed(42)

    # -------------------------------------------------------------------------
    # 0. Render & Color Management Setup
    # -------------------------------------------------------------------------
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 64
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100

    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = 0.15

    # Collections
    col_lighting = st.ensure_collection("00_WORLD_LIGHTING")
    col_sky = st.ensure_collection("01_SKY_AND_CLOUDS")
    col_terrain = st.ensure_collection("02_TERRAIN_ROAD")
    col_vegetation = st.ensure_collection("03_VEGETATION")
    col_rv = st.ensure_collection("04_HERO_RV")
    col_props = st.ensure_collection("05_CAMPSITE_PROPS")
    col_infra = st.ensure_collection("06_INFRASTRUCTURE")

    # -------------------------------------------------------------------------
    # 1. Sky Dome Mesh & Material (Pure Anime Cobalt-to-Cyan Gradient + Cirrus)
    # -------------------------------------------------------------------------
    print("Building sky dome with pure Makoto Shinkai sky gradient...")
    
    # World Background (Ambient Fill)
    world = bpy.data.worlds.new("Anime_World_Env")
    scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wnodes.clear()
    w_out = wnodes.new(type='ShaderNodeOutputWorld')
    w_bg = wnodes.new(type='ShaderNodeBackground')
    w_bg.inputs['Color'].default_value = (0.24, 0.54, 0.95, 1.0) # Saturated sky blue ambient fill
    w_bg.inputs['Strength'].default_value = 0.55
    world.node_tree.links.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

    # Massive Sky Dome Hemisphere Mesh
    sky_mesh = bpy.data.meshes.new("Anime_Sky_Dome_Mesh")
    bm_sky = bmesh.new()
    bmesh.ops.create_uvsphere(bm_sky, u_segments=64, v_segments=32, radius=1800.0)
    for f in bm_sky.faces:
        f.normal_flip()
    bm_sky.to_mesh(sky_mesh)
    bm_sky.free()

    sky_obj = bpy.data.objects.new("Anime_Sky_Dome", sky_mesh)
    sky_obj.location = (-2.8, -11.5, -50.0) # Centered directly around camera location!
    sky_obj.visible_shadow = False
    sky_obj.visible_diffuse = False
    col_sky.objects.link(sky_obj)

    # Shading for Sky Dome: Multi-stop anime sky ramp with procedural cirrus streaks
    mat_sky = bpy.data.materials.new(name="M_Anime_Sky_Dome")
    mat_sky.use_nodes = True
    sk_nodes = mat_sky.node_tree.nodes
    sk_links = mat_sky.node_tree.links
    sk_nodes.clear()

    sk_out = sk_nodes.new('ShaderNodeOutputMaterial')
    sk_emit = sk_nodes.new('ShaderNodeEmission')
    sk_emit.inputs['Strength'].default_value = 1.0

    sk_texcoord = sk_nodes.new('ShaderNodeTexCoord')
    sk_sep_xyz = sk_nodes.new('ShaderNodeSeparateXYZ')
    sk_map_range = sk_nodes.new('ShaderNodeMapRange')
    sk_map_range.inputs['From Min'].default_value = 0.0
    sk_map_range.inputs['From Max'].default_value = 420.0
    sk_map_range.inputs['To Min'].default_value = 0.0
    sk_map_range.inputs['To Max'].default_value = 1.0

    sk_ramp = sk_nodes.new('ShaderNodeValToRGB')
    sk_ramp.color_ramp.interpolation = 'EASE'
    
    # 0.00: Horizon luminous mist / cyan-white #73C2FA
    sk_ramp.color_ramp.elements[0].position = 0.0
    sk_ramp.color_ramp.elements[0].color = (0.42, 0.74, 0.98, 1.0)
    
    # 0.14: Saturated sky cyan #298FF5
    elem1 = sk_ramp.color_ramp.elements.new(0.14)
    elem1.color = (0.13, 0.53, 0.96, 1.0)
    
    # 0.35: Rich anime azure blue #0A57E0
    elem2 = sk_ramp.color_ramp.elements.new(0.35)
    elem2.color = (0.025, 0.28, 0.88, 1.0)
    
    # 0.65: Deep cerulean / sapphire blue #0426A6
    elem3 = sk_ramp.color_ramp.elements.new(0.65)
    elem3.color = (0.008, 0.10, 0.58, 1.0)
    
    # 1.00: Deep royal ultramarine / cobalt vault #01083D
    sk_ramp.color_ramp.elements[-1].position = 1.0
    sk_ramp.color_ramp.elements[-1].color = (0.002, 0.015, 0.18, 1.0)

    # Procedural wispy cirrus streaks in the upper sky
    sk_noise = sk_nodes.new('ShaderNodeTexNoise')
    sk_noise.inputs['Scale'].default_value = 14.0
    sk_noise.inputs['Detail'].default_value = 4.0
    sk_noise.inputs['Roughness'].default_value = 0.72
    sk_noise.inputs['Distortion'].default_value = 2.0
    
    sk_mapping = sk_nodes.new('ShaderNodeMapping')
    sk_mapping.inputs['Scale'].default_value = (0.15, 3.5, 0.8)

    sk_cirrus_ramp = sk_nodes.new('ShaderNodeValToRGB')
    sk_cirrus_ramp.color_ramp.elements[0].position = 0.58
    sk_cirrus_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    sk_cirrus_ramp.color_ramp.elements[1].position = 0.76
    sk_cirrus_ramp.color_ramp.elements[1].color = (0.85, 0.92, 1.0, 1.0)

    sk_mix = sk_nodes.new('ShaderNodeMix')
    sk_mix.data_type = 'RGBA'
    sk_mix.blend_type = 'SCREEN'
    sk_mix.inputs['Factor'].default_value = 0.25

    sk_links.new(sk_texcoord.outputs['Object'], sk_sep_xyz.inputs['Vector'])
    sk_links.new(sk_sep_xyz.outputs['Z'], sk_map_range.inputs['Value'])
    sk_links.new(sk_map_range.outputs['Result'], sk_ramp.inputs['Fac'])

    sk_links.new(sk_texcoord.outputs['Object'], sk_mapping.inputs['Vector'])
    sk_links.new(sk_mapping.outputs['Vector'], sk_noise.inputs['Vector'])
    sk_links.new(sk_noise.outputs['Fac'], sk_cirrus_ramp.inputs['Fac'])

    sk_links.new(sk_ramp.outputs['Color'], sk_mix.inputs[6])
    sk_links.new(sk_cirrus_ramp.outputs['Color'], sk_mix.inputs[7])
    sk_links.new(sk_mix.outputs[2], sk_emit.inputs['Color'])
    sk_links.new(sk_emit.outputs['Emission'], sk_out.inputs['Surface'])

    st.apply_material(sky_obj, mat_sky)

    # -------------------------------------------------------------------------
    # 2. Lighting Setup (Key Sunlight + Periwinkle Fill)
    # -------------------------------------------------------------------------
    print("Setting up warm golden sunlight and hero camera...")
    # Key Sun: 5200K warm golden-white sunlight (elevation 46°, azimuth -38° front-right key)
    sun_data = bpy.data.lights.new(name="Sun_Key_Golden", type='SUN')
    sun_data.energy = 5.8
    sun_data.color = (1.0, 0.965, 0.89)
    sun_data.angle = math.radians(0.65)
    sun_obj = bpy.data.objects.new(name="Sun_Key_Golden", object_data=sun_data)
    sun_obj.rotation_euler = (math.radians(46.0), math.radians(0.0), math.radians(-38.0))
    col_lighting.objects.link(sun_obj)

    # Ambient Sky Fill Sun
    fill_data = bpy.data.lights.new(name="Sky_Fill_Periwinkle", type='SUN')
    fill_data.energy = 0.85
    fill_data.color = (0.65, 0.80, 1.0)
    fill_obj = bpy.data.objects.new(name="Sky_Fill_Periwinkle", object_data=fill_data)
    fill_obj.rotation_euler = (math.radians(82.0), 0, math.radians(45.0))
    col_lighting.objects.link(fill_obj)

    # Hero Camera (28mm equivalent, framed precisely matching reference artwork)
    cam_data = bpy.data.cameras.new(name="Hero_Anime_Camera")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.shift_y = 0.08
    cam_data.clip_start = 0.1
    cam_data.clip_end = 5000.0
    cam_data.dof.use_dof = False

    cam_obj = bpy.data.objects.new(name="Hero_Anime_Camera", object_data=cam_data)
    cam_pos = Vector((-2.8, -11.5, 1.15))
    target_pos = Vector((3.6, 17.5, 2.7))
    
    dir_vec = (target_pos - cam_pos).normalized()
    cam_quat = dir_vec.to_track_quat('-Z', 'Y')
    cam_obj.location = cam_pos
    cam_obj.rotation_euler = cam_quat.to_euler()
    col_lighting.objects.link(cam_obj)
    scene.camera = cam_obj

    # -------------------------------------------------------------------------
    # 3. Materials Library (PBR Shaders for Anime Realism)
    # -------------------------------------------------------------------------
    print("Building material shader library...")

    def create_gelcoat_material():
        mat = bpy.data.materials.new(name="M_RV_Gelcoat_Alabaster")
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = (0.940, 0.925, 0.885, 1.0) # Warm vintage antique alabaster #F2EFE8
        bsdf.inputs['Roughness'].default_value = 0.22
        bsdf.inputs['Coat Weight'].default_value = 0.45
        bsdf.inputs['Coat Roughness'].default_value = 0.10

        tex_coord = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 25.0
        noise.inputs['Detail'].default_value = 2.0
        
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].position = 0.40
        ramp.color_ramp.elements[0].color = (0.940, 0.925, 0.885, 1.0)
        ramp.color_ramp.elements[1].position = 0.85
        ramp.color_ramp.elements[1].color = (0.87, 0.84, 0.78, 1.0)

        links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])
        links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    def create_stripe_material(color_rgba, name):
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        nodes.clear()
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = color_rgba
        bsdf.inputs['Roughness'].default_value = 0.28
        bsdf.inputs['Coat Weight'].default_value = 0.30
        mat.node_tree.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    mat_gelcoat = create_gelcoat_material()
    mat_stripe_sky = create_stripe_material((0.26, 0.56, 0.84, 1.0), "M_RV_Stripe_SkyBlue")   # Sky Blue #4290D6
    mat_stripe_dark = create_stripe_material((0.12, 0.32, 0.54, 1.0), "M_RV_Stripe_Cerulean") # Cerulean #1F528A

    # Glass Window Material (Deep tinted glass with specular reflection)
    mat_glass = bpy.data.materials.new(name="M_Camper_Tinted_Glass")
    mat_glass.use_nodes = True
    g_nodes = mat_glass.node_tree.nodes
    g_nodes.clear()
    g_out = g_nodes.new('ShaderNodeOutputMaterial')
    g_bsdf = g_nodes.new('ShaderNodeBsdfPrincipled')
    g_bsdf.inputs['Base Color'].default_value = (0.06, 0.12, 0.18, 1.0)
    g_bsdf.inputs['Roughness'].default_value = 0.04
    g_bsdf.inputs['Transmission Weight'].default_value = 0.85
    g_bsdf.inputs['IOR'].default_value = 1.52
    mat_glass.node_tree.links.new(g_bsdf.outputs['BSDF'], g_out.inputs['Surface'])

    # Window Rubber Trim / Gaskets
    mat_black_trim = bpy.data.materials.new(name="M_Rubber_Black_Trim")
    mat_black_trim.use_nodes = True
    bt_nodes = mat_black_trim.node_tree.nodes
    bt_nodes.clear()
    bt_out = bt_nodes.new('ShaderNodeOutputMaterial')
    bt_bsdf = bt_nodes.new('ShaderNodeBsdfPrincipled')
    bt_bsdf.inputs['Base Color'].default_value = (0.08, 0.08, 0.09, 1.0)
    bt_bsdf.inputs['Roughness'].default_value = 0.65
    mat_black_trim.node_tree.links.new(bt_bsdf.outputs['BSDF'], bt_out.inputs['Surface'])

    # Tail Light Materials (Amber & Red)
    mat_tail_red = bpy.data.materials.new(name="M_TailLight_Red")
    mat_tail_red.use_nodes = True
    tr_nodes = mat_tail_red.node_tree.nodes
    tr_nodes.clear()
    tr_out = tr_nodes.new('ShaderNodeOutputMaterial')
    tr_bsdf = tr_nodes.new('ShaderNodeBsdfPrincipled')
    tr_bsdf.inputs['Base Color'].default_value = (0.85, 0.05, 0.05, 1.0)
    tr_bsdf.inputs['Roughness'].default_value = 0.15
    tr_bsdf.inputs['Transmission Weight'].default_value = 0.50
    mat_tail_red.node_tree.links.new(tr_bsdf.outputs['BSDF'], tr_out.inputs['Surface'])

    mat_tail_amber = bpy.data.materials.new(name="M_TailLight_Amber")
    mat_tail_amber.use_nodes = True
    ta_nodes = mat_tail_amber.node_tree.nodes
    ta_nodes.clear()
    ta_out = ta_nodes.new('ShaderNodeOutputMaterial')
    ta_bsdf = ta_nodes.new('ShaderNodeBsdfPrincipled')
    ta_bsdf.inputs['Base Color'].default_value = (0.95, 0.55, 0.05, 1.0)
    ta_bsdf.inputs['Roughness'].default_value = 0.15
    ta_bsdf.inputs['Transmission Weight'].default_value = 0.50
    mat_tail_amber.node_tree.links.new(ta_bsdf.outputs['BSDF'], ta_out.inputs['Surface'])

    # Awning Yellow Canvas (Maize Gold with warm golden translucent transmission)
    mat_awning = bpy.data.materials.new(name="M_Awning_Canvas_Yellow")
    mat_awning.use_nodes = True
    awn_nodes = mat_awning.node_tree.nodes
    awn_nodes.clear()
    awn_out = awn_nodes.new('ShaderNodeOutputMaterial')
    awn_bsdf = awn_nodes.new('ShaderNodeBsdfPrincipled')
    awn_bsdf.inputs['Base Color'].default_value = (0.95, 0.76, 0.26, 1.0) # Warm buttercup maize gold #F2C242
    awn_bsdf.inputs['Roughness'].default_value = 0.68
    awn_bsdf.inputs['Subsurface Weight'].default_value = 0.65
    awn_bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.8, 0.25)
    awn_bsdf.inputs['Subsurface Scale'].default_value = 0.05
    mat_awning.node_tree.links.new(awn_bsdf.outputs['BSDF'], awn_out.inputs['Surface'])

    # Green Camp Chair Fabric
    mat_chair_fabric = bpy.data.materials.new(name="M_CampChair_Green")
    mat_chair_fabric.use_nodes = True
    ch_nodes = mat_chair_fabric.node_tree.nodes
    ch_nodes.clear()
    ch_out = ch_nodes.new('ShaderNodeOutputMaterial')
    ch_bsdf = ch_nodes.new('ShaderNodeBsdfPrincipled')
    ch_bsdf.inputs['Base Color'].default_value = (0.12, 0.26, 0.18, 1.0) # Dark hunter green #1F422E
    ch_bsdf.inputs['Roughness'].default_value = 0.82
    ch_bsdf.inputs['Sheen Weight'].default_value = 0.80
    ch_bsdf.inputs['Sheen Tint'].default_value = (0.45, 0.75, 0.50, 1.0)
    mat_chair_fabric.node_tree.links.new(ch_bsdf.outputs['BSDF'], ch_out.inputs['Surface'])

    # Satin Aluminum Hardware (Ladder, roof rack, chair frames, awning poles)
    mat_aluminum = bpy.data.materials.new(name="M_Aluminum_Satin")
    mat_aluminum.use_nodes = True
    al_nodes = mat_aluminum.node_tree.nodes
    al_nodes.clear()
    al_out = al_nodes.new('ShaderNodeOutputMaterial')
    al_bsdf = al_nodes.new('ShaderNodeBsdfPrincipled')
    al_bsdf.inputs['Base Color'].default_value = (0.86, 0.87, 0.90, 1.0)
    al_bsdf.inputs['Metallic'].default_value = 0.95
    al_bsdf.inputs['Roughness'].default_value = 0.28
    mat_aluminum.node_tree.links.new(al_bsdf.outputs['BSDF'], al_out.inputs['Surface'])

    # Weathered Creosote Utility Wood Pole
    mat_wood_pole = bpy.data.materials.new(name="M_Utility_Wood_Pole")
    mat_wood_pole.use_nodes = True
    wp_nodes = mat_wood_pole.node_tree.nodes
    wp_nodes.clear()
    wp_out = wp_nodes.new('ShaderNodeOutputMaterial')
    wp_bsdf = wp_nodes.new('ShaderNodeBsdfPrincipled')
    wp_bsdf.inputs['Base Color'].default_value = (0.35, 0.30, 0.25, 1.0)
    wp_bsdf.inputs['Roughness'].default_value = 0.88
    mat_wood_pole.node_tree.links.new(wp_bsdf.outputs['BSDF'], wp_out.inputs['Surface'])

    # Asphalt Road Surface (Procedural Aggregate PBR texture)
    mat_asphalt = bpy.data.materials.new(name="M_Highway_Asphalt")
    mat_asphalt.use_nodes = True
    as_nodes = mat_asphalt.node_tree.nodes
    as_links = mat_asphalt.node_tree.links
    as_nodes.clear()

    as_out = as_nodes.new('ShaderNodeOutputMaterial')
    as_bsdf = as_nodes.new('ShaderNodeBsdfPrincipled')
    as_bsdf.inputs['Base Color'].default_value = (0.22, 0.23, 0.25, 1.0)
    as_bsdf.inputs['Roughness'].default_value = 0.82

    as_coord = as_nodes.new('ShaderNodeTexCoord')
    as_noise_macro = as_nodes.new('ShaderNodeTexNoise')
    as_noise_macro.inputs['Scale'].default_value = 24.0
    as_noise_macro.inputs['Detail'].default_value = 4.0
    
    as_noise_micro = as_nodes.new('ShaderNodeTexNoise')
    as_noise_micro.inputs['Scale'].default_value = 120.0
    as_noise_micro.inputs['Detail'].default_value = 6.0

    as_bump = as_nodes.new('ShaderNodeBump')
    as_bump.inputs['Strength'].default_value = 0.20
    as_bump.inputs['Distance'].default_value = 0.04

    as_color_mix = as_nodes.new('ShaderNodeMix')
    as_color_mix.data_type = 'RGBA'
    as_color_mix.inputs['Factor'].default_value = 0.45
    as_color_mix.inputs[6].default_value = (0.18, 0.19, 0.21, 1.0)
    as_color_mix.inputs[7].default_value = (0.28, 0.29, 0.31, 1.0)

    as_links.new(as_coord.outputs['Object'], as_noise_macro.inputs['Vector'])
    as_links.new(as_coord.outputs['Object'], as_noise_micro.inputs['Vector'])
    as_links.new(as_noise_macro.outputs['Fac'], as_color_mix.inputs['Factor'])
    as_links.new(as_color_mix.outputs[2], as_bsdf.inputs['Base Color'])
    as_links.new(as_noise_micro.outputs['Fac'], as_bump.inputs['Height'])
    as_links.new(as_bump.outputs['Normal'], as_bsdf.inputs['Normal'])
    as_links.new(as_bsdf.outputs['BSDF'], as_out.inputs['Surface'])

    # White Fog Line Thermoplastic
    mat_white_stripe = bpy.data.materials.new(name="M_Road_White_Stripe")
    mat_white_stripe.use_nodes = True
    ws_nodes = mat_white_stripe.node_tree.nodes
    ws_nodes.clear()
    ws_out = ws_nodes.new('ShaderNodeOutputMaterial')
    ws_bsdf = ws_nodes.new('ShaderNodeBsdfPrincipled')
    ws_bsdf.inputs['Base Color'].default_value = (0.96, 0.96, 0.94, 1.0)
    ws_bsdf.inputs['Roughness'].default_value = 0.52
    mat_white_stripe.node_tree.links.new(ws_bsdf.outputs['BSDF'], ws_out.inputs['Surface'])

    # Silky Fescue Grass Material (SSS + Golden Sheen + Anime Translucent Lime glow)
    mat_grass = bpy.data.materials.new(name="M_Grass_Fescue_Silky")
    mat_grass.use_nodes = True
    gr_nodes = mat_grass.node_tree.nodes
    gr_links = mat_grass.node_tree.links
    gr_nodes.clear()

    gr_out = gr_nodes.new('ShaderNodeOutputMaterial')
    gr_bsdf = gr_nodes.new('ShaderNodeBsdfPrincipled')
    
    # Base color gradient from base to tip using local Object Z coordinate
    gr_coord = gr_nodes.new('ShaderNodeTexCoord')
    gr_sep = gr_nodes.new('ShaderNodeSeparateXYZ')
    gr_map = gr_nodes.new('ShaderNodeMapRange')
    gr_map.inputs['From Min'].default_value = 0.0
    gr_map.inputs['From Max'].default_value = 0.55
    gr_map.inputs['To Min'].default_value = 0.0
    gr_map.inputs['To Max'].default_value = 1.0

    gr_ramp = gr_nodes.new('ShaderNodeValToRGB')
    gr_ramp.color_ramp.interpolation = 'LINEAR'
    
    # 0.00: Dark turf root #14350A
    gr_ramp.color_ramp.elements[0].position = 0.0
    gr_ramp.color_ramp.elements[0].color = (0.08, 0.22, 0.04, 1.0)
    
    # 0.40: Vibrant lush emerald #388E1C
    elem_g1 = gr_ramp.color_ramp.elements.new(0.40)
    elem_g1.color = (0.22, 0.56, 0.11, 1.0)
    
    # 0.85: Glowing translucent chartreuse blade tip #8CE02A
    elem_g2 = gr_ramp.color_ramp.elements.new(0.85)
    elem_g2.color = (0.55, 0.88, 0.16, 1.0)

    # 1.00: Sunlit golden tip #A6F038
    gr_ramp.color_ramp.elements[-1].position = 1.0
    gr_ramp.color_ramp.elements[-1].color = (0.65, 0.94, 0.22, 1.0)

    gr_bsdf.inputs['Roughness'].default_value = 0.22
    gr_bsdf.inputs['Subsurface Weight'].default_value = 0.80
    gr_bsdf.inputs['Subsurface Radius'].default_value = (0.85, 1.0, 0.25)
    gr_bsdf.inputs['Subsurface Scale'].default_value = 0.05
    gr_bsdf.inputs['Sheen Weight'].default_value = 0.90
    gr_bsdf.inputs['Sheen Tint'].default_value = (0.95, 1.0, 0.60, 1.0)

    gr_links.new(gr_coord.outputs['Object'], gr_sep.inputs['Vector'])
    gr_links.new(gr_sep.outputs['Z'], gr_map.inputs['Value'])
    gr_links.new(gr_map.outputs['Result'], gr_ramp.inputs['Fac'])
    gr_links.new(gr_ramp.outputs['Color'], gr_bsdf.inputs['Base Color'])
    gr_links.new(gr_bsdf.outputs['BSDF'], gr_out.inputs['Surface'])

    # Ground Dirt / Turf Base Material
    mat_turf = bpy.data.materials.new(name="M_Ground_Turf_Substrate")
    mat_turf.use_nodes = True
    tf_nodes = mat_turf.node_tree.nodes
    tf_nodes.clear()
    tf_out = tf_nodes.new('ShaderNodeOutputMaterial')
    tf_bsdf = tf_nodes.new('ShaderNodeBsdfPrincipled')
    tf_bsdf.inputs['Base Color'].default_value = (0.16, 0.42, 0.10, 1.0)
    tf_bsdf.inputs['Roughness'].default_value = 0.88
    mat_turf.node_tree.links.new(tf_bsdf.outputs['BSDF'], tf_out.inputs['Surface'])

    # Distant Hills Material with Aerial Atmospheric Perspective
    mat_hills = bpy.data.materials.new(name="M_Distant_Hills_Atmosphere")
    mat_hills.use_nodes = True
    hl_nodes = mat_hills.node_tree.nodes
    hl_links = mat_hills.node_tree.links
    hl_nodes.clear()
    
    hl_out = hl_nodes.new('ShaderNodeOutputMaterial')
    hl_bsdf = hl_nodes.new('ShaderNodeBsdfPrincipled')
    hl_bsdf.inputs['Base Color'].default_value = (0.18, 0.42, 0.45, 1.0) # Soft atmospheric teal-slate hill tone
    hl_bsdf.inputs['Roughness'].default_value = 0.90
    hl_links.new(hl_bsdf.outputs['BSDF'], hl_out.inputs['Surface'])

    # -------------------------------------------------------------------------
    # 4. Monumental Cumulonimbus Cloud (*Nyudōgumo*) & Horizon Cloud Banks
    # -------------------------------------------------------------------------
    print("Sculpting the monumental Cumulonimbus cloud formation with intricate anime billows...")
    
    # Directional Normal-based Anime Cloud Shader:
    # Sun Direction Vector pointing towards Sun: (-0.4429, -0.5668, 0.6947)
    mat_cloud = bpy.data.materials.new(name="M_Anime_Nyudogumo_Cloud")
    mat_cloud.use_nodes = True
    cl_nodes = mat_cloud.node_tree.nodes
    cl_links = mat_cloud.node_tree.links
    cl_nodes.clear()

    cl_out = cl_nodes.new('ShaderNodeOutputMaterial')
    cl_bsdf = cl_nodes.new('ShaderNodeBsdfPrincipled')
    
    cl_geom = cl_nodes.new('ShaderNodeNewGeometry')
    cl_vec_math = cl_nodes.new('ShaderNodeVectorMath')
    cl_vec_math.operation = 'DOT_PRODUCT'
    # Sun direction vector in World Space
    cl_vec_math.inputs[1].default_value = (-0.4429, -0.5668, 0.6947)

    cl_ramp = cl_nodes.new('ShaderNodeValToRGB')
    cl_ramp.color_ramp.interpolation = 'EASE'
    
    # 0.00 to 0.30: Deep Periwinkle / Lavender Shadow #7B88B8
    cl_ramp.color_ramp.elements[0].position = 0.15
    cl_ramp.color_ramp.elements[0].color = (0.52, 0.60, 0.82, 1.0)
    
    # 0.45: Mid Luminous Tone #A8B6DC
    elem_c1 = cl_ramp.color_ramp.elements.new(0.42)
    elem_c1.color = (0.75, 0.82, 0.94, 1.0)
    
    # 0.65: Pure Brilliant Sunlit White #FFFFFF
    elem_c2 = cl_ramp.color_ramp.elements.new(0.65)
    elem_c2.color = (1.0, 1.0, 1.0, 1.0)
    
    # 1.00: Golden Rim Peak Highlight #FFF6E5
    cl_ramp.color_ramp.elements[-1].position = 0.90
    cl_ramp.color_ramp.elements[-1].color = (1.0, 0.965, 0.90, 1.0)

    # Subsurface scattering
    cl_bsdf.inputs['Roughness'].default_value = 0.88
    cl_bsdf.inputs['Subsurface Weight'].default_value = 0.70
    cl_bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.92, 0.82)
    cl_bsdf.inputs['Subsurface Scale'].default_value = 1.8

    # Map dot product result (-1..1 to 0..1)
    cl_map = cl_nodes.new('ShaderNodeMapRange')
    cl_map.inputs['From Min'].default_value = -0.4
    cl_map.inputs['From Max'].default_value = 0.8
    cl_map.inputs['To Min'].default_value = 0.0
    cl_map.inputs['To Max'].default_value = 1.0

    cl_links.new(cl_geom.outputs['Normal'], cl_vec_math.inputs[0])
    cl_links.new(cl_vec_math.outputs['Value'], cl_map.inputs['Value'])
    cl_links.new(cl_map.outputs['Result'], cl_ramp.inputs['Fac'])
    cl_links.new(cl_ramp.outputs['Color'], cl_bsdf.inputs['Base Color'])
    cl_links.new(cl_bsdf.outputs['BSDF'], cl_out.inputs['Surface'])

    # Build High-Fidelity Multi-Lobe Cumulonimbus Mesh
    def create_rich_cloud(name, center, scale_xyz, collection):
        mesh = bpy.data.meshes.new(f"{name}_Mesh")
        bm = bmesh.new()

        # Generate hierarchical cloud structure:
        # Core body + mid bulges + massive cauliflower anvil top + dense sunlit micro-lobes
        billows = [
            # 1. Broad Base along horizon
            ((0, 0, 0), 32.0),
            ((-28, -10, 8), 26.0),
            ((30, 12, 10), 28.0),
            ((52, 16, 6), 22.0),
            ((-48, -8, 6), 20.0),
            ((-16, -22, 14), 24.0),
            ((20, 24, 12), 24.0),
            # 2. Main Convective Column (Z = 40 to 180m)
            ((-10, 8, 36), 30.0),
            ((16, -10, 42), 32.0),
            ((6, 12, 58), 34.0),
            ((-28, 12, 52), 24.0),
            ((34, -8, 62), 26.0),
            ((-20, -16, 48), 26.0),
            ((26, 18, 54), 26.0),
            # 3. Mid-to-Upper Towering Body (Z = 80 to 220m)
            ((-12, 8, 82), 30.0),
            ((16, 10, 94), 32.0),
            ((0, 0, 110), 30.0),
            ((-8, -8, 128), 26.0),
            ((8, 8, 134), 25.0),
            ((0, 2, 146), 20.0),
            # 4. Massive Cauliflower Anvil Crest (Z = 130 to 240m)
            ((24, 18, 112), 20.0),
            ((30, 8, 122), 18.0),
            ((14, 22, 128), 17.0),
            ((-18, 16, 118), 18.0),
            ((-24, -6, 126), 17.0),
            ((34, -2, 102), 20.0),
            ((38, 16, 92), 18.0),
            ((-34, -10, 94), 20.0),
            ((-38, 10, 82), 18.0),
            ((42, 6, 52), 20.0),
            ((-42, -4, 40), 18.0),
            ((10, -28, 72), 22.0),
            ((-16, 30, 68), 22.0)
        ]

        for s_pos, s_rad in billows:
            bmesh.ops.create_uvsphere(
                bm,
                u_segments=16,
                v_segments=12,
                radius=s_rad,
                matrix=Matrix.Translation(Vector(s_pos))
            )

        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(name, mesh)
        obj.location = center
        obj.scale = scale_xyz
        collection.objects.link(obj)
        st.apply_material(obj, mat_cloud)

        for poly in mesh.polygons:
            poly.use_smooth = True

        # Multi-frequency procedural displacement for bubbling cauliflower surface
        disp_tex = bpy.data.textures.new(name=f"{name}_Noise", type='CLOUDS')
        disp_tex.noise_scale = 0.35
        disp_tex.noise_depth = 3

        mod_disp = obj.modifiers.new(name="CloudDisplace", type='DISPLACE')
        mod_disp.texture = disp_tex
        mod_disp.strength = 3.5
        mod_disp.mid_level = 0.5

        return obj

    # Monumental Towering Cumulonimbus on upper right (soaring into cobalt vault)
    create_rich_cloud(
        name="Hero_Cumulonimbus_Nyudogumo",
        center=(180.0, 580.0, 90.0),
        scale_xyz=(2.4, 2.2, 2.7),
        collection=col_sky
    )

    # Ambient Horizon Cloud Banks (Left & Right horizon puffy layers)
    def create_horizon_bank(name, center, scale_xyz, lobes):
        mesh = bpy.data.meshes.new(f"{name}_Mesh")
        bm = bmesh.new()
        for s_pos, s_rad in lobes:
            bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=s_rad, matrix=Matrix.Translation(Vector(s_pos)))
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.location = center
        obj.scale = scale_xyz
        col_sky.objects.link(obj)
        st.apply_material(obj, mat_cloud)
        for poly in mesh.polygons:
            poly.use_smooth = True
        return obj

    create_horizon_bank(
        name="Horizon_Clouds_Left",
        center=(-165.0, 480.0, 60.0),
        scale_xyz=(2.4, 1.8, 1.8),
        lobes=[((-45, 0, 0), 16.0), ((-24, 6, 8), 18.0), ((0, -4, 10), 17.0), ((25, 4, 9), 16.0), ((48, -6, 6), 14.0), ((-10, 4, 18), 15.0), ((15, -2, 17), 14.0)]
    )

    create_horizon_bank(
        name="Horizon_Clouds_Right",
        center=(280.0, 500.0, 65.0),
        scale_xyz=(2.2, 1.6, 1.6),
        lobes=[((-25, 0, 0), 16.0), ((0, 5, 8), 19.0), ((28, -4, 7), 16.0), ((50, 6, 4), 14.0), ((10, 4, 16), 15.0)]
    )

    # -------------------------------------------------------------------------
    # 5. Distant Mountain Ridge & Macro Prairie Hills
    # -------------------------------------------------------------------------
    print("Generating rolling prairie landscape and distant ridges...")

    def get_elevation(x, y):
        # Flatten parking verge around RV
        dist_rv = math.sqrt((x - (-3.2))**2 + (y - 1.2)**2)
        if dist_rv < 6.5:
            return 0.0
        
        macro_swell = 0.65 * math.sin(x * 0.035 + 0.4) * math.cos(y * 0.028)
        undulation = 0.25 * math.sin((x + y) * 0.055) + 0.15 * math.cos(x * 0.08)
        
        if y > 30.0:
            far_rise = (y - 30.0) * 0.032 + 2.5 * math.sin(x * 0.018)
        else:
            far_rise = 0.0
            
        return macro_swell + undulation + far_rise

    # Distant Mountains (Y = 300m - 550m)
    ridge_mesh = bpy.data.meshes.new("Distant_Mountains_Mesh")
    bm_rd = bmesh.new()
    cols, rows = 52, 18
    rx_min, rx_max = -380.0, 380.0
    ry_min, ry_max = 280.0, 540.0
    
    r_grid = []
    for r in range(rows):
        row_v = []
        v_fac = r / (rows - 1)
        curr_y = ry_min + v_fac * (ry_max - ry_min)
        for c in range(cols):
            u_fac = c / (cols - 1)
            curr_x = rx_min + u_fac * (rx_max - rx_min)
            h = 26.0 * math.sin(u_fac * math.pi * 3.4 + 0.5) * math.sin(v_fac * math.pi)
            h += 12.0 * math.cos(curr_x * 0.016 + curr_y * 0.010)
            h = max(2.0, h + 10.0)
            v = bm_rd.verts.new((curr_x, curr_y, h))
            row_v.append(v)
        r_grid.append(row_v)

    for r in range(rows - 1):
        for c in range(cols - 1):
            bm_rd.faces.new((r_grid[r][c], r_grid[r+1][c], r_grid[r+1][c+1], r_grid[r][c+1]))
            
    bm_rd.to_mesh(ridge_mesh)
    bm_rd.free()
    ridge_obj = bpy.data.objects.new("Distant_Mountains", ridge_mesh)
    col_terrain.objects.link(ridge_obj)
    st.apply_material(ridge_obj, mat_hills)
    for p in ridge_mesh.polygons:
        p.use_smooth = True

    # Main Prairie Terrain Mesh
    land_mesh = bpy.data.meshes.new("Prairie_Terrain_Base_Mesh")
    bm_land = bmesh.new()
    l_cols, l_rows = 50, 50
    lx_min, lx_max = -95.0, 115.0
    ly_min, ly_max = -35.0, 230.0

    l_grid = []
    for r in range(l_rows):
        row_v = []
        v_fac = r / (l_rows - 1)
        curr_y = ly_min + v_fac * (ly_max - ly_min)
        for c in range(l_cols):
            u_fac = c / (l_cols - 1)
            curr_x = lx_min + u_fac * (lx_max - lx_min)
            curr_z = get_elevation(curr_x, curr_y) - 0.05
            v = bm_land.verts.new((curr_x, curr_y, curr_z))
            row_v.append(v)
        l_grid.append(row_v)

    for r in range(l_rows - 1):
        for c in range(l_cols - 1):
            bm_land.faces.new((l_grid[r][c], l_grid[r+1][c], l_grid[r+1][c+1], l_grid[r][c+1]))

    bm_land.to_mesh(land_mesh)
    bm_land.free()
    land_obj = bpy.data.objects.new("Prairie_Terrain_Base", land_mesh)
    col_terrain.objects.link(land_obj)
    st.apply_material(land_obj, mat_turf)
    for p in land_mesh.polygons:
        p.use_smooth = True

    # -------------------------------------------------------------------------
    # 6. Crowned Two-Lane Asphalt Highway & Markings
    # -------------------------------------------------------------------------
    print("Building crowned asphalt highway with thermoplastic striping...")
    road_mesh = bpy.data.meshes.new("Highway_Asphalt_Mesh")
    stripe_mesh = bpy.data.meshes.new("Highway_FogLine_Mesh")
    bm_road = bmesh.new()
    bm_stripe = bmesh.new()

    num_segs = 100
    road_width = 7.2
    crown_height = 0.10

    def get_road_path(t):
        y = -22.0 + t * 200.0
        x = -2.6 + 52.0 * (t ** 1.12) + 1.2 * math.sin(t * math.pi)
        z = 0.08 + t * 4.2 * (t ** 0.85)
        return Vector((x, y, z))

    road_grid = []
    stripe_grid = []
    cross_divs = 9

    for s in range(num_segs + 1):
        t = s / num_segs
        c_pos = get_road_path(t)
        t_next = min(1.0, t + 0.005)
        t_prev = max(0.0, t - 0.005)
        tangent = (get_road_path(t_next) - get_road_path(t_prev)).normalized()
        up = Vector((0, 0, 1))
        lateral = tangent.cross(up).normalized()

        row = []
        for i in range(cross_divs):
            u = i / (cross_divs - 1)
            lat_off = (u - 0.5) * road_width
            h_cr = crown_height * (1.0 - 4.0 * ((u - 0.5) ** 2))
            pos = c_pos + lateral * lat_off + Vector((0, 0, h_cr))
            v = bm_road.verts.new(pos)
            row.append(v)
        road_grid.append(row)

        # White Fog Line along the left shoulder edge (facing camper)
        stripe_center = c_pos - lateral * (road_width / 2.0 - 0.38) + Vector((0, 0, 0.015 + crown_height * 0.22))
        stripe_w = 0.16
        sv1 = bm_stripe.verts.new(stripe_center - lateral * (stripe_w / 2.0) + Vector((0, 0, 0.004)))
        sv2 = bm_stripe.verts.new(stripe_center + lateral * (stripe_w / 2.0) + Vector((0, 0, 0.004)))
        stripe_grid.append((sv1, sv2))

    for s in range(num_segs):
        for i in range(cross_divs - 1):
            bm_road.faces.new((road_grid[s][i], road_grid[s+1][i], road_grid[s+1][i+1], road_grid[s][i+1]))
        bm_stripe.faces.new((stripe_grid[s][0], stripe_grid[s+1][0], stripe_grid[s+1][1], stripe_grid[s][1]))

    bm_road.to_mesh(road_mesh)
    bm_stripe.to_mesh(stripe_mesh)
    bm_road.free()
    bm_stripe.free()

    road_obj = bpy.data.objects.new("Highway_Asphalt", road_mesh)
    stripe_obj = bpy.data.objects.new("Highway_FogLine", stripe_mesh)
    col_terrain.objects.link(road_obj)
    col_terrain.objects.link(stripe_obj)
    st.apply_material(road_obj, mat_asphalt)
    st.apply_material(stripe_obj, mat_white_stripe)
    for p in road_mesh.polygons:
        p.use_smooth = True

    # -------------------------------------------------------------------------
    # 7. High-Fidelity Silky Grassland & Roadside Flower System
    # -------------------------------------------------------------------------
    print("Generating silky fescue grass blades, foxtail seedheads, and chamomile blossoms...")

    # Master Grass Blade Clump (Silky curved ribbon blades)
    blade_a_mesh = bpy.data.meshes.new("Fescue_Blade_A_Mesh")
    bm_ba = bmesh.new()
    
    blade_specs = [
        (0.52, -0.30, 0.16, 0.016),
        (0.58, 0.05, 0.20, 0.018),
        (0.46, 0.32, 0.15, 0.015),
        (0.54, -0.12, 0.22, 0.017),
        (0.40, 0.18, 0.12, 0.014)
    ]
    for b_len, b_yaw, b_curl, b_width in blade_specs:
        h_steps = 5
        vl_list, vr_list = [], []
        rot_m = Matrix.Rotation(b_yaw, 4, 'Z')
        for st_i in range(h_steps + 1):
            fac = st_i / h_steps
            bz = b_len * math.sin(fac * (math.pi / 2.0))
            b_disp = b_curl * (fac ** 2.2)
            bw = b_width * (1.0 - fac * 0.85)
            p_l = rot_m @ Vector((-bw / 2.0 + b_disp * 0.7, b_disp, bz))
            p_r = rot_m @ Vector((bw / 2.0 + b_disp * 0.7, b_disp, bz))
            vl_list.append(bm_ba.verts.new(p_l))
            vr_list.append(bm_ba.verts.new(p_r))
        for st_i in range(h_steps):
            bm_ba.faces.new((vl_list[st_i], vl_list[st_i+1], vr_list[st_i+1], vr_list[st_i]))

    bm_ba.to_mesh(blade_a_mesh)
    bm_ba.free()
    blade_a_obj = bpy.data.objects.new("Master_Fescue_Blade_A", blade_a_mesh)
    col_vegetation.objects.link(blade_a_obj)
    st.apply_material(blade_a_obj, mat_grass)
    blade_a_obj.hide_render = True
    blade_a_obj.hide_viewport = True

    # Master Foxtail Seedhead
    foxtail_mesh = bpy.data.meshes.new("Foxtail_Seedhead_Mesh")
    bm_fox = bmesh.new()
    make_cylinder(bm_fox, radius=0.003, depth=0.68, matrix=Matrix.Translation((0, 0, 0.34)), segments=6)
    make_cylinder(bm_fox, radius=0.016, depth=0.18, matrix=Matrix.Translation((0.04, 0.06, 0.65)), segments=8)
    bm_fox.to_mesh(foxtail_mesh)
    bm_fox.free()
    foxtail_obj = bpy.data.objects.new("Master_Foxtail", foxtail_mesh)
    col_vegetation.objects.link(foxtail_obj)
    
    mat_foxtail = bpy.data.materials.new(name="M_Foxtail_Golden")
    mat_foxtail.use_nodes = True
    fn = mat_foxtail.node_tree.nodes
    fn.clear()
    fout = fn.new('ShaderNodeOutputMaterial')
    fbsdf = fn.new('ShaderNodeBsdfPrincipled')
    fbsdf.inputs['Base Color'].default_value = (0.94, 0.82, 0.52, 1.0)
    fbsdf.inputs['Roughness'].default_value = 0.65
    fbsdf.inputs['Subsurface Weight'].default_value = 0.80
    fbsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.85, 0.3)
    mat_foxtail.node_tree.links.new(fbsdf.outputs['BSDF'], fout.inputs['Surface'])
    st.apply_material(foxtail_obj, mat_foxtail)
    foxtail_obj.hide_render = True
    foxtail_obj.hide_viewport = True

    # Master Chamomile Wildflower (White petals + golden center)
    flower_mesh = bpy.data.meshes.new("Chamomile_Flower_Mesh")
    bm_fl = bmesh.new()
    bmesh.ops.create_uvsphere(bm_fl, u_segments=8, v_segments=6, radius=0.012, matrix=Matrix.Translation((0, 0, 0.26)))
    for p_i in range(10):
        angle = p_i * (2.0 * math.pi / 10.0)
        p_x = 0.024 * math.cos(angle)
        p_y = 0.024 * math.sin(angle)
        rot_m = Matrix.Rotation(angle, 4, 'Z')
        trans_m = Matrix.Translation(Vector((p_x, p_y, 0.255)))
        bmesh.ops.create_cone(bm_fl, cap_ends=True, cap_tris=False, segments=4, radius1=0.008, radius2=0.002, depth=0.025, matrix=trans_m @ rot_m)
    make_cylinder(bm_fl, radius=0.003, depth=0.26, matrix=Matrix.Translation((0, 0, 0.13)), segments=6)
    bm_fl.to_mesh(flower_mesh)
    bm_fl.free()
    flower_obj = bpy.data.objects.new("Master_Chamomile", flower_mesh)
    col_vegetation.objects.link(flower_obj)
    
    mat_chamomile = bpy.data.materials.new(name="M_Chamomile_White")
    mat_chamomile.use_nodes = True
    cmn = mat_chamomile.node_tree.nodes
    cmn.clear()
    cm_out = cmn.new('ShaderNodeOutputMaterial')
    cm_bsdf = cmn.new('ShaderNodeBsdfPrincipled')
    cm_bsdf.inputs['Base Color'].default_value = (0.98, 0.98, 0.96, 1.0)
    cm_bsdf.inputs['Roughness'].default_value = 0.35
    mat_chamomile.node_tree.links.new(cm_bsdf.outputs['BSDF'], cm_out.inputs['Surface'])
    st.apply_material(flower_obj, mat_chamomile)
    flower_obj.hide_render = True
    flower_obj.hide_viewport = True

    # Create Verge & Prairie Grass Beds
    def make_grass_bed(name, x_min, x_max, y_min, y_max, cols, rows, density_val):
        gmesh = bpy.data.meshes.new(f"{name}_Mesh")
        bmg = bmesh.new()
        v_grid = []
        for r in range(rows):
            row_v = []
            v_fac = r / (rows - 1)
            curr_y = y_min + v_fac * (y_max - y_min)
            for c in range(cols):
                u_fac = c / (cols - 1)
                curr_x = x_min + u_fac * (x_max - x_min)
                curr_z = get_elevation(curr_x, curr_y)
                v = bmg.verts.new((curr_x, curr_y, curr_z))
                row_v.append(v)
            v_grid.append(row_v)

        for r in range(rows - 1):
            for c in range(cols - 1):
                bmg.faces.new((v_grid[r][c], v_grid[r+1][c], v_grid[r+1][c+1], v_grid[r][c+1]))

        bmg.to_mesh(gmesh)
        bmg.free()
        gobj = bpy.data.objects.new(name, gmesh)
        col_vegetation.objects.link(gobj)
        st.apply_material(gobj, mat_turf)
        for p in gmesh.polygons:
            p.use_smooth = True

        # Geometry Nodes Scatter Setup
        gn_mod = gobj.modifiers.new(name="GN_Grass_Scatter", type='NODES')
        gn_group = bpy.data.node_groups.new(name=f"GN_{name}", type='GeometryNodeTree')
        gn_mod.node_group = gn_group

        gn_group.interface.new_socket(name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
        gn_group.interface.new_socket(name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')

        gn_nodes = gn_group.nodes
        gn_links = gn_group.links
        gn_nodes.clear()

        n_in = gn_nodes.new('NodeGroupInput')
        n_out = gn_nodes.new('NodeGroupOutput')
        
        n_dist = gn_nodes.new('GeometryNodeDistributePointsOnFaces')
        n_dist.distribute_method = 'RANDOM'
        n_dist.inputs['Density'].default_value = density_val

        n_inst = gn_nodes.new('GeometryNodeInstanceOnPoints')
        n_obj_info = gn_nodes.new('GeometryNodeObjectInfo')
        n_obj_info.inputs['Object'].default_value = blade_a_obj
        n_obj_info.transform_space = 'RELATIVE'

        # Natural wind rotation leaning toward road/horizon (30-45 deg)
        n_rot = gn_nodes.new('FunctionNodeRandomValue')
        n_rot.data_type = 'FLOAT_VECTOR'
        n_rot.inputs['Min'].default_value = (math.radians(-8), math.radians(-8), math.radians(25))
        n_rot.inputs['Max'].default_value = (math.radians(12), math.radians(12), math.radians(52))

        n_scale = gn_nodes.new('FunctionNodeRandomValue')
        n_scale.data_type = 'FLOAT'
        n_scale.inputs['Min'].default_value = 0.95
        n_scale.inputs['Max'].default_value = 1.45

        n_join = gn_nodes.new('GeometryNodeJoinGeometry')

        gn_links.new(n_in.outputs['Geometry'], n_dist.inputs['Mesh'])
        gn_links.new(n_dist.outputs['Points'], n_inst.inputs['Points'])
        gn_links.new(n_obj_info.outputs['Geometry'], n_inst.inputs['Instance'])
        gn_links.new(n_rot.outputs['Value'], n_inst.inputs['Rotation'])
        gn_links.new(n_scale.outputs['Value'], n_inst.inputs['Scale'])
        
        gn_links.new(n_in.outputs['Geometry'], n_join.inputs['Geometry'])
        gn_links.new(n_inst.outputs['Instances'], n_join.inputs['Geometry'])
        gn_links.new(n_join.outputs['Geometry'], n_out.inputs['Geometry'])
        return gobj

    # 1. Left Verge Bed (Around camper & utility pole)
    make_grass_bed("Verge_Grass_Left", -11.5, -4.5, -15.0, 24.0, 16, 26, density_val=55.0)

    # 2. Right Prairie Grass Bed (Vast sweeping grassland across the right)
    make_grass_bed("Prairie_Grass_Right", 3.2, 35.0, -12.0, 52.0, 20, 28, density_val=60.0)

    # 3. Foreground Left Verge (Lower-left corner)
    make_grass_bed("Verge_Grass_Foreground_Left", -8.5, -4.0, -14.0, -9.0, 12, 10, density_val=75.0)

    # 4. Foreground Right Edge Framing (Lower-right corner ribbons framing the road)
    make_grass_bed("Verge_Grass_Foreground_Right", 1.8, 8.5, -13.5, -9.5, 12, 10, density_val=75.0)

    # Scatter roadside wildflowers & golden foxtails along verge
    print("Scattering roadside chamomile and foxtails...")
    for i in range(50):
        fx = random.uniform(-6.8, -4.6) if i % 2 == 0 else random.uniform(3.4, 9.5)
        fy = random.uniform(-11.0, 18.0)
        fz = get_elevation(fx, fy)
        fl_inst = st.instance(flower_obj, (fx, fy, fz), name=f"Chamomile_Verge_{i}", collection=col_vegetation)
        fl_inst.rotation_euler = (random.uniform(-0.1, 0.1), random.uniform(-0.1, 0.1), random.uniform(0, 6.28))
        s = random.uniform(0.9, 1.35)
        fl_inst.scale = (s, s, s)

    for i in range(35):
        fox_x = random.uniform(-7.2, -4.8) if i % 2 == 0 else random.uniform(3.6, 10.5)
        fox_y = random.uniform(-10.0, 20.0)
        fox_z = get_elevation(fox_x, fox_y)
        fox_inst = st.instance(foxtail_obj, (fox_x, fox_y, fox_z), name=f"Foxtail_Verge_{i}", collection=col_vegetation)
        fox_inst.rotation_euler = (random.uniform(-0.12, 0.12), random.uniform(0.10, 0.35), random.uniform(0.4, 1.2))
        s = random.uniform(0.85, 1.30)
        fox_inst.scale = (s, s, s)

    # -------------------------------------------------------------------------
    # 8. Hero 1980s Japanese Cab-Over Camper Van (The Hero Asset)
    # -------------------------------------------------------------------------
    print("Constructing the detailed Japanese Cab-Over Camper Van...")
    # Base RV Location: parked on the left roadside shoulder: X = -3.2, Y = 1.2
    # Rotated with yaw = -28 deg so rear AND full passenger side (+X) face the camera and road!
    rv_base_loc = Vector((-3.2, 1.2, -0.02))
    rv_yaw = math.radians(-28.0)

    # 1. Main Camper FRP Coachwork & Cab
    coach_len = 3.70
    coach_w = 2.10
    coach_h = 1.98
    coach_z_center = 0.55 + coach_h / 2.0
    coach_y_center = -0.55

    alcove_len = 1.65
    alcove_w = 2.04
    alcove_h = 0.88
    alcove_y = coach_y_center + (coach_len / 2.0) + (alcove_len / 2.0) - 0.10
    alcove_z = coach_z_center + (coach_h / 2.0) - (alcove_h / 2.0)

    cab_len = 1.48
    cab_w = 1.95
    cab_h = 1.18
    cab_y = alcove_y - 0.06
    cab_z = 0.55 + cab_h / 2.0

    rv_mesh = bpy.data.meshes.new("RV_Coach_Body_Mesh")
    bm_rv = bmesh.new()

    # Coach box
    make_box(bm_rv, coach_w, coach_len, coach_h, matrix=Matrix.Translation(Vector((0, coach_y_center, coach_z_center))))
    # Over-cab sleeper alcove
    make_box(bm_rv, alcove_w, alcove_len, alcove_h, matrix=Matrix.Translation(Vector((0, alcove_y, alcove_z))))
    # Front Cab
    make_box(bm_rv, cab_w, cab_len, cab_h, matrix=Matrix.Translation(Vector((0, cab_y, cab_z))))
    
    # Front Bumper
    bumper_w, bumper_len, bumper_h = 1.98, 0.24, 0.22
    bumper_y = cab_y + (cab_len / 2.0) + 0.08
    bumper_z = 0.42
    make_box(bm_rv, bumper_w, bumper_len, bumper_h, matrix=Matrix.Translation(Vector((0, bumper_y, bumper_z))))

    # Rear Bumper
    rb_w, rb_len, rb_h = 2.06, 0.22, 0.22
    rb_y = coach_y_center - (coach_len / 2.0) - 0.08
    rb_z = 0.42
    make_box(bm_rv, rb_w, rb_len, rb_h, matrix=Matrix.Translation(Vector((0, rb_y, rb_z))))

    bm_rv.to_mesh(rv_mesh)
    bm_rv.free()

    rv_body_obj = bpy.data.objects.new("RV_Coach_Body", rv_mesh)
    rv_body_obj.location = rv_base_loc
    rv_body_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(rv_body_obj)
    st.apply_material(rv_body_obj, mat_gelcoat)

    mod_bev = rv_body_obj.modifiers.new(name="Bevel", type='BEVEL')
    mod_bev.width = 0.065
    mod_bev.segments = 3
    for p in rv_mesh.polygons:
        p.use_smooth = True

    # Retro Livery Beltline Stripes (Sky Blue & Cerulean)
    def make_stripe(name, z_pos, height, mat):
        mesh = bpy.data.meshes.new(f"{name}_Mesh")
        bm = bmesh.new()
        str_len = coach_len + 0.25
        # Passenger side
        make_box(bm, 0.012, str_len, height, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.008, coach_y_center, z_pos))))
        # Driver side
        make_box(bm, 0.012, str_len, height, matrix=Matrix.Translation(Vector((-(coach_w / 2.0) - 0.008, coach_y_center, z_pos))))
        # Rear
        make_box(bm, coach_w, 0.012, height, matrix=Matrix.Translation(Vector((0, coach_y_center - (coach_len / 2.0) - 0.008, z_pos))))
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.location = rv_base_loc
        obj.rotation_euler = (0, 0, rv_yaw)
        col_rv.objects.link(obj)
        st.apply_material(obj, mat)
        return obj

    make_stripe("RV_Stripe_SkyBlue", z_pos=1.40, height=0.065, mat=mat_stripe_sky)
    make_stripe("RV_Stripe_Cerulean", z_pos=1.26, height=0.125, mat=mat_stripe_dark)

    # Windows (Glass + Rubber/Black Frames)
    win_mesh = bpy.data.meshes.new("RV_Windows_Mesh")
    bm_w = bmesh.new()

    # Passenger side sliding window (Facing viewer)
    make_box(bm_w, 0.015, 0.98, 0.58, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.01, -0.9, 1.84))))
    # Passenger side fixed window
    make_box(bm_w, 0.015, 0.68, 0.58, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.01, 0.35, 1.84))))
    # Passenger door window
    make_box(bm_w, 0.015, 0.40, 0.50, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.01, 0.98, 1.84))))
    # Over-cab sleeper bubble window
    make_box(bm_w, 1.25, 0.015, 0.44, matrix=Matrix.Translation(Vector((0, alcove_y + (alcove_len / 2.0) + 0.01, alcove_z))))
    # Front Cab Windshield
    make_box(bm_w, 1.68, 0.015, 0.60, matrix=Matrix.Translation(Vector((0, cab_y + (cab_len / 2.0) + 0.01, cab_z + 0.18))))
    # Rear Window
    make_box(bm_w, 1.35, 0.015, 0.68, matrix=Matrix.Translation(Vector((0, coach_y_center - (coach_len / 2.0) - 0.01, 1.86))))

    bm_w.to_mesh(win_mesh)
    bm_w.free()
    win_obj = bpy.data.objects.new("RV_Windows", win_mesh)
    win_obj.location = rv_base_loc
    win_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(win_obj)
    st.apply_material(win_obj, mat_glass)

    # Window Frames & Gaskets
    wf_mesh = bpy.data.meshes.new("RV_Window_Frames_Mesh")
    bm_wf = bmesh.new()
    make_box(bm_wf, 0.018, 1.04, 0.64, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.005, -0.9, 1.84))))
    make_box(bm_wf, 0.018, 0.74, 0.64, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.005, 0.35, 1.84))))
    make_box(bm_wf, 0.018, 0.46, 0.56, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.005, 0.98, 1.84))))
    make_box(bm_wf, 1.42, 0.018, 0.74, matrix=Matrix.Translation(Vector((0, coach_y_center - (coach_len / 2.0) - 0.005, 1.86))))
    bm_wf.to_mesh(wf_mesh)
    bm_wf.free()
    wf_obj = bpy.data.objects.new("RV_Window_Frames", wf_mesh)
    wf_obj.location = rv_base_loc
    wf_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(wf_obj)
    st.apply_material(wf_obj, mat_black_trim)

    # Louvered Refrigerator Vents & Exterior Fixtures
    vent_mesh = bpy.data.meshes.new("RV_Side_Vents_Mesh")
    bm_vt = bmesh.new()
    for vy in [-0.15, -0.65]:
        for vz_i in range(5):
            vz = 0.88 + vz_i * 0.045
            make_box(bm_vt, 0.014, 0.38, 0.025, matrix=Matrix.Translation(Vector(((coach_w / 2.0) + 0.008, vy, vz))))
    bm_vt.to_mesh(vent_mesh)
    bm_vt.free()
    vent_obj = bpy.data.objects.new("RV_Side_Vents", vent_mesh)
    vent_obj.location = rv_base_loc
    vent_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(vent_obj)
    st.apply_material(vent_obj, mat_black_trim)

    # Tail Light Clusters (Amber & Red)
    tl_mesh = bpy.data.meshes.new("RV_Tail_Lights_Mesh")
    bm_tl = bmesh.new()
    for tx in [-0.75, 0.75]:
        # Red brake light
        make_box(bm_tl, 0.14, 0.02, 0.16, matrix=Matrix.Translation(Vector((tx, coach_y_center - (coach_len / 2.0) - 0.015, 0.95))))
        # Amber turn signal
        make_box(bm_tl, 0.14, 0.02, 0.12, matrix=Matrix.Translation(Vector((tx, coach_y_center - (coach_len / 2.0) - 0.015, 1.12))))
    bm_tl.to_mesh(tl_mesh)
    bm_tl.free()
    tl_obj = bpy.data.objects.new("RV_Tail_Lights", tl_mesh)
    tl_obj.location = rv_base_loc
    tl_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(tl_obj)
    st.apply_material(tl_obj, mat_tail_red)

    # 4 Wheels & Tires
    wheel_y_front = 1.35
    wheel_y_rear = -1.45
    wheel_track = 1.70
    wheel_radius = 0.36
    wheel_width = 0.22
    
    wheel_positions = [
        (wheel_track / 2.0, wheel_y_front, 0.36),
        (-wheel_track / 2.0, wheel_y_front, 0.36),
        (wheel_track / 2.0, wheel_y_rear, 0.36),
        (-wheel_track / 2.0, wheel_y_rear, 0.36)
    ]

    wheels_mesh = bpy.data.meshes.new("RV_Wheels_Mesh")
    bm_wh = bmesh.new()
    for wx, wy, wz in wheel_positions:
        rot_axle = Matrix.Rotation(math.radians(90.0), 4, 'Y')
        trans_w = Matrix.Translation(Vector((wx, wy, wz)))
        make_cylinder(bm_wh, radius=wheel_radius, depth=wheel_width, matrix=trans_w @ rot_axle, segments=18)
    bm_wh.to_mesh(wheels_mesh)
    bm_wh.free()
    wheels_obj = bpy.data.objects.new("RV_Wheels", wheels_mesh)
    wheels_obj.location = rv_base_loc
    wheels_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(wheels_obj)
    st.apply_material(wheels_obj, mat_black_trim)

    # Chrome / Silver Center Hubcaps
    hub_mesh = bpy.data.meshes.new("RV_Hubcaps_Mesh")
    bm_hb = bmesh.new()
    for wx, wy, wz in wheel_positions:
        rot_axle = Matrix.Rotation(math.radians(90.0), 4, 'Y')
        out_x = wx + (0.12 if wx > 0 else -0.12)
        trans_h = Matrix.Translation(Vector((out_x, wy, wz)))
        make_cylinder(bm_hb, radius=0.18, depth=0.03, matrix=trans_h @ rot_axle, segments=14)
    bm_hb.to_mesh(hub_mesh)
    bm_hb.free()
    hub_obj = bpy.data.objects.new("RV_Hubcaps", hub_mesh)
    hub_obj.location = rv_base_loc
    hub_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(hub_obj)
    st.apply_material(hub_obj, mat_aluminum)

    # Mudflaps behind rear wheels
    mud_mesh = bpy.data.meshes.new("RV_Mudflaps_Mesh")
    bm_md = bmesh.new()
    for side_x in [wheel_track / 2.0, -wheel_track / 2.0]:
        make_box(bm_md, 0.25, 0.02, 0.32, matrix=Matrix.Translation(Vector((side_x, wheel_y_rear - 0.42, 0.28))))
    bm_md.to_mesh(mud_mesh)
    bm_md.free()
    mud_obj = bpy.data.objects.new("RV_Mudflaps", mud_mesh)
    mud_obj.location = rv_base_loc
    mud_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(mud_obj)
    st.apply_material(mud_obj, mat_black_trim)

    # Rear Mounted Spare Tire & Weather Cover
    spare_mesh = bpy.data.meshes.new("RV_Spare_Tire_Mesh")
    bm_sp = bmesh.new()
    rot_sp = Matrix.Rotation(math.radians(90.0), 4, 'X')
    trans_sp = Matrix.Translation(Vector((-0.45, coach_y_center - (coach_len / 2.0) - 0.16, 1.15)))
    make_cylinder(bm_sp, radius=0.34, depth=0.20, matrix=trans_sp @ rot_sp, segments=18)
    make_cylinder(bm_sp, radius=0.06, depth=0.02, matrix=Matrix.Translation(Vector((-0.45, coach_y_center - (coach_len / 2.0) - 0.27, 1.15))) @ rot_sp, segments=10)
    bm_sp.to_mesh(spare_mesh)
    bm_sp.free()
    spare_obj = bpy.data.objects.new("RV_Spare_Tire", spare_mesh)
    spare_obj.location = rv_base_loc
    spare_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(spare_obj)
    st.apply_material(spare_obj, mat_black_trim)

    # Rear Aluminum Access Ladder
    ladder_mesh = bpy.data.meshes.new("RV_Ladder_Mesh")
    bm_ld = bmesh.new()
    lad_x = -0.72
    lad_y = coach_y_center - (coach_len / 2.0) - 0.09
    for rx in [lad_x - 0.16, lad_x + 0.16]:
        make_cylinder(bm_ld, radius=0.015, depth=1.85, matrix=Matrix.Translation(Vector((rx, lad_y, 1.45))), segments=8)
    for rung_i in range(7):
        rz = 0.65 + rung_i * 0.26
        rot_r = Matrix.Rotation(math.radians(90.0), 4, 'Y')
        make_cylinder(bm_ld, radius=0.012, depth=0.32, matrix=Matrix.Translation(Vector((lad_x, lad_y, rz))) @ rot_r, segments=8)
    bm_ld.to_mesh(ladder_mesh)
    bm_ld.free()
    ladder_obj = bpy.data.objects.new("RV_Ladder", ladder_mesh)
    ladder_obj.location = rv_base_loc
    ladder_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(ladder_obj)
    st.apply_material(ladder_obj, mat_aluminum)

    # Roof Rack Basket & Luggage
    rack_mesh = bpy.data.meshes.new("RV_Roof_Rack_Mesh")
    bm_rk = bmesh.new()
    rk_z = coach_z_center + (coach_h / 2.0) + 0.08
    rk_len, rk_w = 2.45, 1.75
    for px, py, r_l, is_x in [
        (0, coach_y_center + rk_len/2.0, rk_w, True),
        (0, coach_y_center - rk_len/2.0, rk_w, True),
        (rk_w/2.0, coach_y_center, rk_len, False),
        (-rk_w/2.0, coach_y_center, rk_len, False)
    ]:
        rot_pipe = Matrix.Rotation(math.radians(90.0), 4, 'Y' if is_x else 'X')
        make_cylinder(bm_rk, radius=0.016, depth=r_l, matrix=Matrix.Translation(Vector((px, py, rk_z + 0.12))) @ rot_pipe, segments=8)
    bm_rk.to_mesh(rack_mesh)
    bm_rk.free()
    rack_obj = bpy.data.objects.new("RV_Roof_Rack", rack_mesh)
    rack_obj.location = rv_base_loc
    rack_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(rack_obj)
    st.apply_material(rack_obj, mat_aluminum)

    # Roof Luggage: 2 Weathered Wooden Crates + 1 Olive Canvas Duffel
    cargo_mesh = bpy.data.meshes.new("RV_Roof_Cargo_Mesh")
    bm_cg = bmesh.new()
    make_box(bm_cg, 0.65, 0.78, 0.42, matrix=Matrix.Translation(Vector((-0.35, coach_y_center - 0.50, rk_z + 0.22))))
    make_box(bm_cg, 0.58, 0.72, 0.38, matrix=Matrix.Translation(Vector((0.38, coach_y_center - 0.45, rk_z + 0.20))))
    rot_df = Matrix.Rotation(math.radians(90.0), 4, 'Y')
    make_cylinder(bm_cg, radius=0.18, depth=0.88, matrix=Matrix.Translation(Vector((0.05, coach_y_center + 0.45, rk_z + 0.18))) @ rot_df, segments=14)
    bm_cg.to_mesh(cargo_mesh)
    bm_cg.free()
    cargo_obj = bpy.data.objects.new("RV_Roof_Cargo", cargo_mesh)
    cargo_obj.location = rv_base_loc
    cargo_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(cargo_obj)
    st.apply_material(cargo_obj, st.material("wood"))

    # Deployed Awning Assembly (Extending out to passenger side +X toward road)
    awn_mesh = bpy.data.meshes.new("RV_Awning_Mesh")
    bm_awn = bmesh.new()
    
    awn_root_x = (coach_w / 2.0) + 0.02
    awn_root_y_start = -1.85
    awn_root_y_end = 1.38
    awn_root_z = coach_z_center + (coach_h / 2.0) - 0.04
    
    proj_dist = 2.15
    tilt_angle = math.radians(20.0)
    awn_tip_x = awn_root_x + proj_dist * math.cos(tilt_angle)
    awn_tip_z = awn_root_z - proj_dist * math.sin(tilt_angle)

    v_a1 = bm_awn.verts.new((awn_root_x, awn_root_y_start, awn_root_z))
    v_a2 = bm_awn.verts.new((awn_root_x, awn_root_y_end, awn_root_z))
    v_a3 = bm_awn.verts.new((awn_tip_x, awn_root_y_end, awn_tip_z))
    v_a4 = bm_awn.verts.new((awn_tip_x, awn_root_y_start, awn_tip_z))
    bm_awn.faces.new((v_a1, v_a2, v_a3, v_a4))

    # Hanging valance/flap along awning edge
    v_f3 = bm_awn.verts.new((awn_tip_x, awn_root_y_end, awn_tip_z - 0.15))
    v_f4 = bm_awn.verts.new((awn_tip_x, awn_root_y_start, awn_tip_z - 0.15))
    bm_awn.faces.new((v_a4, v_a3, v_f3, v_f4))

    bm_awn.to_mesh(awn_mesh)
    bm_awn.free()
    awn_obj = bpy.data.objects.new("RV_Awning", awn_mesh)
    awn_obj.location = rv_base_loc
    awn_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(awn_obj)
    st.apply_material(awn_obj, mat_awning)

    # Awning Aluminum Support Poles (2 telescoping legs down to grass)
    poles_mesh = bpy.data.meshes.new("RV_Awning_Poles_Mesh")
    bm_pol = bmesh.new()
    for py in [awn_root_y_start + 0.12, awn_root_y_end - 0.12]:
        pole_h = awn_tip_z
        make_cylinder(bm_pol, radius=0.015, depth=pole_h, matrix=Matrix.Translation(Vector((awn_tip_x, py, pole_h / 2.0))), segments=8)
    bm_pol.to_mesh(poles_mesh)
    bm_pol.free()
    poles_obj = bpy.data.objects.new("RV_Awning_Poles", poles_mesh)
    poles_obj.location = rv_base_loc
    poles_obj.rotation_euler = (0, 0, rv_yaw)
    col_rv.objects.link(poles_obj)
    st.apply_material(poles_obj, mat_aluminum)

    # -------------------------------------------------------------------------
    # 9. Campsite Lounge Props (Chairs, Table, Thermos, Mug, Map)
    # -------------------------------------------------------------------------
    print("Staging campsite lounge props under the awning...")
    
    def make_detailed_camp_chair(name, loc, yaw_angle):
        ch_mesh = bpy.data.meshes.new(f"{name}_Mesh")
        bm_ch = bmesh.new()
        seat_w = 0.52
        seat_d = 0.46
        seat_z = 0.44
        # Fabric seat
        make_box(bm_ch, seat_w, seat_d, 0.04, matrix=Matrix.Translation(Vector((0, 0, seat_z))))
        # Fabric backrest
        make_box(bm_ch, seat_w, 0.04, 0.52, matrix=Matrix.Translation(Vector((0, -seat_d/2.0 + 0.02, seat_z + 0.28))))
        # Scissor X-frame legs
        for lx, ly, rot_ang in [
            (-seat_w/2.2, 0, 0.45),
            (-seat_w/2.2, 0, -0.45),
            (seat_w/2.2, 0, 0.45),
            (seat_w/2.2, 0, -0.45)
        ]:
            rot_leg = Matrix.Rotation(rot_ang, 4, 'Y')
            make_cylinder(bm_ch, radius=0.012, depth=0.48, matrix=Matrix.Translation(Vector((lx, ly, seat_z / 2.0))) @ rot_leg, segments=6)
        bm_ch.to_mesh(ch_mesh)
        bm_ch.free()
        ch_obj = bpy.data.objects.new(name, ch_mesh)
        ch_obj.location = loc
        ch_obj.rotation_euler = (0, 0, yaw_angle)
        col_props.objects.link(ch_obj)
        st.apply_material(ch_obj, mat_chair_fabric)
        return ch_obj

    rot_mat = Matrix.Rotation(rv_yaw, 4, 'Z')
    
    # Position chairs & table directly under the yellow awning on passenger side
    chair1_local = Vector((1.75, -0.65, 0.0))
    chair1_world = rv_base_loc + rot_mat @ chair1_local
    make_detailed_camp_chair("Camp_Chair_Left", loc=chair1_world, yaw_angle=rv_yaw + math.radians(22.0))

    chair2_local = Vector((1.75, 0.68, 0.0))
    chair2_world = rv_base_loc + rot_mat @ chair2_local
    make_detailed_camp_chair("Camp_Chair_Right", loc=chair2_world, yaw_angle=rv_yaw + math.radians(-32.0))

    # Slatted Natural Wood Camp Table
    tbl_mesh = bpy.data.meshes.new("Camp_Table_Mesh")
    bm_t = bmesh.new()
    tbl_w, tbl_d, tbl_h = 0.56, 0.56, 0.44
    for si in range(5):
        s_y = -tbl_d/2.0 + 0.056 + si * 0.112
        make_box(bm_t, tbl_w, 0.095, 0.025, matrix=Matrix.Translation(Vector((0, s_y, tbl_h))))
    for tx, ty in [(-tbl_w/2.2, -tbl_d/2.2), (tbl_w/2.2, -tbl_d/2.2), (-tbl_w/2.2, tbl_d/2.2), (tbl_w/2.2, tbl_d/2.2)]:
        make_cylinder(bm_t, radius=0.014, depth=tbl_h, matrix=Matrix.Translation(Vector((tx, ty, tbl_h / 2.0))), segments=6)
    bm_t.to_mesh(tbl_mesh)
    bm_t.free()
    tbl_obj = bpy.data.objects.new("Camp_Table", tbl_mesh)
    table_local = Vector((1.80, 0.02, 0.0))
    table_world = rv_base_loc + rot_mat @ table_local
    tbl_obj.location = table_world
    tbl_obj.rotation_euler = (0, 0, rv_yaw + math.radians(10.0))
    col_props.objects.link(tbl_obj)
    st.apply_material(tbl_obj, st.material("wood"))

    # Tabletop Props (Stainless Thermos Flask + Enamel Coffee Mug + Travel Guidebook)
    prop_mesh = bpy.data.meshes.new("Tabletop_Items_Mesh")
    bm_tp = bmesh.new()
    # Thermos flask
    make_cylinder(bm_tp, radius=0.038, depth=0.22, matrix=Matrix.Translation(Vector((-0.08, 0.06, tbl_h + 0.11))), segments=12)
    # Enamel mug
    make_cylinder(bm_tp, radius=0.035, depth=0.08, matrix=Matrix.Translation(Vector((0.08, -0.05, tbl_h + 0.04))), segments=12)
    # Open guidebook
    make_box(bm_tp, 0.24, 0.18, 0.012, matrix=Matrix.Translation(Vector((0.02, -0.12, tbl_h + 0.008))))
    # Smooth pebble anchor
    bmesh.ops.create_uvsphere(bm_tp, u_segments=8, v_segments=6, radius=0.022, matrix=Matrix.Translation(Vector((0.08, -0.14, tbl_h + 0.025))))
    bm_tp.to_mesh(prop_mesh)
    bm_tp.free()
    prop_obj = bpy.data.objects.new("Tabletop_Items", prop_mesh)
    prop_obj.location = table_world
    prop_obj.rotation_euler = (0, 0, rv_yaw + math.radians(10.0))
    col_props.objects.link(prop_obj)
    st.apply_material(prop_obj, mat_aluminum)

    # -------------------------------------------------------------------------
    # 10. Roadside Infrastructure (Utility Pole, Insulators, Powerlines, Delineator)
    # -------------------------------------------------------------------------
    print("Constructing wooden utility pole, ceramic insulators, and powerlines...")
    pole_mesh = bpy.data.meshes.new("Utility_Pole_Mesh")
    bm_p = bmesh.new()
    pole_h, pole_r = 10.0, 0.14
    make_cylinder(bm_p, radius=pole_r, depth=pole_h, matrix=Matrix.Translation(Vector((0, 0, pole_h / 2.0))), segments=14)
    # Crossarm
    make_box(bm_p, 2.20, 0.14, 0.14, matrix=Matrix.Translation(Vector((0, 0, 8.80))))
    # Ceramic Pin Insulators
    for ix in [-0.85, 0.0, 0.85]:
        make_cylinder(bm_p, radius=0.045, depth=0.18, matrix=Matrix.Translation(Vector((ix, 0, 8.96))), segments=8)
    # Climbing rungs (attached securely through the center of the pole!)
    for rung_i in range(12):
        rz = 1.8 + rung_i * 0.58
        side_sgn = 1 if rung_i % 2 == 0 else -1
        make_cylinder(bm_p, radius=0.012, depth=0.20, matrix=Matrix.Translation(Vector((side_sgn * (pole_r * 0.6), 0, rz))), segments=6)
    bm_p.to_mesh(pole_mesh)
    bm_p.free()
    pole_obj = bpy.data.objects.new("Utility_Pole", pole_mesh)
    pole_obj.location = (-4.8, -4.5, 0.0)
    col_infra.objects.link(pole_obj)
    st.apply_material(pole_obj, mat_wood_pole)

    # Overhead Sagging Powerlines cutting diagonally across the sky
    lines_mesh = bpy.data.meshes.new("Powerlines_Mesh")
    bm_pl = bmesh.new()
    for line_idx, ix in enumerate([-0.85, 0.0, 0.85]):
        p_start = Vector((-4.8 + ix, -4.5, 9.02))
        p_end = Vector((85.0 + ix * 1.5, 185.0, 16.5))
        
        pts = 28
        prev_p = p_start
        for step in range(1, pts + 1):
            t = step / pts
            p_curr = p_start.lerp(p_end, t)
            sag = 2.4 * math.sin(t * math.pi)
            p_curr.z -= sag
            
            seg_vec = p_curr - prev_p
            seg_len = seg_vec.length
            seg_mid = (prev_p + p_curr) / 2.0
            
            rot_q = Vector((0, 0, 1)).rotation_difference(seg_vec.normalized())
            mat_trans = Matrix.Translation(seg_mid) @ rot_q.to_matrix().to_4x4()
            
            make_cylinder(bm_pl, radius=0.007, depth=seg_len, matrix=mat_trans, segments=6)
            prev_p = p_curr
            
    bm_pl.to_mesh(lines_mesh)
    bm_pl.free()
    lines_obj = bpy.data.objects.new("Overhead_Powerlines", lines_mesh)
    col_infra.objects.link(lines_obj)
    st.apply_material(lines_obj, mat_black_trim)

    # Roadside Delineator / Reflector Post
    delin_mesh = bpy.data.meshes.new("Delineator_Post_Mesh")
    bm_dl = bmesh.new()
    make_cylinder(bm_dl, radius=0.045, depth=0.90, matrix=Matrix.Translation(Vector((0, 0, 0.45))), segments=8)
    rot_x90 = Matrix.Rotation(math.radians(90.0), 4, 'X')
    make_cylinder(bm_dl, radius=0.035, depth=0.02, matrix=Matrix.Translation(Vector((0, 0.045, 0.78))) @ rot_x90, segments=8)
    bm_dl.to_mesh(delin_mesh)
    bm_dl.free()
    delin_obj = bpy.data.objects.new("Delineator_Post", delin_mesh)
    delin_obj.location = (-4.8, -7.5, 0.0)
    col_infra.objects.link(delin_obj)
    st.apply_material(delin_obj, mat_white_stripe)

    # -------------------------------------------------------------------------
    # 11. Off-screen Tree Shadow Caster (Dappled Foreground Asphalt Shadows)
    # -------------------------------------------------------------------------
    print("Placing off-screen foliage shadow caster for foreground asphalt...")
    shadow_mesh = bpy.data.meshes.new("Offscreen_Shadow_Foliage_Mesh")
    bm_sh = bmesh.new()
    for _ in range(40):
        sx = 0.6 + random.uniform(-2.4, 2.4)
        sy = -5.8 + random.uniform(-2.6, 2.6)
        sz = 4.4 + random.uniform(-0.6, 2.4)
        s_rad = random.uniform(0.35, 0.75)
        bmesh.ops.create_uvsphere(bm_sh, u_segments=6, v_segments=4, radius=s_rad, matrix=Matrix.Translation(Vector((sx, sy, sz))))
    bm_sh.to_mesh(shadow_mesh)
    bm_sh.free()
    shadow_obj = bpy.data.objects.new("Offscreen_Shadow_Foliage", shadow_mesh)
    shadow_obj.visible_camera = False # Invisible to camera, casts dappled foliage shadows
    col_lighting.objects.link(shadow_obj)
    st.apply_material(shadow_obj, st.material("leaf"))

    # -------------------------------------------------------------------------
    # 12. Export Scene to scene.blend
    # -------------------------------------------------------------------------
    print("Exporting final scene to scene.blend...")
    st.export_blend("scene.blend")
    print("Build complete! scene.blend saved successfully.")

if __name__ == "__main__":
    build_scene()
