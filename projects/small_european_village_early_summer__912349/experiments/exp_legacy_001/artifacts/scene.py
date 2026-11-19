"""
Le Val Fleuri — Hand-Painted European Alpine Village in Early Summer
AAA Hand-Painted Anime / Studio Ghibli Aesthetic Scene Generator
Author: Senior Environment Technical Artist & Art Director
Target Deliverable: scene.blend
"""

import bpy
import bmesh
import math
import mathutils
from mathutils import Vector, Euler, Matrix, Color
import random
import os
import shape_tools as st

# Reset scene cleanly
st.reset()

SEED = 42
random.seed(SEED)

# -----------------------------------------------------------------------------
# 1. Collection Hierarchy Setup
# -----------------------------------------------------------------------------
col_terrain      = st.ensure_collection("ENV_TERRAIN")
col_architecture = st.ensure_collection("ENV_ARCHITECTURE")
col_vegetation   = st.ensure_collection("ENV_VEGETATION")
col_props        = st.ensure_collection("ENV_PROPS")
col_characters   = st.ensure_collection("ENV_CHARACTERS")
col_sky          = st.ensure_collection("ENV_SKY_ATMOSPHERE")
col_lighting     = st.ensure_collection("ENV_LIGHTING")

# -----------------------------------------------------------------------------
# 2. Material System (Stylized Gouache / Watercolor Anime Pipeline)
# -----------------------------------------------------------------------------
_materials = {}

def create_anime_shader(name, base_color=(0.8, 0.8, 0.8, 1.0), roughness=0.75, specular=0.15,
                        metallic=0.0, sss_weight=0.0, sss_color=None,
                        emission_color=(0,0,0,1), emission_strength=0.0,
                        noise_scale=0.0, noise_color=None, noise_detail=3.0,
                        noise2_scale=0.0, noise2_color=None,
                        bump_strength=0.0):
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
        _materials[name] = mat
        return mat

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new(type='ShaderNodeOutputMaterial')
    out.location = (600, 0)

    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (200, 0)
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Specular IOR Level'].default_value = specular
    bsdf.inputs['Metallic'].default_value = metallic

    if sss_weight > 0.0:
        try:
            bsdf.inputs['Subsurface Weight'].default_value = sss_weight
            if sss_color:
                bsdf.inputs['Subsurface Radius'].default_value = (sss_color[0]*0.6, sss_color[1]*0.6, sss_color[2]*0.6)
        except Exception:
            pass

    if emission_strength > 0.0:
        try:
            bsdf.inputs['Emission Color'].default_value = emission_color
            bsdf.inputs['Emission Strength'].default_value = emission_strength
        except Exception:
            pass

    if noise_scale > 0.0 and noise_color is not None:
        tex_coord = nodes.new(type='ShaderNodeTexCoord')
        tex_coord.location = (-800, 0)

        noise = nodes.new(type='ShaderNodeTexNoise')
        noise.location = (-600, 0)
        noise.inputs['Scale'].default_value = noise_scale
        noise.inputs['Detail'].default_value = noise_detail
        noise.inputs['Roughness'].default_value = 0.5
        links.new(tex_coord.outputs['Object'], noise.inputs['Vector'])

        color_ramp = nodes.new(type='ShaderNodeValToRGB')
        color_ramp.location = (-400, 0)
        color_ramp.color_ramp.elements[0].position = 0.25
        color_ramp.color_ramp.elements[0].color = base_color
        color_ramp.color_ramp.elements[1].position = 0.75
        color_ramp.color_ramp.elements[1].color = noise_color
        links.new(noise.outputs['Fac'], color_ramp.inputs['Fac'])

        if noise2_scale > 0.0 and noise2_color is not None:
            noise2 = nodes.new(type='ShaderNodeTexNoise')
            noise2.location = (-600, -250)
            noise2.inputs['Scale'].default_value = noise2_scale
            noise2.inputs['Detail'].default_value = 2.0
            links.new(tex_coord.outputs['Object'], noise2.inputs['Vector'])

            mix = nodes.new(type='ShaderNodeMix')
            mix.location = (-150, 0)
            mix.data_type = 'RGBA'
            mix.clamp_result = True
            links.new(color_ramp.outputs['Color'], mix.inputs[6])
            mix.inputs[7].default_value = noise2_color
            links.new(noise2.outputs['Fac'], mix.inputs[0])
            links.new(mix.outputs[2], bsdf.inputs['Base Color'])
        else:
            links.new(color_ramp.outputs['Color'], bsdf.inputs['Base Color'])

        if bump_strength > 0.0:
            bump = nodes.new(type='ShaderNodeBump')
            bump.location = (0, -200)
            bump.inputs['Strength'].default_value = bump_strength
            bump.inputs['Distance'].default_value = 0.04
            links.new(noise.outputs['Fac'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    else:
        bsdf.inputs['Base Color'].default_value = base_color

    _materials[name] = mat
    return mat

# Hand-Painted Anime Materials Palette
mat_ashlar = create_anime_shader("M_Ashlar_Stone",
    base_color=(0.88, 0.82, 0.70, 1.0),
    roughness=0.78, specular=0.16,
    noise_scale=4.5, noise_color=(0.74, 0.66, 0.54, 1.0),
    noise2_scale=12.0, noise2_color=(0.64, 0.56, 0.45, 1.0),
    bump_strength=0.04)

mat_slaked_plaster = create_anime_shader("M_Slaked_Plaster",
    base_color=(0.96, 0.93, 0.86, 1.0),
    roughness=0.84, specular=0.08,
    noise_scale=6.0, noise_color=(0.86, 0.80, 0.68, 1.0),
    bump_strength=0.02)

mat_ochre_plaster = create_anime_shader("M_Ochre_Plaster",
    base_color=(0.92, 0.78, 0.56, 1.0),
    roughness=0.80, specular=0.12,
    noise_scale=5.0, noise_color=(0.80, 0.62, 0.42, 1.0),
    bump_strength=0.03)

mat_colombage_oak = create_anime_shader("M_Colombage_Oak",
    base_color=(0.18, 0.10, 0.05, 1.0),
    roughness=0.70, specular=0.18,
    noise_scale=14.0, noise_color=(0.10, 0.05, 0.02, 1.0),
    bump_strength=0.05)

mat_terracotta_tiles = create_anime_shader("M_Terracotta_Roof",
    base_color=(0.84, 0.38, 0.18, 1.0),
    roughness=0.72, specular=0.16,
    noise_scale=8.0, noise_color=(0.66, 0.25, 0.10, 1.0),
    noise2_scale=20.0, noise2_color=(0.48, 0.58, 0.22, 1.0),
    bump_strength=0.04)

mat_chapel_stone = create_anime_shader("M_Chapel_Stone",
    base_color=(0.84, 0.78, 0.70, 1.0),
    roughness=0.76, specular=0.14,
    noise_scale=6.0, noise_color=(0.70, 0.64, 0.54, 1.0),
    bump_strength=0.03)

mat_cobblestone = create_anime_shader("M_Cobblestone",
    base_color=(0.74, 0.68, 0.58, 1.0),
    roughness=0.64, specular=0.26,
    noise_scale=10.0, noise_color=(0.58, 0.52, 0.42, 1.0),
    noise2_scale=25.0, noise2_color=(0.44, 0.54, 0.25, 1.0),
    bump_strength=0.06)

mat_curb_stone = create_anime_shader("M_Curb_Stone",
    base_color=(0.78, 0.72, 0.62, 1.0),
    roughness=0.74, specular=0.18,
    noise_scale=8.0, noise_color=(0.64, 0.58, 0.48, 1.0),
    bump_strength=0.04)

mat_grass_lush = create_anime_shader("M_Grass_Lush",
    base_color=(0.50, 0.76, 0.18, 1.0),
    roughness=0.66, specular=0.18,
    noise_scale=4.0, noise_color=(0.64, 0.86, 0.24, 1.0),
    sss_weight=0.55, sss_color=(0.58, 0.88, 0.22))

mat_foliage_broadleaf = create_anime_shader("M_Foliage_Broadleaf",
    base_color=(0.44, 0.74, 0.16, 1.0),
    roughness=0.52, specular=0.20,
    noise_scale=6.0, noise_color=(0.62, 0.86, 0.22, 1.0),
    sss_weight=0.60, sss_color=(0.60, 0.88, 0.22))

mat_foliage_ivy = create_anime_shader("M_Foliage_Ivy",
    base_color=(0.36, 0.64, 0.14, 1.0),
    roughness=0.48, specular=0.24,
    noise_scale=8.0, noise_color=(0.54, 0.78, 0.18, 1.0),
    sss_weight=0.55, sss_color=(0.50, 0.80, 0.18))

mat_pine_needles = create_anime_shader("M_Pine_Needles",
    base_color=(0.24, 0.48, 0.20, 1.0),
    roughness=0.64, specular=0.14,
    noise_scale=8.0, noise_color=(0.16, 0.36, 0.14, 1.0),
    sss_weight=0.35, sss_color=(0.30, 0.58, 0.22))

mat_tree_trunk = create_anime_shader("M_Tree_Trunk",
    base_color=(0.36, 0.25, 0.16, 1.0),
    roughness=0.80, specular=0.12,
    noise_scale=12.0, noise_color=(0.24, 0.15, 0.09, 1.0),
    bump_strength=0.04)

mat_distant_mountain = create_anime_shader("M_Distant_Mountain",
    base_color=(0.50, 0.66, 0.46, 1.0),
    roughness=0.86, specular=0.10,
    noise_scale=2.5, noise_color=(0.60, 0.74, 0.54, 1.0),
    sss_weight=0.25, sss_color=(0.58, 0.72, 0.50))

mat_poppy_red = create_anime_shader("M_Poppy_Red",
    base_color=(0.98, 0.10, 0.06, 1.0),
    roughness=0.40, specular=0.28,
    sss_weight=0.70, sss_color=(1.0, 0.15, 0.08))

mat_poppy_center = create_anime_shader("M_Poppy_Center",
    base_color=(0.06, 0.05, 0.04, 1.0),
    roughness=0.60, specular=0.15)

mat_daisy_white = create_anime_shader("M_Daisy_White",
    base_color=(0.99, 0.99, 0.98, 1.0),
    roughness=0.36, specular=0.26,
    sss_weight=0.45, sss_color=(1.0, 1.0, 0.92))

mat_flower_yellow = create_anime_shader("M_Flower_Yellow",
    base_color=(1.0, 0.84, 0.06, 1.0),
    roughness=0.34, specular=0.38,
    sss_weight=0.55, sss_color=(1.0, 0.88, 0.14))

mat_geranium_pink = create_anime_shader("M_Geranium_Pink",
    base_color=(0.96, 0.18, 0.36, 1.0),
    roughness=0.40, specular=0.26,
    sss_weight=0.58, sss_color=(0.99, 0.28, 0.44))

mat_lavender_purple = create_anime_shader("M_Lavender_Purple",
    base_color=(0.60, 0.46, 0.80, 1.0),
    roughness=0.48, specular=0.22,
    sss_weight=0.50, sss_color=(0.68, 0.52, 0.88))

mat_wisteria_flower = create_anime_shader("M_Wisteria_Flower",
    base_color=(0.66, 0.50, 0.85, 1.0),
    roughness=0.46, specular=0.26,
    sss_weight=0.60, sss_color=(0.74, 0.58, 0.90))

mat_shutter_sage = create_anime_shader("M_Shutter_Sage",
    base_color=(0.46, 0.60, 0.46, 1.0),
    roughness=0.66, specular=0.20,
    noise_scale=10.0, noise_color=(0.36, 0.48, 0.36, 1.0))

mat_wood_warm = create_anime_shader("M_Wood_Warm",
    base_color=(0.54, 0.34, 0.19, 1.0),
    roughness=0.68, specular=0.18,
    noise_scale=12.0, noise_color=(0.40, 0.24, 0.11, 1.0))

mat_wrought_iron = create_anime_shader("M_Wrought_Iron",
    base_color=(0.14, 0.15, 0.16, 1.0),
    roughness=0.55, specular=0.45, metallic=0.80)

mat_copper_verdigris = create_anime_shader("M_Copper_Verdigris",
    base_color=(0.38, 0.74, 0.64, 1.0),
    roughness=0.56, specular=0.32, metallic=0.40)

mat_window_glass = create_anime_shader("M_Window_Glass",
    base_color=(0.12, 0.20, 0.25, 1.0),
    roughness=0.06, specular=0.95)

mat_bakery_glow = create_anime_shader("M_Bakery_Glow",
    base_color=(1.0, 0.84, 0.50, 1.0),
    roughness=0.16, specular=0.50,
    emission_color=(1.0, 0.76, 0.40, 1.0),
    emission_strength=6.5)

mat_lantern_glow = create_anime_shader("M_Lantern_Glow",
    base_color=(1.0, 0.90, 0.60, 1.0),
    roughness=0.16, specular=0.50,
    emission_color=(1.0, 0.84, 0.44, 1.0),
    emission_strength=7.0)

mat_bread_baked = create_anime_shader("M_Bread_Baked",
    base_color=(0.82, 0.50, 0.19, 1.0),
    roughness=0.64, specular=0.20,
    noise_scale=15.0, noise_color=(0.94, 0.76, 0.46, 1.0))

mat_bicycle_teal = create_anime_shader("M_Bicycle_Teal",
    base_color=(0.16, 0.50, 0.52, 1.0),
    roughness=0.30, specular=0.70, metallic=0.30)

mat_bicycle_chrome = create_anime_shader("M_Bicycle_Chrome",
    base_color=(0.90, 0.92, 0.94, 1.0),
    roughness=0.16, specular=0.95, metallic=0.95)

mat_cat_tabby = create_anime_shader("M_Cat_Tabby",
    base_color=(0.92, 0.50, 0.18, 1.0),
    roughness=0.60, specular=0.22,
    noise_scale=12.0, noise_color=(0.99, 0.92, 0.82, 1.0),
    sss_weight=0.50, sss_color=(0.95, 0.58, 0.25))

mat_villager_skirt = create_anime_shader("M_Villager_Skirt",
    base_color=(0.14, 0.22, 0.38, 1.0),
    roughness=0.75, specular=0.10)

mat_villager_blouse = create_anime_shader("M_Villager_Blouse",
    base_color=(0.97, 0.95, 0.90, 1.0),
    roughness=0.78, specular=0.10)

mat_villager_hair = create_anime_shader("M_Villager_Hair",
    base_color=(0.28, 0.16, 0.08, 1.0),
    roughness=0.70, specular=0.15)

mat_sign_cafe = create_anime_shader("M_Sign_Cafe",
    base_color=(0.94, 0.90, 0.82, 1.0),
    roughness=0.56, specular=0.20)

mat_chalkboard_black = create_anime_shader("M_Chalkboard_Black",
    base_color=(0.08, 0.10, 0.12, 1.0),
    roughness=0.85, specular=0.08)

mat_anime_cloud = create_anime_shader("M_Anime_Cloud",
    base_color=(0.99, 0.98, 0.96, 1.0),
    roughness=0.28, specular=0.20,
    sss_weight=0.75, sss_color=(1.0, 0.95, 0.90),
    emission_color=(1.0, 0.96, 0.92, 1.0),
    emission_strength=0.18)

# -----------------------------------------------------------------------------
# 3. Geometry Construction Helpers
# -----------------------------------------------------------------------------

def add_cube_mesh(bm, center, size, rot_euler=None):
    half = Vector(size) * 0.5
    local_verts = [
        Vector((-half.x, -half.y, -half.z)),
        Vector(( half.x, -half.y, -half.z)),
        Vector(( half.x,  half.y, -half.z)),
        Vector((-half.x,  half.y, -half.z)),
        Vector((-half.x, -half.y,  half.z)),
        Vector(( half.x, -half.y,  half.z)),
        Vector(( half.x,  half.y,  half.z)),
        Vector((-half.x,  half.y,  half.z))
    ]
    mat = Matrix.Translation(Vector(center))
    if rot_euler:
        mat = mat @ Euler(rot_euler).to_matrix().to_4x4()
    
    bm_verts = [bm.verts.new(mat @ v) for v in local_verts]
    faces = [
        (bm_verts[0], bm_verts[1], bm_verts[2], bm_verts[3]),
        (bm_verts[4], bm_verts[7], bm_verts[6], bm_verts[5]),
        (bm_verts[0], bm_verts[4], bm_verts[5], bm_verts[1]),
        (bm_verts[1], bm_verts[5], bm_verts[6], bm_verts[2]),
        (bm_verts[2], bm_verts[6], bm_verts[7], bm_verts[3]),
        (bm_verts[3], bm_verts[7], bm_verts[4], bm_verts[0])
    ]
    for f in faces:
        bm.faces.new(f)

def add_cylinder_mesh(bm, center, radius, height, segments=12, rot_euler=None):
    mat = Matrix.Translation(Vector(center))
    if rot_euler:
        mat = mat @ Euler(rot_euler).to_matrix().to_4x4()
    
    top_verts = []
    bot_verts = []
    half_h = height * 0.5
    for i in range(segments):
        angle = 2.0 * math.pi * i / segments
        x = radius * math.cos(angle)
        y = radius * math.sin(angle)
        top_verts.append(bm.verts.new(mat @ Vector((x, y, half_h))))
        bot_verts.append(bm.verts.new(mat @ Vector((x, y, -half_h))))
    
    for i in range(segments):
        i_next = (i + 1) % segments
        bm.faces.new((bot_verts[i], top_verts[i], top_verts[i_next], bot_verts[i_next]))
    
    bm.faces.new(reversed(top_verts))
    bm.faces.new(bot_verts)

def add_sphere_mesh(bm, center, radius, seg_u=10, seg_v=8):
    mat = Matrix.Translation(Vector(center))
    verts_grid = []
    for j in range(seg_v + 1):
        v_frac = j / seg_v
        phi = math.pi * v_frac - math.pi * 0.5
        row = []
        for i in range(seg_u):
            u_frac = i / seg_u
            theta = 2.0 * math.pi * u_frac
            x = radius * math.cos(phi) * math.cos(theta)
            y = radius * math.sin(phi) * math.sin(theta)
            z = radius * math.sin(phi)
            row.append(bm.verts.new(mat @ Vector((x, y, z))))
        verts_grid.append(row)
    
    for j in range(seg_v):
        for i in range(seg_u):
            i_next = (i + 1) % seg_u
            bm.faces.new((
                verts_grid[j][i],
                verts_grid[j][i_next],
                verts_grid[j+1][i_next],
                verts_grid[j+1][i]
            ))

def mesh_from_bmesh(name, bm, material, collection, smooth=False):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj

# -----------------------------------------------------------------------------
# 4. Topography & Elevation Logic
# -----------------------------------------------------------------------------

def road_center_x(y):
    if y <= -4.0:
        return 0.0
    elif y <= 4.0:
        t = (y + 4.0) / 8.0
        return 0.0 + 0.6 * (t ** 1.2)
    elif y <= 16.0:
        t = (y - 4.0) / 12.0
        return 0.6 + 1.8 * (t ** 1.1)
    else:
        t = min(1.0, (y - 16.0) / 12.0)
        return 2.4 + 1.6 * t

def road_base_z(y):
    if y <= -6.0:
        return 0.0
    elif y <= 0.0:
        t = (y + 6.0) / 6.0
        return 0.0 + 0.35 * t
    elif y <= 10.0:
        t = y / 10.0
        return 0.35 + 0.9 * (t ** 1.1)
    elif y <= 22.0:
        t = (y - 10.0) / 12.0
        return 1.25 + 2.2 * (t ** 1.1)
    else:
        t = (y - 22.0) / 10.0
        return 3.45 + 1.6 * t

def get_ground_z(x, y):
    cx = road_center_x(y)
    rz = road_base_z(y)
    dist_road = abs(x - cx)
    road_half_w = 2.4

    if dist_road <= road_half_w:
        crown = 0.04 * (1.0 - (dist_road / road_half_w) ** 2)
        return rz + crown

    side_dist = dist_road - road_half_w
    if x < cx:
        if side_dist < 4.0:
            side_rise = 0.05 + 0.02 * side_dist
        else:
            d = side_dist - 4.0
            side_rise = 0.12 + 0.10 * d + 0.15 * math.sin(d * 0.3 + y * 0.1)
    else:
        if side_dist < 3.5:
            side_rise = 0.06 + 0.03 * side_dist
        else:
            d = side_dist - 3.5
            side_rise = 0.15 + 0.14 * d + 0.20 * math.sin(d * 0.25 + y * 0.08)

    bg_boost = 0.0
    if y > 16.0:
        dy = y - 16.0
        bg_boost = 0.12 * dy + 0.005 * (dy ** 2) + 0.3 * math.sin(x * 0.15) * math.cos(y * 0.08)

    return rz + side_rise + bg_boost

def build_terrain_and_meadow():
    bm = bmesh.new()
    x_min, x_max = -45.0, 50.0
    y_min, y_max = -20.0, 55.0
    nx, ny = 75, 75

    verts_grid = []
    for j in range(ny):
        v_frac = j / (ny - 1)
        y = y_min + v_frac * (y_max - y_min)
        row = []
        for i in range(nx):
            u_frac = i / (nx - 1)
            x = x_min + u_frac * (x_max - x_min)
            z = get_ground_z(x, y)
            row.append(bm.verts.new((x, y, z)))
        verts_grid.append(row)

    bm.verts.ensure_lookup_table()

    for j in range(ny - 1):
        for i in range(nx - 1):
            v1 = verts_grid[j][i]
            v2 = verts_grid[j][i+1]
            v3 = verts_grid[j+1][i+1]
            v4 = verts_grid[j+1][i]
            bm.faces.new((v1, v2, v3, v4))

    mesh_from_bmesh("Village_Terrain_Base", bm, mat_grass_lush, col_terrain, smooth=True)

def build_cobblestone_pavement():
    bm_road = bmesh.new()
    bm_curbs = bmesh.new()

    y_steps = 110
    x_lanes = 18
    road_half_w = 2.40

    road_verts = []
    for j in range(y_steps):
        v_frac = j / (y_steps - 1)
        y = -10.0 + v_frac * 42.0
        cx = road_center_x(y)
        rz = road_base_z(y)
        row = []
        for i in range(x_lanes):
            u_frac = (i / (x_lanes - 1)) * 2.0 - 1.0
            x = cx + u_frac * road_half_w
            jitter_z = 0.015 * math.sin(i * 3.5 + j * 2.1) + 0.010 * math.cos(i * 7.2 - j * 4.3)
            crown = 0.03 * (1.0 - u_frac ** 2)
            z = rz + crown + jitter_z + 0.02
            row.append(bm_road.verts.new((x, y, z)))
        road_verts.append(row)

    bm_road.verts.ensure_lookup_table()

    for j in range(y_steps - 1):
        for i in range(x_lanes - 1):
            v1 = road_verts[j][i]
            v2 = road_verts[j][i+1]
            v3 = road_verts[j+1][i+1]
            v4 = road_verts[j+1][i]
            bm_road.faces.new((v1, v2, v3, v4))

    mesh_from_bmesh("Cobblestone_Street_Surface", bm_road, mat_cobblestone, col_terrain, smooth=True)

    curb_y_steps = 65
    for j in range(curb_y_steps):
        v_frac = j / (curb_y_steps - 1)
        y = -9.0 + v_frac * 38.0
        cx = road_center_x(y)
        
        lx = cx - road_half_w - 0.12
        lz = get_ground_z(lx, y) + 0.06
        add_cube_mesh(bm_curbs, (lx, y, lz), (0.28, 0.55, 0.12), rot_euler=(0, 0, math.radians(random.uniform(-5, 5))))

        rx = cx + road_half_w + 0.12
        rz_curb = get_ground_z(rx, y) + 0.06
        add_cube_mesh(bm_curbs, (rx, y, rz_curb), (0.28, 0.55, 0.12), rot_euler=(0, 0, math.radians(random.uniform(-5, 5))))

    mesh_from_bmesh("Roadside_Curbs", bm_curbs, mat_curb_stone, col_terrain, smooth=False)

# -----------------------------------------------------------------------------
# 5. Architecture Helpers & Buildings
# -----------------------------------------------------------------------------

def build_terracotta_roof_mesh(bm, center, width, length, pitch_deg, overhang=0.35, rot_z=0.0):
    cx, cy, cz = center
    pitch_rad = math.radians(pitch_deg)
    half_w = (width * 0.5) + overhang
    half_l = (length * 0.5) + overhang
    ridge_h = half_w * math.tan(pitch_rad)
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')

    p_left_bot_1 = Vector((cx, cy, cz)) + rot_mat @ Vector((-half_w, -half_l, 0.0))
    p_left_bot_2 = Vector((cx, cy, cz)) + rot_mat @ Vector((-half_w,  half_l, 0.0))
    p_ridge_1    = Vector((cx, cy, cz)) + rot_mat @ Vector((0.0,     -half_l, ridge_h))
    p_ridge_2    = Vector((cx, cy, cz)) + rot_mat @ Vector((0.0,      half_l, ridge_h))
    p_right_bot_1 = Vector((cx, cy, cz)) + rot_mat @ Vector((half_w, -half_l, 0.0))
    p_right_bot_2 = Vector((cx, cy, cz)) + rot_mat @ Vector((half_w,  half_l, 0.0))

    v_lb1 = bm.verts.new(p_left_bot_1)
    v_lb2 = bm.verts.new(p_left_bot_2)
    v_r1  = bm.verts.new(p_ridge_1)
    v_r2  = bm.verts.new(p_ridge_2)
    v_rb1 = bm.verts.new(p_right_bot_1)
    v_rb2 = bm.verts.new(p_right_bot_2)

    bm.faces.new((v_lb1, v_lb2, v_r2, v_r1))
    bm.faces.new((v_r1, v_r2, v_rb2, v_rb1))

    v_r_mid_1 = bm.verts.new(Vector((cx, cy, cz)) + rot_mat @ Vector((0.0, -half_l + overhang, 0.0)))
    v_r_mid_2 = bm.verts.new(Vector((cx, cy, cz)) + rot_mat @ Vector((0.0,  half_l - overhang, 0.0)))
    bm.faces.new((v_lb1, v_r1, v_rb1, v_r_mid_1))
    bm.faces.new((v_lb2, v_r_mid_2, v_rb2, v_r2))

    n_caps = max(2, int(half_l * 2.0 / 0.35))
    for c in range(n_caps):
        u = (c + 0.5) / n_caps
        y_loc = -half_l + u * (2.0 * half_l)
        cap_pos = Vector((cx, cy, cz)) + rot_mat @ Vector((0.0, y_loc, ridge_h + 0.04))
        add_cylinder_mesh(bm, cap_pos, 0.10, 0.38, segments=8, rot_euler=(0, math.radians(90), rot_z))

def build_window_unit(bm_frames, bm_glass, bm_boxes, bm_blooms,
                      center, width, height, rot_z=0.0,
                      has_shutters=True, has_flowerbox=True, shutter_open_angle=75.0):
    cx, cy, cz = center
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    rot_euler = (0, 0, rot_z)

    th = 0.10
    frame_d = 0.12
    add_cube_mesh(bm_frames, Vector((cx, cy, cz + height*0.5 - th*0.5)), (width, frame_d, th), rot_euler=rot_euler)
    add_cube_mesh(bm_frames, Vector((cx, cy, cz - height*0.5 + th*0.5)), (width, frame_d, th), rot_euler=rot_euler)
    add_cube_mesh(bm_frames, Vector((cx, cy, cz)) + rot_mat @ Vector((-width*0.5 + th*0.5, 0, 0)), (th, frame_d, height - th*2), rot_euler=rot_euler)
    add_cube_mesh(bm_frames, Vector((cx, cy, cz)) + rot_mat @ Vector(( width*0.5 - th*0.5, 0, 0)), (th, frame_d, height - th*2), rot_euler=rot_euler)
    add_cube_mesh(bm_frames, Vector((cx, cy, cz)), (width - th*2, frame_d*0.6, 0.04), rot_euler=rot_euler)
    add_cube_mesh(bm_frames, Vector((cx, cy, cz)), (0.04, frame_d*0.6, height - th*2), rot_euler=rot_euler)

    add_cube_mesh(bm_glass, Vector((cx, cy, cz)), (width - th*1.6, 0.02, height - th*1.6), rot_euler=rot_euler)

    if has_shutters:
        shutter_w = (width - th) * 0.5
        shutter_h = height - th*0.5
        shutter_l_angle = rot_z - math.radians(shutter_open_angle)
        shutter_l_pos = Vector((cx, cy, cz)) + rot_mat @ Vector((-width*0.5 - shutter_w*0.4, 0.06, 0))
        add_cube_mesh(bm_frames, shutter_l_pos, (shutter_w, 0.04, shutter_h), rot_euler=(0, 0, shutter_l_angle))
        shutter_r_angle = rot_z + math.radians(shutter_open_angle)
        shutter_r_pos = Vector((cx, cy, cz)) + rot_mat @ Vector(( width*0.5 + shutter_w*0.4, 0.06, 0))
        add_cube_mesh(bm_frames, shutter_r_pos, (shutter_w, 0.04, shutter_h), rot_euler=(0, 0, shutter_r_angle))

    if has_flowerbox:
        box_w = width + 0.10
        box_d = 0.26
        box_h = 0.22
        box_pos = Vector((cx, cy, cz - height*0.5 - box_h*0.45)) + rot_mat @ Vector((0, 0.12, 0))
        add_cube_mesh(bm_boxes, box_pos, (box_w, box_d, box_h), rot_euler=rot_euler)

        n_blooms = 16
        for b in range(n_blooms):
            bx = random.uniform(-box_w*0.45, box_w*0.45)
            by = random.uniform(-box_d*0.4, box_d*0.4)
            bz = random.uniform(0.02, 0.14)
            b_pos = box_pos + rot_mat @ Vector((bx, by, bz + box_h*0.5))
            r = random.uniform(0.045, 0.075)
            add_sphere_mesh(bm_blooms, b_pos, r, seg_u=6, seg_v=5)

def build_masonry_chimney(bm, center, width, depth, height, num_pots=2):
    cx, cy, cz = center
    add_cube_mesh(bm, (cx, cy, cz + height*0.5), (width, depth, height))
    add_cube_mesh(bm, (cx, cy, cz + height + 0.06), (width + 0.15, depth + 0.15, 0.12))
    spacing = (width - 0.2) / max(1, num_pots)
    start_x = -width*0.5 + 0.15 + spacing*0.5
    for p in range(num_pots):
        px = cx + start_x + p * spacing
        add_cylinder_mesh(bm, (px, cy, cz + height + 0.35), 0.12, 0.45, segments=10)
        add_cylinder_mesh(bm, (px, cy, cz + height + 0.58), 0.14, 0.06, segments=10)

def build_boulangerie_building():
    """Builds Building 1: 'La Boulangerie' (Hero Left Foreground)."""
    bm_stone = bmesh.new()
    bm_plaster = bmesh.new()
    bm_oak = bmesh.new()
    bm_roof = bmesh.new()
    bm_glass = bmesh.new()
    bm_boxes = bmesh.new()
    bm_blooms = bmesh.new()
    bm_sign = bmesh.new()
    bm_interior = bmesh.new()

    base_x = -5.5
    base_y = -0.5
    base_z = get_ground_z(base_x, base_y)
    rot_z = math.radians(18.0)
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    rot_euler = (0, 0, rot_z)

    w = 3.4
    l = 5.6
    h_gf = 2.9
    h_2f = 3.0

    gf_center = Vector((base_x, base_y, base_z + h_gf * 0.5))
    add_cube_mesh(bm_stone, gf_center, (w, l, h_gf), rot_euler=rot_euler)

    # Street facade is +X face
    porch_w = 1.4
    porch_l = 3.4
    porch_h = 0.38
    porch_pos = Vector((base_x, base_y, base_z + porch_h * 0.5)) + rot_mat @ Vector((w * 0.5 + porch_w * 0.5, -0.4, 0))
    add_cube_mesh(bm_stone, porch_pos, (porch_w, porch_l, porch_h), rot_euler=rot_euler)

    n_steps = 3
    for s in range(n_steps):
        step_h = porch_h / n_steps
        step_w = 0.40
        step_l = 1.4
        step_pos = Vector((base_x, base_y, base_z + (n_steps - 1 - s + 0.5) * step_h)) + rot_mat @ Vector((w * 0.5 + porch_w + (s + 0.5) * step_w, -1.0, 0))
        add_cube_mesh(bm_stone, step_pos, (step_w, step_l, step_h), rot_euler=rot_euler)

    rail_start = porch_pos + rot_mat @ Vector((porch_w * 0.5 - 0.05, -porch_l * 0.5, porch_h * 0.5 + 0.85))
    rail_end   = porch_pos + rot_mat @ Vector((porch_w * 0.5 - 0.05,  porch_l * 0.5, porch_h * 0.5 + 0.85))
    add_cube_mesh(bm_oak, (rail_start + rail_end) * 0.5, (0.08, porch_l, 0.08), rot_euler=rot_euler)
    for p in range(5):
        u = p / 4.0
        post_pos = rail_start * (1.0 - u) + rail_end * u - Vector((0, 0, 0.42))
        add_cube_mesh(bm_oak, post_pos, (0.06, 0.06, 0.85), rot_euler=rot_euler)

    pot_positions = [
        porch_pos + rot_mat @ Vector((porch_w * 0.5 - 0.2, -porch_l * 0.35, porch_h * 0.5 + 0.22)),
        porch_pos + rot_mat @ Vector((porch_w * 0.5 - 0.2,  porch_l * 0.35, porch_h * 0.5 + 0.22)),
    ]
    for p_pos in pot_positions:
        add_cylinder_mesh(bm_boxes, p_pos, 0.18, 0.40, segments=10)
        for _ in range(8):
            add_sphere_mesh(bm_blooms, p_pos + Vector((random.uniform(-0.12, 0.12), random.uniform(-0.12, 0.12), 0.24)), 0.05, seg_u=6, seg_v=4)

    win_bay_w = 2.0
    win_bay_h = 1.65
    win_bay_pos = Vector((base_x, base_y, base_z + 1.70)) + rot_mat @ Vector((w * 0.5 + 0.06, 0.6, 0))
    add_cube_mesh(bm_interior, win_bay_pos - rot_mat @ Vector((0.15, 0, 0)), (0.1, win_bay_w - 0.1, win_bay_h - 0.1), rot_euler=rot_euler)
    add_cube_mesh(bm_glass, win_bay_pos + rot_mat @ Vector((0.04, 0, 0)), (0.04, win_bay_w, win_bay_h), rot_euler=rot_euler)
    add_cube_mesh(bm_oak, win_bay_pos, (0.16, win_bay_w + 0.15, 0.12), rot_euler=rot_euler)
    add_cube_mesh(bm_oak, win_bay_pos + Vector((0, 0, win_bay_h * 0.5)), (0.16, win_bay_w + 0.15, 0.12), rot_euler=rot_euler)
    add_cube_mesh(bm_oak, win_bay_pos, (0.08, 0.05, win_bay_h), rot_euler=rot_euler)
    add_cube_mesh(bm_oak, win_bay_pos, (0.08, win_bay_w, 0.05), rot_euler=rot_euler)

    for shelf_i in range(3):
        sz = base_z + 1.1 + shelf_i * 0.38
        shelf_pos = Vector((base_x, base_y, sz)) + rot_mat @ Vector((w * 0.5 - 0.05, 0.6, 0))
        add_cube_mesh(bm_oak, shelf_pos, (0.22, win_bay_w - 0.2, 0.04), rot_euler=rot_euler)
        for item_j in range(4):
            item_y_off = -0.55 + item_j * 0.38
            item_pos = shelf_pos + rot_mat @ Vector((0.02, item_y_off, 0.08))
            if shelf_i == 2:
                add_cylinder_mesh(bm_sign, item_pos, 0.04, 0.45, segments=8, rot_euler=(math.radians(20), 0, rot_z))
            else:
                add_sphere_mesh(bm_sign, item_pos, 0.09, seg_u=8, seg_v=6)

    sign_pos = Vector((base_x, base_y, base_z + 2.80)) + rot_mat @ Vector((w * 0.5 + 0.10, 0.6, 0))
    add_cube_mesh(bm_sign, sign_pos, (0.10, win_bay_w + 0.45, 0.42), rot_euler=rot_euler)
    add_cube_mesh(bm_oak, sign_pos + rot_mat @ Vector((0.02, 0, 0)), (0.06, win_bay_w + 0.50, 0.48), rot_euler=rot_euler)

    door_pos = Vector((base_x, base_y, base_z + 1.25)) + rot_mat @ Vector((w * 0.5 + 0.02, -0.6, 0))
    add_cube_mesh(bm_oak, door_pos, (0.08, 0.95, 2.1), rot_euler=rot_euler)

    gf_win_pos = Vector((base_x, base_y, base_z + 1.5)) + rot_mat @ Vector((w * 0.5 + 0.02, -1.8, 0))
    build_window_unit(bm_oak, bm_glass, bm_boxes, bm_blooms,
                      gf_win_pos, 1.1, 1.3, rot_z=rot_z, has_shutters=False, has_flowerbox=True)

    # Upper Floor Colombage Jetty
    overhang = 0.32
    c_2f = Vector((base_x, base_y, base_z + h_gf + h_2f * 0.5)) + rot_mat @ Vector((overhang * 0.5, 0, 0))
    w_2f = w + overhang
    add_cube_mesh(bm_plaster, c_2f, (w_2f, l, h_2f), rot_euler=rot_euler)

    n_corbels = 6
    for c in range(n_corbels):
        u = c / (n_corbels - 1)
        corb_y = -l * 0.5 + 0.4 + u * (l - 0.8)
        corb_pos = Vector((base_x, base_y, base_z + h_gf - 0.18)) + rot_mat @ Vector((w * 0.5 + overhang * 0.4, corb_y, 0))
        add_cube_mesh(bm_oak, corb_pos, (overhang + 0.15, 0.18, 0.36), rot_euler=rot_euler)

    front_2f_x = w_2f * 0.5
    th_beam = 0.14
    add_cube_mesh(bm_oak, c_2f + rot_mat @ Vector((front_2f_x, 0, -h_2f * 0.5 + th_beam * 0.5)), (th_beam, l, th_beam), rot_euler=rot_euler)
    add_cube_mesh(bm_oak, c_2f + rot_mat @ Vector((front_2f_x, 0,  h_2f * 0.5 - th_beam * 0.5)), (th_beam, l, th_beam), rot_euler=rot_euler)
    n_studs = 7
    for s in range(n_studs):
        u = s / (n_studs - 1)
        sy = -l * 0.5 + u * l
        add_cube_mesh(bm_oak, c_2f + rot_mat @ Vector((front_2f_x, sy, 0)), (th_beam, th_beam, h_2f), rot_euler=rot_euler)
    cross_y_centers = [-l * 0.35, -l * 0.12, l * 0.12, l * 0.35]
    for cy_center in cross_y_centers:
        cross_pos = c_2f + rot_mat @ Vector((front_2f_x, cy_center, -h_2f * 0.15))
        add_cube_mesh(bm_oak, cross_pos, (th_beam * 0.8, 0.12, h_2f * 0.65), rot_euler=(math.radians(35), 0, rot_z))
        add_cube_mesh(bm_oak, cross_pos, (th_beam * 0.8, 0.12, h_2f * 0.65), rot_euler=(math.radians(-35), 0, rot_z))

    win_2f_1 = c_2f + rot_mat @ Vector((front_2f_x + 0.02, -1.2, 0.1))
    win_2f_2 = c_2f + rot_mat @ Vector((front_2f_x + 0.02,  1.2, 0.1))
    build_window_unit(bm_oak, bm_glass, bm_boxes, bm_blooms,
                      win_2f_1, 1.2, 1.4, rot_z=rot_z, has_shutters=False, has_flowerbox=True)
    build_window_unit(bm_oak, bm_glass, bm_boxes, bm_blooms,
                      win_2f_2, 1.2, 1.4, rot_z=rot_z, has_shutters=False, has_flowerbox=True)

    roof_z = base_z + h_gf + h_2f
    roof_center = (base_x + rot_mat.to_translation().x, base_y, roof_z)
    build_terracotta_roof_mesh(bm_roof, roof_center, w_2f, l, pitch_deg=48.0, overhang=0.45, rot_z=rot_z)

    chimney_pos = (base_x - 1.2, base_y - 1.2, roof_z + 1.8)
    build_masonry_chimney(bm_stone, chimney_pos, 0.85, 0.75, 2.2, num_pots=2)

    mesh_from_bmesh("Boulangerie_Stone", bm_stone, mat_ashlar, col_architecture)
    mesh_from_bmesh("Boulangerie_Plaster", bm_plaster, mat_slaked_plaster, col_architecture)
    mesh_from_bmesh("Boulangerie_OakTimbers", bm_oak, mat_colombage_oak, col_architecture)
    mesh_from_bmesh("Boulangerie_Roof", bm_roof, mat_terracotta_tiles, col_architecture)
    mesh_from_bmesh("Boulangerie_Glass", bm_glass, mat_window_glass, col_architecture)
    mesh_from_bmesh("Boulangerie_Boxes", bm_boxes, mat_wood_warm, col_architecture)
    mesh_from_bmesh("Boulangerie_Blooms", bm_blooms, mat_geranium_pink, col_architecture)
    mesh_from_bmesh("Boulangerie_SignsAndBread", bm_sign, mat_bread_baked, col_architecture)
    mesh_from_bmesh("Boulangerie_InteriorGlow", bm_interior, mat_bakery_glow, col_architecture)

def build_cafe_building():
    """Builds Building 2: 'Café de l'Estival' (Left Midground)."""
    bm_walls = bmesh.new()
    bm_oak = bmesh.new()
    bm_roof = bmesh.new()
    bm_glass = bmesh.new()
    bm_boxes = bmesh.new()
    bm_blooms = bmesh.new()
    bm_sign = bmesh.new()
    bm_iron = bmesh.new()

    base_x = -4.8
    base_y = 5.2
    base_z = get_ground_z(base_x, base_y)
    rot_z = math.radians(12.0)
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    rot_euler = (0, 0, rot_z)

    w = 3.6
    l = 5.2
    h = 5.2

    body_pos = Vector((base_x, base_y, base_z + h * 0.5))
    add_cube_mesh(bm_walls, body_pos, (w, l, h), rot_euler=rot_euler)

    win_cafe_w = 1.9
    win_cafe_h = 1.6
    win_pos = Vector((base_x, base_y, base_z + 1.65)) + rot_mat @ Vector((w * 0.5 + 0.04, 0.6, 0))
    build_window_unit(bm_oak, bm_glass, bm_boxes, bm_blooms,
                      win_pos, win_cafe_w, win_cafe_h, rot_z=rot_z, has_shutters=False, has_flowerbox=True)

    sign_pos = Vector((base_x, base_y, base_z + 2.80)) + rot_mat @ Vector((w * 0.5 + 0.10, 0.6, 0))
    add_cube_mesh(bm_sign, sign_pos, (0.08, win_cafe_w + 0.5, 0.40), rot_euler=rot_euler)

    iron_bracket_pos = Vector((base_x, base_y, base_z + 2.75)) + rot_mat @ Vector((w * 0.5 + 0.35, 1.8, 0))
    add_cube_mesh(bm_iron, iron_bracket_pos, (0.7, 0.05, 0.05), rot_euler=rot_euler)
    add_cylinder_mesh(bm_sign, iron_bracket_pos - Vector((0, 0, 0.35)), 0.32, 0.05, segments=16, rot_euler=(0, math.radians(90), rot_z))

    door_pos = Vector((base_x, base_y, base_z + 1.2)) + rot_mat @ Vector((w * 0.5 + 0.04, -1.2, 0))
    add_cube_mesh(bm_oak, door_pos, (0.08, 0.95, 2.1), rot_euler=rot_euler)
    add_cube_mesh(bm_walls, door_pos + Vector((0, 0, 1.15)), (0.16, 1.25, 0.20), rot_euler=rot_euler)

    win_2f_pos = Vector((base_x, base_y, base_z + 4.0)) + rot_mat @ Vector((w * 0.5 + 0.04, 0.6, 0))
    build_window_unit(bm_oak, bm_glass, bm_boxes, bm_blooms,
                      win_2f_pos, 1.15, 1.35, rot_z=rot_z, has_shutters=False, has_flowerbox=True)

    roof_pos = (base_x, base_y, base_z + h)
    build_terracotta_roof_mesh(bm_roof, roof_pos, w, l, pitch_deg=44.0, overhang=0.40, rot_z=rot_z)

    chimney_pos = (base_x - 0.8, base_y + 0.8, base_z + h + 1.5)
    build_masonry_chimney(bm_walls, chimney_pos, 0.75, 0.65, 1.8, num_pots=2)

    mesh_from_bmesh("Cafe_Walls", bm_walls, mat_ochre_plaster, col_architecture)
    mesh_from_bmesh("Cafe_Oak", bm_oak, mat_colombage_oak, col_architecture)
    mesh_from_bmesh("Cafe_Roof", bm_roof, mat_terracotta_tiles, col_architecture)
    mesh_from_bmesh("Cafe_Glass", bm_glass, mat_window_glass, col_architecture)
    mesh_from_bmesh("Cafe_Boxes", bm_boxes, mat_wood_warm, col_architecture)
    mesh_from_bmesh("Cafe_Blooms", bm_blooms, mat_flower_yellow, col_architecture)
    mesh_from_bmesh("Cafe_Sign", bm_sign, mat_sign_cafe, col_architecture)
    mesh_from_bmesh("Cafe_Iron", bm_iron, mat_wrought_iron, col_architecture)

def build_left_midground_cottages():
    bm_stone = bmesh.new()
    bm_roof = bmesh.new()
    bm_oak = bmesh.new()
    bm_glass = bmesh.new()
    bm_boxes = bmesh.new()
    bm_blooms = bmesh.new()

    base_x = -4.2
    base_y = 11.5
    base_z = get_ground_z(base_x, base_y)
    rot_z = math.radians(8.0)
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    rot_euler = (0, 0, rot_z)

    w = 3.6
    l = 4.8
    h = 4.8

    body_pos = Vector((base_x, base_y, base_z + h * 0.5))
    add_cube_mesh(bm_stone, body_pos, (w, l, h), rot_euler=rot_euler)

    win_pos_1 = Vector((base_x, base_y, base_z + 1.5)) + rot_mat @ Vector((w * 0.5 + 0.04, 0.5, 0))
    build_window_unit(bm_oak, bm_glass, bm_boxes, bm_blooms,
                      win_pos_1, 1.0, 1.2, rot_z=rot_z, has_shutters=False, has_flowerbox=True)

    win_pos_2 = Vector((base_x, base_y, base_z + 3.4)) + rot_mat @ Vector((w * 0.5 + 0.04, 0.5, 0))
    build_window_unit(bm_oak, bm_glass, bm_boxes, bm_blooms,
                      win_pos_2, 1.0, 1.2, rot_z=rot_z, has_shutters=False, has_flowerbox=True)

    roof_pos = (base_x, base_y, base_z + h)
    build_terracotta_roof_mesh(bm_roof, roof_pos, w, l, pitch_deg=42.0, overhang=0.35, rot_z=rot_z)

    mesh_from_bmesh("Cottage_Left_Stone", bm_stone, mat_ashlar, col_architecture)
    mesh_from_bmesh("Cottage_Left_Roof", bm_roof, mat_terracotta_tiles, col_architecture)
    mesh_from_bmesh("Cottage_Left_Oak", bm_oak, mat_colombage_oak, col_architecture)
    mesh_from_bmesh("Cottage_Left_Glass", bm_glass, mat_window_glass, col_architecture)
    mesh_from_bmesh("Cottage_Left_Boxes", bm_boxes, mat_wood_warm, col_architecture)
    mesh_from_bmesh("Cottage_Left_Blooms", bm_blooms, mat_geranium_pink, col_architecture)

def build_east_cottages():
    """Builds Building 4: East Cottages ('Maison Bleue' / Village Cottages - Right Side)."""
    bm_stone = bmesh.new()
    bm_oak = bmesh.new()
    bm_shutters = bmesh.new()
    bm_roof = bmesh.new()
    bm_glass = bmesh.new()
    bm_boxes = bmesh.new()
    bm_blooms_red = bmesh.new()
    bm_blooms_purple = bmesh.new()
    bm_iron = bmesh.new()
    bm_lantern = bmesh.new()

    base_x = 5.5
    base_y = 1.0
    base_z = get_ground_z(base_x, base_y)
    rot_z = math.radians(-16.0) # Angled along east side of street
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    rot_euler = (0, 0, rot_z)

    w = 3.2 # depth back from street
    l = 9.5 # length along street facade
    h = 5.6

    body_pos = Vector((base_x, base_y, base_z + h * 0.5))
    add_cube_mesh(bm_stone, body_pos, (w, l, h), rot_euler=rot_euler)

    # Street facade is -X face (facing West / South-West towards street)
    # 1. Main Cottage Entrance Door
    door_pos = Vector((base_x, base_y, base_z + 1.25)) + rot_mat @ Vector((-w * 0.5 - 0.04, -1.8, 0))
    add_cube_mesh(bm_oak, door_pos, (0.08, 1.05, 2.2), rot_euler=rot_euler)
    add_cube_mesh(bm_stone, door_pos + Vector((0, 0, 1.15)), (0.22, 1.35, 0.22), rot_euler=rot_euler)
    add_cube_mesh(bm_stone, door_pos + rot_mat @ Vector((0, -0.58, 0)), (0.20, 0.18, 2.2), rot_euler=rot_euler)
    add_cube_mesh(bm_stone, door_pos + rot_mat @ Vector((0,  0.58, 0)), (0.20, 0.18, 2.2), rot_euler=rot_euler)

    # 2. Foot-hollowed Stone Steps (Stoop)
    n_stoop_steps = 3
    for s in range(n_stoop_steps):
        st_w = 0.45
        st_l = 1.6
        st_h = 0.18
        st_pos = Vector((base_x, base_y, base_z + (n_stoop_steps - 1 - s + 0.5) * st_h)) + rot_mat @ Vector((-w * 0.5 - (s + 0.5) * st_w, -1.8, 0))
        add_cube_mesh(bm_stone, st_pos, (st_w, st_l, st_h), rot_euler=rot_euler)

    # 3. Wrought-Iron Wall Carriage Lantern
    lant_pos = door_pos + rot_mat @ Vector((-0.18, 0.75, 1.1))
    add_cube_mesh(bm_iron, lant_pos, (0.25, 0.04, 0.04), rot_euler=rot_euler)
    add_cube_mesh(bm_iron, lant_pos + Vector((0, 0, -0.15)), (0.22, 0.22, 0.35), rot_euler=rot_euler)
    add_cube_mesh(bm_lantern, lant_pos + Vector((0, 0, -0.15)), (0.16, 0.16, 0.28), rot_euler=rot_euler)

    # 4. Large Terracotta Lavender Urn
    jar_pos = Vector((base_x, base_y, base_z + 0.35)) + rot_mat @ Vector((-w * 0.5 - 0.7, -3.2, 0))
    add_cylinder_mesh(bm_boxes, jar_pos, 0.28, 0.65, segments=12)
    add_cylinder_mesh(bm_boxes, jar_pos + Vector((0, 0, 0.35)), 0.32, 0.08, segments=12)
    for lv in range(24):
        lx = random.uniform(-0.20, 0.20)
        ly = random.uniform(-0.20, 0.20)
        lz = random.uniform(0.38, 0.75)
        add_cylinder_mesh(bm_blooms_purple, jar_pos + Vector((lx, ly, lz)), 0.025, 0.25, segments=6,
                          rot_euler=(random.uniform(-0.2, 0.2), random.uniform(-0.2, 0.2), random.uniform(0, 3.14)))

    # 5. Ground Floor Windows with Open Sage Shutters
    gf_win_1 = Vector((base_x, base_y, base_z + 1.55)) + rot_mat @ Vector((-w * 0.5 - 0.04, 1.2, 0))
    gf_win_2 = Vector((base_x, base_y, base_z + 1.45)) + rot_mat @ Vector((-w * 0.5 - 0.04, 3.4, 0))
    build_window_unit(bm_shutters, bm_glass, bm_boxes, bm_blooms_red,
                      gf_win_1, 1.15, 1.45, rot_z=rot_z + math.pi, has_shutters=True, has_flowerbox=True, shutter_open_angle=80.0)
    build_window_unit(bm_shutters, bm_glass, bm_boxes, bm_blooms_red,
                      gf_win_2, 1.15, 1.45, rot_z=rot_z + math.pi, has_shutters=True, has_flowerbox=True, shutter_open_angle=80.0)

    # 6. Second Floor Windows
    for f2_i, f2_y in enumerate([-1.8, 1.2, 3.4]):
        f2_win_pos = Vector((base_x, base_y, base_z + 4.2)) + rot_mat @ Vector((-w * 0.5 - 0.04, f2_y, 0))
        bloom_bm = bm_blooms_purple if f2_i == 1 else bm_blooms_red
        build_window_unit(bm_shutters, bm_glass, bm_boxes, bloom_bm,
                          f2_win_pos, 1.15, 1.45, rot_z=rot_z + math.pi, has_shutters=True, has_flowerbox=True, shutter_open_angle=80.0)

    # Roof
    roof_pos = (base_x, base_y, base_z + h)
    build_terracotta_roof_mesh(bm_roof, roof_pos, w, l, pitch_deg=44.0, overhang=0.40, rot_z=rot_z)

    # Chimneys
    chimney_1 = (base_x + 0.6, base_y - 2.0, base_z + h + 1.6)
    chimney_2 = (base_x + 0.6, base_y + 3.0, base_z + h + 1.6)
    build_masonry_chimney(bm_stone, chimney_1, 0.80, 0.70, 2.0, num_pots=2)
    build_masonry_chimney(bm_stone, chimney_2, 0.80, 0.70, 2.0, num_pots=2)

    mesh_from_bmesh("East_Cottage_Stone", bm_stone, mat_ashlar, col_architecture)
    mesh_from_bmesh("East_Cottage_Oak", bm_oak, mat_colombage_oak, col_architecture)
    mesh_from_bmesh("East_Cottage_Shutters", bm_shutters, mat_shutter_sage, col_architecture)
    mesh_from_bmesh("East_Cottage_Roof", bm_roof, mat_terracotta_tiles, col_architecture)
    mesh_from_bmesh("East_Cottage_Glass", bm_glass, mat_window_glass, col_architecture)
    mesh_from_bmesh("East_Cottage_Boxes", bm_boxes, mat_wood_warm, col_architecture)
    mesh_from_bmesh("East_Cottage_BloomsRed", bm_blooms_red, mat_geranium_pink, col_architecture)
    mesh_from_bmesh("East_Cottage_BloomsPurple", bm_blooms_purple, mat_lavender_purple, col_architecture)
    mesh_from_bmesh("East_Cottage_Iron", bm_iron, mat_wrought_iron, col_architecture)
    mesh_from_bmesh("East_Cottage_LanternGlow", bm_lantern, mat_lantern_glow, col_architecture)

def build_chapel_building():
    """Builds Building 5: Hilltop Romanesque Chapel (Visual Climax / Apex)."""
    bm_stone = bmesh.new()
    bm_roof = bmesh.new()
    bm_bell = bmesh.new()
    bm_cross = bmesh.new()

    base_x = 4.5
    base_y = 20.5
    base_z = get_ground_z(base_x, base_y)
    rot_z = math.radians(-15.0)
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')
    rot_euler = (0, 0, rot_z)

    nave_w = 3.8
    nave_l = 7.2
    nave_h = 4.6
    nave_pos = Vector((base_x, base_y, base_z + nave_h * 0.5))
    add_cube_mesh(bm_stone, nave_pos, (nave_w, nave_l, nave_h), rot_euler=rot_euler)

    n_buttresses = 4
    for b in range(n_buttresses):
        u = b / (n_buttresses - 1)
        by = -nave_l * 0.5 + 0.6 + u * (nave_l - 1.2)
        b_pos_l = nave_pos + rot_mat @ Vector((-nave_w * 0.5 - 0.22, by, 0))
        b_pos_r = nave_pos + rot_mat @ Vector(( nave_w * 0.5 + 0.22, by, 0))
        add_cube_mesh(bm_stone, b_pos_l, (0.42, 0.50, nave_h * 0.9), rot_euler=rot_euler)
        add_cube_mesh(bm_stone, b_pos_r, (0.42, 0.50, nave_h * 0.9), rot_euler=rot_euler)

    apse_pos = nave_pos + rot_mat @ Vector((0, nave_l * 0.5, -nave_h * 0.1))
    add_cylinder_mesh(bm_stone, apse_pos, nave_w * 0.42, nave_h * 0.8, segments=12)

    roof_pos = (base_x, base_y, base_z + nave_h)
    build_terracotta_roof_mesh(bm_roof, roof_pos, nave_w, nave_l, pitch_deg=46.0, overhang=0.35, rot_z=rot_z)

    # Square Belfry Tower
    tower_w = 2.2
    tower_l = 2.2
    tower_h = 8.8
    tower_pos = Vector((base_x, base_y, base_z + tower_h * 0.5)) + rot_mat @ Vector((0, -nave_l * 0.5 + tower_l * 0.4, 0))
    add_cube_mesh(bm_stone, tower_pos, (tower_w, tower_l, tower_h), rot_euler=rot_euler)

    # Belfry Window & Bell
    belfry_z = base_z + tower_h - 1.4
    bell_pos = Vector((tower_pos.x, tower_pos.y, belfry_z))
    add_cylinder_mesh(bm_bell, bell_pos, 0.30, 0.48, segments=12)
    add_cylinder_mesh(bm_bell, bell_pos + Vector((0, 0, 0.24)), 0.10, 0.12, segments=8)

    arch_pos_front = bell_pos + rot_mat @ Vector((0, -tower_l * 0.5 - 0.02, 0))
    add_cube_mesh(bm_stone, arch_pos_front, (0.80, 0.15, 1.25), rot_euler=rot_euler)

    # Octagonal Spire
    spire_h = 4.8
    spire_base_z = base_z + tower_h
    spire_pos = Vector((tower_pos.x, tower_pos.y, spire_base_z + spire_h * 0.5))
    
    spire_verts = []
    n_spire = 8
    spire_r = tower_w * 0.55
    spire_rot = rot_z + math.pi / 8.0
    for i in range(n_spire):
        ang = 2.0 * math.pi * i / n_spire + spire_rot
        sx = spire_pos.x + spire_r * math.cos(ang)
        sy = spire_pos.y + spire_r * math.sin(ang)
        spire_verts.append(bm_stone.verts.new((sx, sy, spire_base_z)))
    apex_vert = bm_stone.verts.new((spire_pos.x, spire_pos.y, spire_base_z + spire_h))
    for i in range(n_spire):
        i_next = (i + 1) % n_spire
        bm_stone.faces.new((spire_verts[i], spire_verts[i_next], apex_vert))

    # Copper Cross
    cross_apex_z = spire_base_z + spire_h + 0.65
    cross_pos = Vector((spire_pos.x, spire_pos.y, cross_apex_z))
    add_cube_mesh(bm_cross, cross_pos, (0.08, 0.08, 1.10), rot_euler=rot_euler)
    add_cube_mesh(bm_cross, cross_pos + Vector((0, 0, 0.18)), (0.75, 0.08, 0.08), rot_euler=rot_euler)

    # Perimeter Wall
    bm_wall = bmesh.new()
    wall_radius = 7.5
    n_wall_pts = 16
    for i in range(n_wall_pts):
        ang = math.pi * 0.2 + (i / (n_wall_pts - 1)) * math.pi * 1.5
        wx = base_x + wall_radius * math.cos(ang)
        wy = base_y + wall_radius * math.sin(ang)
        wz = get_ground_z(wx, wy) + 0.38
        add_cube_mesh(bm_wall, (wx, wy, wz), (0.40, 1.0, 0.75), rot_euler=(0, 0, ang + math.pi*0.5))

    mesh_from_bmesh("Chapel_Stone", bm_stone, mat_chapel_stone, col_architecture)
    mesh_from_bmesh("Chapel_Roof", bm_roof, mat_terracotta_tiles, col_architecture)
    mesh_from_bmesh("Chapel_Bell", bm_bell, mat_bread_baked, col_architecture)
    mesh_from_bmesh("Chapel_Cross", bm_cross, mat_copper_verdigris, col_architecture)
    mesh_from_bmesh("Chapel_PerimeterWall", bm_wall, mat_curb_stone, col_architecture)

# -----------------------------------------------------------------------------
# 6. Hero Props & Characters
# -----------------------------------------------------------------------------

def build_vintage_bicycle():
    bm_frame = bmesh.new()
    bm_chrome = bmesh.new()
    bm_leather = bmesh.new()
    bm_basket = bmesh.new()
    bm_baguette = bmesh.new()

    base_x = -2.2
    base_y = 3.6
    base_z = get_ground_z(base_x, base_y)
    
    lean_euler = (math.radians(-10.0), math.radians(6.0), math.radians(16.0))
    rot_mat = Euler(lean_euler).to_matrix().to_4x4()
    center = Vector((base_x, base_y, base_z + 0.45))

    wheel_r = 0.34
    wheel_base = 1.05
    rear_hub = center + rot_mat @ Vector((0, -wheel_base * 0.5, 0))
    front_hub = center + rot_mat @ Vector((0,  wheel_base * 0.5, 0))

    add_cylinder_mesh(bm_chrome, rear_hub, wheel_r, 0.04, segments=16, rot_euler=(0, math.radians(90), math.radians(16.0)))
    add_cylinder_mesh(bm_chrome, front_hub, wheel_r, 0.04, segments=16, rot_euler=(0, math.radians(90), math.radians(16.0)))

    bb_pos = center + rot_mat @ Vector((0, -0.08, -0.12))
    saddle_pos = center + rot_mat @ Vector((0, -0.18, 0.42))
    head_tube_pos = center + rot_mat @ Vector((0, 0.38, 0.44))

    add_cylinder_mesh(bm_frame, (bb_pos + saddle_pos) * 0.5, 0.022, 0.55, segments=8)
    add_cylinder_mesh(bm_frame, (bb_pos + rear_hub) * 0.5, 0.018, 0.45, segments=8)
    add_cylinder_mesh(bm_frame, (saddle_pos + rear_hub) * 0.5, 0.018, 0.48, segments=8)
    add_cylinder_mesh(bm_frame, (bb_pos + head_tube_pos) * 0.5, 0.022, 0.65, segments=8)
    add_cylinder_mesh(bm_frame, (saddle_pos + head_tube_pos) * 0.5, 0.020, 0.58, segments=8)
    add_cylinder_mesh(bm_frame, (head_tube_pos + front_hub) * 0.5, 0.020, 0.48, segments=8)

    hb_pos = head_tube_pos + rot_mat @ Vector((0, 0.04, 0.12))
    add_cylinder_mesh(bm_chrome, hb_pos, 0.018, 0.48, segments=8, rot_euler=(math.radians(90), 0, math.radians(16.0)))

    add_cube_mesh(bm_leather, saddle_pos + rot_mat @ Vector((0, -0.04, 0.03)), (0.16, 0.24, 0.06), rot_euler=lean_euler)

    basket_pos = hb_pos + rot_mat @ Vector((0, 0.14, -0.06))
    add_cube_mesh(bm_basket, basket_pos, (0.30, 0.22, 0.20), rot_euler=lean_euler)

    add_cylinder_mesh(bm_baguette, basket_pos + rot_mat @ Vector((-0.05, 0.02, 0.14)), 0.035, 0.45, segments=8,
                      rot_euler=(math.radians(25), 0, math.radians(20)))
    for _ in range(6):
        b_fl_pos = basket_pos + rot_mat @ Vector((random.uniform(-0.1, 0.1), random.uniform(-0.06, 0.06), 0.12))
        add_sphere_mesh(bm_baguette, b_fl_pos, 0.04, seg_u=6, seg_v=4)

    mesh_from_bmesh("Bicycle_Frame", bm_frame, mat_bicycle_teal, col_props)
    mesh_from_bmesh("Bicycle_Chrome", bm_chrome, mat_bicycle_chrome, col_props)
    mesh_from_bmesh("Bicycle_Leather", bm_leather, mat_colombage_oak, col_props)
    mesh_from_bmesh("Bicycle_Basket", bm_basket, mat_wood_warm, col_props)
    mesh_from_bmesh("Bicycle_Basket_Goods", bm_baguette, mat_bread_baked, col_props)

def build_sleeping_tabby_cat():
    """Builds the cute orange mackerel tabby cat basking on the sunny stone step."""
    bm = bmesh.new()

    base_x = 2.4
    base_y = -0.8
    base_z = get_ground_z(base_x, base_y) + 0.36
    pos = Vector((base_x, base_y, base_z))

    add_sphere_mesh(bm, pos, 0.14, seg_u=10, seg_v=8)
    add_sphere_mesh(bm, pos + Vector((0.08, -0.04, 0.02)), 0.12, seg_u=8, seg_v=6)

    head_pos = pos + Vector((-0.10, 0.06, 0.05))
    add_sphere_mesh(bm, head_pos, 0.09, seg_u=8, seg_v=6)

    add_cylinder_mesh(bm, head_pos + Vector((-0.04,  0.05, 0.08)), 0.03, 0.06, segments=4)
    add_cylinder_mesh(bm, head_pos + Vector(( 0.04,  0.05, 0.08)), 0.03, 0.06, segments=4)

    for t in range(6):
        u = t / 5.0
        ang = math.pi * 0.4 + u * math.pi * 1.1
        tx = pos.x + 0.16 * math.cos(ang)
        ty = pos.y + 0.14 * math.sin(ang)
        add_sphere_mesh(bm, (tx, ty, pos.z - 0.04 + u * 0.03), 0.032, seg_u=6, seg_v=4)

    mesh_from_bmesh("Sleeping_Tabby_Cat", bm, mat_cat_tabby, col_props, smooth=True)

def build_sidewalk_chalkboard():
    bm_wood = bmesh.new()
    bm_board = bmesh.new()

    base_x = -1.4
    base_y = 5.2
    base_z = get_ground_z(base_x, base_y)
    pos = Vector((base_x, base_y, base_z + 0.45))
    rot_z = math.radians(22.0)
    rot_mat = Matrix.Rotation(rot_z, 4, 'Z')

    leg_w = 0.55
    leg_h = 0.90
    leg_d = 0.04
    angle_incline = math.radians(16.0)

    front_pos = pos + rot_mat @ Vector((0, -0.12, 0))
    add_cube_mesh(bm_wood, front_pos, (leg_w, leg_d, leg_h), rot_euler=(angle_incline, 0, rot_z))
    add_cube_mesh(bm_board, front_pos + rot_mat @ Vector((0, -0.015, 0.02)), (leg_w - 0.08, 0.02, leg_h - 0.16), rot_euler=(angle_incline, 0, rot_z))

    back_pos = pos + rot_mat @ Vector((0, 0.12, 0))
    add_cube_mesh(bm_wood, back_pos, (leg_w, leg_d, leg_h), rot_euler=(-angle_incline, 0, rot_z))

    mesh_from_bmesh("Chalkboard_Wood", bm_wood, mat_wood_warm, col_props)
    mesh_from_bmesh("Chalkboard_Black", bm_board, mat_chalkboard_black, col_props)

def build_villager_woman():
    """Builds the stylized village woman walking up the street carrying a wicker basket."""
    bm_body = bmesh.new()
    bm_skirt = bmesh.new()
    bm_basket = bmesh.new()
    bm_hair = bmesh.new()

    base_x = 0.8
    base_y = 6.5
    base_z = get_ground_z(base_x, base_y)
    pos = Vector((base_x, base_y, base_z))

    add_cube_mesh(bm_skirt, pos + Vector((-0.08, 0.05, 0.06)), (0.09, 0.18, 0.08))
    add_cube_mesh(bm_skirt, pos + Vector(( 0.08, -0.05, 0.06)), (0.09, 0.18, 0.08))

    skirt_center = pos + Vector((0, 0, 0.52))
    add_cylinder_mesh(bm_skirt, skirt_center, 0.28, 0.72, segments=12)

    apron_pos = skirt_center + Vector((0, -0.16, -0.02))
    add_cube_mesh(bm_body, apron_pos, (0.24, 0.04, 0.58))

    torso_pos = pos + Vector((0, 0, 1.05))
    add_cylinder_mesh(bm_body, torso_pos, 0.20, 0.42, segments=10)

    arm_l_pos = pos + Vector((-0.24, 0, 0.98))
    arm_r_pos = pos + Vector(( 0.24, 0.08, 0.92))
    add_cylinder_mesh(bm_body, arm_l_pos, 0.06, 0.38, segments=6)
    add_cylinder_mesh(bm_body, arm_r_pos, 0.06, 0.38, segments=6, rot_euler=(math.radians(30), 0, 0))

    basket_pos = pos + Vector((0.32, 0.12, 0.78))
    add_cylinder_mesh(bm_basket, basket_pos, 0.18, 0.24, segments=10)

    neck_pos = pos + Vector((0, 0, 1.30))
    head_pos = pos + Vector((0, 0, 1.45))
    add_cylinder_mesh(bm_body, neck_pos, 0.07, 0.12, segments=8)
    add_sphere_mesh(bm_body, head_pos, 0.12, seg_u=10, seg_v=8)

    scarf_pos = head_pos + Vector((0, -0.02, 0.04))
    add_sphere_mesh(bm_hair, scarf_pos, 0.13, seg_u=10, seg_v=8)

    mesh_from_bmesh("Villager_SkinAndBlouse", bm_body, mat_villager_blouse, col_characters, smooth=True)
    mesh_from_bmesh("Villager_Skirt", bm_skirt, mat_villager_skirt, col_characters, smooth=True)
    mesh_from_bmesh("Villager_Basket", bm_basket, mat_wood_warm, col_characters)
    mesh_from_bmesh("Villager_Hair", bm_hair, mat_villager_hair, col_characters, smooth=True)

# -----------------------------------------------------------------------------
# 7. Botanical Ecosystem & Flora
# -----------------------------------------------------------------------------

def build_climbing_wisteria_and_ivy():
    bm_ivy = bmesh.new()
    bm_wisteria = bmesh.new()

    cafe_ivy_pts = [
        (-2.6, 4.4, 1.2), (-2.5, 4.6, 1.8), (-2.55, 5.0, 2.4),
        (-2.6, 5.4, 2.8), (-2.65, 6.0, 2.2), (-2.6, 6.2, 1.4),
        (-2.5, 4.8, 3.4), (-2.55, 5.6, 3.8)
    ]
    for pt in cafe_ivy_pts:
        z_adj = get_ground_z(pt[0], pt[1]) + pt[2]
        add_sphere_mesh(bm_ivy, (pt[0], pt[1], z_adj), random.uniform(0.35, 0.60), seg_u=8, seg_v=6)

    east_wist_pts = [
        (3.4, -0.8, 1.2), (3.3, -0.4, 2.0), (3.25, 0.0, 2.8),
        (3.2, 0.6, 3.4), (3.15, 1.4, 3.6), (3.2, 2.2, 3.2),
        (3.3, 2.8, 2.2), (3.4, 3.4, 1.6), (3.2, 1.0, 4.2),
        (3.15, 2.0, 4.4), (3.25, 3.2, 4.0)
    ]
    for pt in east_wist_pts:
        z_adj = get_ground_z(3.6, pt[1]) + pt[2]
        add_sphere_mesh(bm_ivy, (pt[0], pt[1], z_adj), random.uniform(0.40, 0.65), seg_u=8, seg_v=6)
        if random.random() < 0.7:
            for w_rac in range(3):
                w_pos = (pt[0] - 0.15 + random.uniform(-0.1, 0.1),
                         pt[1] + random.uniform(-0.15, 0.15),
                         z_adj - 0.25 - w_rac * 0.18)
                add_cylinder_mesh(bm_wisteria, w_pos, 0.06 - w_rac * 0.015, 0.22, segments=6)

    boul_ivy_pts = [
        (-3.4, -1.8, 0.4), (-3.2, -1.2, 0.8), (-3.3, -0.8, 1.4),
        (-4.4, -3.2, 1.2), (-4.6, -2.6, 2.0)
    ]
    for pt in boul_ivy_pts:
        z_adj = get_ground_z(pt[0], pt[1]) + pt[2]
        add_sphere_mesh(bm_ivy, (pt[0], pt[1], z_adj), random.uniform(0.30, 0.50), seg_u=8, seg_v=6)

    mesh_from_bmesh("Climbing_Ivy_Foliage", bm_ivy, mat_foliage_ivy, col_vegetation, smooth=True)
    mesh_from_bmesh("Climbing_Wisteria_Blooms", bm_wisteria, mat_wisteria_flower, col_vegetation, smooth=True)

def build_wildflower_apron():
    """Builds dense foreground meadow wildflowers: poppies, daisies, buttercups, clovers, grass."""
    bm_poppy = bmesh.new()
    bm_poppy_c = bmesh.new()
    bm_daisy = bmesh.new()
    bm_daisy_c = bmesh.new()
    bm_buttercup = bmesh.new()
    bm_clover = bmesh.new()
    bm_grass = bmesh.new()

    n_samples = 450
    for s in range(n_samples):
        if s < 250:
            x = random.uniform(-5.0, 5.0)
            y = random.uniform(-8.5, -5.5)
        else:
            y = random.uniform(-5.5, 18.0)
            cx = road_center_x(y)
            side = -1.0 if random.random() < 0.5 else 1.0
            x = cx + side * random.uniform(2.5, 4.8)

        z = get_ground_z(x, y)

        for _ in range(3):
            gx = x + random.uniform(-0.15, 0.15)
            gy = y + random.uniform(-0.15, 0.15)
            gh = random.uniform(0.25, 0.55)
            add_cylinder_mesh(bm_grass, (gx, gy, z + gh * 0.5), 0.012, gh, segments=4,
                              rot_euler=(random.uniform(-0.25, 0.25), random.uniform(-0.25, 0.25), random.uniform(0, 3.14)))

        flower_type = random.random()
        if flower_type < 0.32:
            pz = z + random.uniform(0.22, 0.48)
            add_sphere_mesh(bm_poppy, (x, y, pz), random.uniform(0.065, 0.095), seg_u=8, seg_v=6)
            add_sphere_mesh(bm_poppy_c, (x, y, pz + 0.02), 0.025, seg_u=6, seg_v=4)
        elif flower_type < 0.60:
            dz = z + random.uniform(0.18, 0.42)
            add_cylinder_mesh(bm_daisy, (x, y, dz), random.uniform(0.055, 0.080), 0.015, segments=8)
            add_sphere_mesh(bm_daisy_c, (x, y, dz + 0.01), 0.025, seg_u=6, seg_v=4)
        elif flower_type < 0.82:
            bz = z + random.uniform(0.16, 0.38)
            add_sphere_mesh(bm_buttercup, (x, y, bz), random.uniform(0.045, 0.070), seg_u=6, seg_v=5)
        else:
            cz = z + random.uniform(0.14, 0.32)
            add_sphere_mesh(bm_clover, (x, y, cz), random.uniform(0.040, 0.065), seg_u=6, seg_v=5)

    mesh_from_bmesh("Wildflowers_Poppies", bm_poppy, mat_poppy_red, col_vegetation, smooth=True)
    mesh_from_bmesh("Wildflowers_PoppyCenters", bm_poppy_c, mat_poppy_center, col_vegetation)
    mesh_from_bmesh("Wildflowers_Daisies", bm_daisy, mat_daisy_white, col_vegetation)
    mesh_from_bmesh("Wildflowers_DaisyCenters", bm_daisy_c, mat_flower_yellow, col_vegetation)
    mesh_from_bmesh("Wildflowers_Buttercups", bm_buttercup, mat_flower_yellow, col_vegetation, smooth=True)
    mesh_from_bmesh("Wildflowers_Clovers", bm_clover, mat_lavender_purple, col_vegetation, smooth=True)
    mesh_from_bmesh("Wildflowers_GrassTufts", bm_grass, mat_grass_lush, col_vegetation)

def build_puffy_anime_trees():
    bm_broadleaf = bmesh.new()
    bm_pine = bmesh.new()
    bm_trunks = bmesh.new()

    tree_clusters = [
        (8.5, 24.0, 4.5, 'broadleaf'),
        (10.8, 26.0, 5.0, 'broadleaf'),
        (7.0, 28.0, 4.8, 'pine'),
        (9.5, 30.0, 5.5, 'pine'),
        (13.0, 22.0, 5.2, 'broadleaf'),
        (12.0, 28.0, 6.0, 'broadleaf'),
        (-7.5, 14.0, 4.0, 'broadleaf'),
        (-9.5, 18.0, 4.8, 'broadleaf'),
        (-8.0, 24.0, 5.2, 'pine'),
        (-11.0, 27.0, 5.8, 'broadleaf'),
        (-6.5, 30.0, 4.5, 'pine'),
        (-2.0, 32.0, 5.0, 'pine'),
        (1.0, 34.0, 5.5, 'broadleaf'),
        (3.0, 36.0, 6.0, 'pine'),
        (-4.0, 38.0, 6.5, 'broadleaf'),
    ]

    for tx, ty, tr, kind in tree_clusters:
        tz = get_ground_z(tx, ty)
        th = tr * 1.2
        add_cylinder_mesh(bm_trunks, (tx, ty, tz + th * 0.4), tr * 0.12, th * 0.8, segments=8)

        if kind == 'broadleaf':
            crown_center = Vector((tx, ty, tz + th * 0.85))
            add_sphere_mesh(bm_broadleaf, crown_center, tr * 0.85, seg_u=10, seg_v=8)
            for _ in range(6):
                sub_r = tr * random.uniform(0.45, 0.65)
                sub_offset = Vector((
                    random.uniform(-tr * 0.45, tr * 0.45),
                    random.uniform(-tr * 0.45, tr * 0.45),
                    random.uniform(-tr * 0.20, tr * 0.40)
                ))
                add_sphere_mesh(bm_broadleaf, crown_center + sub_offset, sub_r, seg_u=8, seg_v=6)
        else:
            n_tiers = 4
            for t in range(n_tiers):
                u = t / n_tiers
                cone_z = tz + th * 0.4 + u * (th * 0.8)
                cone_r = tr * (1.0 - u * 0.65) * 0.7
                cone_h = th * 0.35
                add_cylinder_mesh(bm_pine, (tx, ty, cone_z), cone_r, cone_h, segments=8)

    mesh_from_bmesh("Anime_Trees_Broadleaf", bm_broadleaf, mat_foliage_broadleaf, col_vegetation, smooth=True)
    mesh_from_bmesh("Anime_Trees_Pine", bm_pine, mat_pine_needles, col_vegetation, smooth=True)
    mesh_from_bmesh("Anime_Trees_Trunks", bm_trunks, mat_tree_trunk, col_vegetation)

# -----------------------------------------------------------------------------
# 8. Sky, Clouds, Mountains & Atmosphere
# -----------------------------------------------------------------------------

def build_sky_clouds_and_mountains():
    bm_mountains = bmesh.new()
    bm_clouds = bmesh.new()
    bm_swallows = bmesh.new()

    n_mountain_pts = 40
    m_radius = 55.0
    for i in range(n_mountain_pts):
        u = i / (n_mountain_pts - 1)
        ang = math.radians(-55.0 + u * 110.0)
        mx = m_radius * math.sin(ang)
        my = m_radius * math.cos(ang) + 5.0
        peak_z = 16.0 + 7.0 * math.sin(ang * 4.0 + 0.5) + 3.5 * math.cos(ang * 7.5)
        add_cylinder_mesh(bm_mountains, (mx, my, peak_z * 0.5), 8.5, peak_z, segments=8)

    cloud_clusters = [
        (-12.0, 36.0, 20.0, 7.5),
        (-5.0, 40.0, 24.0, 9.0),
        (2.0, 42.0, 26.0, 10.5),
        (14.0, 36.0, 22.0, 8.0),
        (20.0, 30.0, 19.0, 6.5)
    ]
    for cx, cy, cz, cr in cloud_clusters:
        c_center = Vector((cx, cy, cz))
        add_sphere_mesh(bm_clouds, c_center, cr, seg_u=12, seg_v=10)
        for _ in range(7):
            sub_r = cr * random.uniform(0.50, 0.75)
            sub_off = Vector((
                random.uniform(-cr * 0.6, cr * 0.6),
                random.uniform(-cr * 0.4, cr * 0.4),
                random.uniform(-cr * 0.3, cr * 0.5)
            ))
            add_sphere_mesh(bm_clouds, c_center + sub_off, sub_r, seg_u=10, seg_v=8)

    swallow_positions = [
        (-1.5, 12.0, 11.0, math.radians(25)),
        ( 1.8, 16.0, 13.0, math.radians(-15)),
        (-3.2, 18.0, 14.5, math.radians(35))
    ]
    for sx, sy, sz, s_rot in swallow_positions:
        s_pos = Vector((sx, sy, sz))
        add_cylinder_mesh(bm_swallows, s_pos, 0.04, 0.22, segments=6, rot_euler=(0, 0, s_rot))
        add_cube_mesh(bm_swallows, s_pos + Vector((0, 0, 0.02)), (0.42, 0.06, 0.015), rot_euler=(0, 0, s_rot))

    mesh_from_bmesh("Distant_Mountain_Ridge", bm_mountains, mat_distant_mountain, col_sky, smooth=True)
    mesh_from_bmesh("Anime_Cumulus_Clouds", bm_clouds, mat_anime_cloud, col_sky, smooth=True)
    mesh_from_bmesh("Barn_Swallows", bm_swallows, mat_wrought_iron, col_sky)

# -----------------------------------------------------------------------------
# 9. Lighting & Camera Staging
# -----------------------------------------------------------------------------

def setup_lighting():
    sun_data = bpy.data.lights.new(name="Key_Sun_Light", type='SUN')
    sun_data.energy = 3.2
    sun_data.color = (1.0, 0.94, 0.82)
    sun_data.angle = math.radians(3.5)

    sun_obj = bpy.data.objects.new("Key_Sun_Light", sun_data)
    col_lighting.objects.link(sun_obj)
    sun_obj.location = (10.0, -15.0, 25.0)
    sun_obj.rotation_euler = (math.radians(52.0), math.radians(10.0), math.radians(-135.0))

    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("World_Anime_Sky")
        bpy.context.scene.world = world

    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()

    w_out = wnodes.new(type='ShaderNodeOutputWorld')
    w_out.location = (400, 0)

    w_bg = wnodes.new(type='ShaderNodeBackground')
    w_bg.location = (100, 0)
    w_bg.inputs['Color'].default_value = (0.35, 0.65, 0.95, 1.0)
    w_bg.inputs['Strength'].default_value = 0.85
    wlinks.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

    bake_light_data = bpy.data.lights.new(name="Bakery_Interior_Glow_Light", type='POINT')
    bake_light_data.energy = 50.0
    bake_light_data.color = (1.0, 0.72, 0.35)
    bake_light_data.shadow_soft_size = 0.40

    bake_light_obj = bpy.data.objects.new("Bakery_Interior_Glow_Light", bake_light_data)
    col_lighting.objects.link(bake_light_obj)
    bake_light_obj.location = (-4.8, 0.1, 1.8)

    lant_light_data = bpy.data.lights.new(name="Lantern_Glow_Light", type='POINT')
    lant_light_data.energy = 25.0
    lant_light_data.color = (1.0, 0.78, 0.42)
    lant_light_data.shadow_soft_size = 0.30

    lant_light_obj = bpy.data.objects.new("Lantern_Glow_Light", lant_light_data)
    col_lighting.objects.link(lant_light_obj)
    lant_light_obj.location = (3.4, -0.8, 2.3)

    bounce_data = bpy.data.lights.new(name="Ground_Bounce_Fill", type='SUN')
    bounce_data.energy = 0.45
    bounce_data.color = (0.94, 0.88, 0.75)
    bounce_obj = bpy.data.objects.new("Ground_Bounce_Fill", bounce_data)
    col_lighting.objects.link(bounce_obj)
    bounce_obj.rotation_euler = (math.radians(-40), 0, math.radians(35))

def setup_camera():
    cam_data = bpy.data.cameras.new("Main_Cinematic_Camera")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0

    cam_obj = bpy.data.objects.new("Main_Cinematic_Camera", cam_data)
    col_lighting.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    # Wide village view station looking uphill
    cam_obj.location = (-0.15, -8.0, 1.75)
    
    target = Vector((0.40, 4.0, 2.70))
    direction = (target - cam_obj.location).normalized()
    rot_quat = direction.to_track_quat('-Z', 'Y')
    cam_obj.rotation_euler = rot_quat.to_euler()

    bpy.context.scene.view_settings.view_transform = 'AgX'
    bpy.context.scene.view_settings.look = 'AgX - High Contrast'

    return cam_obj

# -----------------------------------------------------------------------------
# 10. Main Assembly & Execution
# -----------------------------------------------------------------------------

def build_entire_scene():
    print("Building Le Val Fleuri European Alpine Village...")
    build_terrain_and_meadow()
    build_cobblestone_pavement()

    print("Constructing village architecture...")
    build_boulangerie_building()
    build_cafe_building()
    build_left_midground_cottages()
    build_east_cottages()
    build_chapel_building()

    print("Populating storytelling artifacts & characters...")
    build_vintage_bicycle()
    build_sleeping_tabby_cat()
    build_sidewalk_chalkboard()
    build_villager_woman()

    print("Distributing botanical ecosystem & flora...")
    build_climbing_wisteria_and_ivy()
    build_wildflower_apron()
    build_puffy_anime_trees()

    print("Building sky, clouds, mountains & swallows...")
    build_sky_clouds_and_mountains()

    print("Configuring lighting and camera...")
    setup_lighting()
    setup_camera()

    print("Exporting final scene to scene.blend...")
    st.export_blend("scene.blend")
    print("=" * 60)
    print("Le Val Fleuri environment successfully created and saved!")
    print("=" * 60)

if __name__ == "__main__":
    build_entire_scene()
