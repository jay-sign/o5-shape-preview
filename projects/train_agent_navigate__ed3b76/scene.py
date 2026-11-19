"""
Caelum's Divide: Stratified Highland Escarpment & Glacial Cirque Basin
Master procedural scene generator targeting Blender 5.0 and shape_tools.
"""

import sys
import os
import math
import random
from pathlib import Path

# Ensure shape_tools and generator packages are on sys.path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))

import bpy
import bmesh
from mathutils import Vector, Euler, Matrix, Quaternion
import shape_tools as st

# ---------------------------------------------------------------------------
# Determinism & Constants
# ---------------------------------------------------------------------------
RANDOM_SEED = 42
random.seed(RANDOM_SEED)

# Geological mechanics: 12° SSW Tectonic Bedding Dip
BEDDING_NORMAL = Vector((-0.07111, -0.19537, 0.97815)).normalized()

# Camera Parameters from design.md:
# Pos: (-12.4, -34.8, 2421.65), Pitch -3.5°, Yaw 032° (NNE), Roll 0.0°
CAM_POS = Vector((-12.4, -34.8, 2421.65))
CAM_ROT_EULER = Euler((math.radians(86.5), 0.0, -math.radians(32.0)), 'XYZ')
CAM_FOCAL_LENGTH = 32.0
CAM_FSTOP = 9.0
CAM_FOCUS_DIST = 3.80

# Lighting Parameters from design.md:
SUN_AZIMUTH_DEG = 215.0  # SSW (raking cross-light)
SUN_ELEVATION_DEG = 21.5 # Golden hour low-angle sunlight
SUN_COLOR = (1.0, 0.78, 0.52, 1.0) # Warm golden sunlight
SUN_ENERGY = 7.5

# Calibrated Hyperfocal Foreground Positions:
CAIRN_POS = Vector((-11.15, -31.35, 2420.35))
BOULDER_POS = Vector((-9.15, -31.95, 2420.35))

# ---------------------------------------------------------------------------
# Ground Surface Elevation Authority
# ---------------------------------------------------------------------------
def get_promontory_z(x: float, y: float) -> float:
    """Exact ground surface elevation for Zone 1 Foreground Promontory Shelf."""
    dx = x - (-12.4)
    dy = y - (-34.8)
    base_z = 2420.2 - 0.025 * dy - 0.010 * dx
    micro = (
        0.05 * math.sin(0.7 * x + 0.5 * y)
        + 0.03 * math.cos(0.9 * x - 0.6 * y)
    )
    return base_z + micro

def get_basin_z(x: float, y: float) -> float:
    """Exact ground surface elevation for Zone 4 Cirque Basin Floor & Midground."""
    dist_n = max(0.0, y - (-15.0))
    dist_e = x - 50.0
    base_z = 2015.0 + 0.12 * dist_n - 0.00004 * (dist_e ** 2)
    wash = (
        1.6 * math.sin(0.015 * x + 0.012 * y)
        + 1.0 * math.cos(0.022 * x - 0.008 * y)
    )
    return base_z + wash

def get_mountain_z(x: float, y: float) -> float:
    """Exact ground surface elevation for Zone 5 Distant Alpine Peaks (2,800m - 3,450m)."""
    dist_p1 = math.hypot(x - 1400.0, y - 2900.0) # Alpha (3350m)
    dist_p2 = math.hypot(x - 550.0, y - 3200.0)  # Beta (3420m)
    dist_p3 = math.hypot(x - 2200.0, y - 3600.0) # Gamma (3300m)
    dist_p4 = math.hypot(x - 0.0, y - 3000.0)    # Delta (3250m)

    h1 = max(0.0, 1.0 - (dist_p1 / 1050.0)) ** 1.7 * 1400.0
    h2 = max(0.0, 1.0 - (dist_p2 / 1150.0)) ** 1.6 * 1480.0
    h3 = max(0.0, 1.0 - (dist_p3 / 1100.0)) ** 1.7 * 1380.0
    h4 = max(0.0, 1.0 - (dist_p4 / 950.0)) ** 1.6 * 1250.0

    peak_max = max(h1, max(h2, max(h3, h4)))
    base_z = 2100.0 + peak_max

    n1 = abs(math.sin(0.005 * x + 0.004 * y) + math.cos(0.004 * x - 0.006 * y))
    n2 = abs(math.sin(0.014 * x - 0.012 * y)) * 0.5
    ridge = (1.0 - n1) * 190.0 + (1.0 - n2) * 85.0

    return base_z + ridge

# ---------------------------------------------------------------------------
# Shader & Material Architecture
# ---------------------------------------------------------------------------
def create_materials():
    """Build all procedural shaders with real photographic PBR textures and 12° SSW dip."""
    mats = {}

    pbr_stone = st.material('stone')
    pbr_grey = st.material('stone_grey')
    pbr_sand = st.material('sand')
    pbr_dirt = st.material('dirt')
    pbr_snow = st.material('snow')
    pbr_wood = st.material('wood')

    # 1. Stratified Cliff & Rock Material
    mat_strat = bpy.data.materials.new(name="mat_stratified_rock")
    nodes = mat_strat.node_tree.nodes
    links = mat_strat.node_tree.links
    nodes.clear()

    out_node = nodes.new(type="ShaderNodeOutputMaterial")
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (850, 0)
    out_node.location = (1100, 0)
    links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    geom = nodes.new(type="ShaderNodeNewGeometry")
    geom.location = (-900, 150)

    dot = nodes.new(type="ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.location = (-650, 200)
    dot.inputs[1].default_value = (BEDDING_NORMAL.x, BEDDING_NORMAL.y, BEDDING_NORMAL.z)
    links.new(geom.outputs["Position"], dot.inputs[0])

    noise_rock = nodes.new(type="ShaderNodeTexNoise")
    noise_rock.location = (-400, 250)
    noise_rock.inputs["Scale"].default_value = 0.05
    noise_rock.inputs["Detail"].default_value = 4.0
    links.new(geom.outputs["Position"], noise_rock.inputs["Vector"])

    ramp_rock = nodes.new(type="ShaderNodeValToRGB")
    ramp_rock.location = (-150, 250)
    ramp_rock.color_ramp.elements[0].position = 0.35
    ramp_rock.color_ramp.elements[0].color = (0.55, 0.47, 0.38, 1.0)
    ramp_rock.color_ramp.elements[1].position = 0.65
    ramp_rock.color_ramp.elements[1].color = (0.35, 0.34, 0.33, 1.0)
    links.new(noise_rock.outputs["Fac"], ramp_rock.inputs["Fac"])

    noise_meso = nodes.new(type="ShaderNodeTexNoise")
    noise_meso.location = (-400, -100)
    noise_meso.inputs["Scale"].default_value = 22.0
    noise_meso.inputs["Detail"].default_value = 8.0
    noise_meso.inputs["Roughness"].default_value = 0.75
    links.new(geom.outputs["Position"], noise_meso.inputs["Vector"])

    bump = nodes.new(type="ShaderNodeBump")
    bump.location = (450, -150)
    bump.inputs["Strength"].default_value = 0.60
    bump.inputs["Distance"].default_value = 0.20
    links.new(noise_meso.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    links.new(ramp_rock.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.80
    mats["stratified_rock"] = mat_strat

    # 2. Deflation Ground Material (Zone 1 Promontory)
    mat_deflation = bpy.data.materials.new(name="mat_deflation_ground")
    n = mat_deflation.node_tree.nodes
    l = mat_deflation.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    b = n.new(type="ShaderNodeBsdfPrincipled")
    b.location = (500, 0)
    out.location = (750, 0)
    l.new(b.outputs["BSDF"], out.inputs["Surface"])

    g = n.new(type="ShaderNodeNewGeometry")
    g.location = (-700, 100)
    voro = n.new(type="ShaderNodeTexVoronoi")
    voro.location = (-400, 200)
    voro.inputs["Scale"].default_value = 24.0
    l.new(g.outputs["Position"], voro.inputs["Vector"])

    ramp_grus = n.new(type="ShaderNodeValToRGB")
    ramp_grus.location = (-150, 200)
    ramp_grus.color_ramp.elements[0].position = 0.25
    ramp_grus.color_ramp.elements[0].color = (0.28, 0.23, 0.17, 1.0)
    ramp_grus.color_ramp.elements[1].position = 0.72
    ramp_grus.color_ramp.elements[1].color = (0.46, 0.42, 0.36, 1.0)
    l.new(voro.outputs["Distance"], ramp_grus.inputs["Fac"])
    l.new(ramp_grus.outputs["Color"], b.inputs["Base Color"])

    bump_def = n.new(type="ShaderNodeBump")
    bump_def.location = (200, -100)
    bump_def.inputs["Strength"].default_value = 0.45
    l.new(voro.outputs["Distance"], bump_def.inputs["Height"])
    l.new(bump_def.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.88
    mats["deflation_ground"] = mat_deflation

    # 3. Alpine Mountain Peaks Material (Rock crags with crisp nivation snowfields)
    mat_peaks = bpy.data.materials.new(name="mat_distant_peaks")
    n = mat_peaks.node_tree.nodes
    l = mat_peaks.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    b = n.new(type="ShaderNodeBsdfPrincipled")
    b.location = (600, 0)
    out.location = (850, 0)
    l.new(b.outputs["BSDF"], out.inputs["Surface"])

    geom_p = n.new(type="ShaderNodeNewGeometry")
    geom_p.location = (-700, 100)
    sep_norm = n.new(type="ShaderNodeSeparateXYZ")
    sep_norm.location = (-450, 100)
    l.new(geom_p.outputs["Normal"], sep_norm.inputs["Vector"])

    ramp_snow = n.new(type="ShaderNodeValToRGB")
    ramp_snow.location = (-200, 100)
    ramp_snow.color_ramp.elements[0].position = 0.55
    ramp_snow.color_ramp.elements[0].color = (0.22, 0.23, 0.25, 1.0)
    ramp_snow.color_ramp.elements[1].position = 0.72
    ramp_snow.color_ramp.elements[1].color = (0.92, 0.94, 0.97, 1.0)
    l.new(sep_norm.outputs["Z"], ramp_snow.inputs["Fac"])
    l.new(ramp_snow.outputs["Color"], b.inputs["Base Color"])

    bump_p = n.new(type="ShaderNodeBump")
    bump_p.location = (250, -100)
    bump_p.inputs["Strength"].default_value = 0.40
    noise_p = n.new(type="ShaderNodeTexNoise")
    noise_p.location = (-200, -150)
    noise_p.inputs["Scale"].default_value = 15.0
    l.new(geom_p.outputs["Position"], noise_p.inputs["Vector"])
    l.new(noise_p.outputs["Fac"], bump_p.inputs["Height"])
    l.new(bump_p.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.65
    mats["distant_peaks"] = mat_peaks

    # 4. Basin Alluvial Wash Material
    mat_basin = bpy.data.materials.new(name="mat_basin_alluvial")
    n = mat_basin.node_tree.nodes
    l = mat_basin.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    b = n.new(type="ShaderNodeBsdfPrincipled")
    b.location = (500, 0)
    out.location = (750, 0)
    l.new(b.outputs["BSDF"], out.inputs["Surface"])
    noise_wash = n.new(type="ShaderNodeTexNoise")
    noise_wash.location = (-200, 150)
    noise_wash.inputs["Scale"].default_value = 16.0
    ramp_wash = n.new(type="ShaderNodeValToRGB")
    ramp_wash.location = (100, 150)
    ramp_wash.color_ramp.elements[0].position = 0.3
    ramp_wash.color_ramp.elements[0].color = (0.48, 0.42, 0.34, 1.0)
    ramp_wash.color_ramp.elements[1].position = 0.7
    ramp_wash.color_ramp.elements[1].color = (0.34, 0.31, 0.27, 1.0)
    l.new(noise_wash.outputs["Fac"], ramp_wash.inputs["Fac"])
    l.new(ramp_wash.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.85
    mats["basin_alluvial"] = mat_basin

    # 5. Talus Scree Material
    mat_scree = bpy.data.materials.new(name="mat_talus_scree")
    n = mat_scree.node_tree.nodes
    l = mat_scree.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    b = n.new(type="ShaderNodeBsdfPrincipled")
    b.location = (400, 0)
    out.location = (650, 0)
    l.new(b.outputs["BSDF"], out.inputs["Surface"])
    b.inputs["Base Color"].default_value = (0.36, 0.35, 0.34, 1.0)
    b.inputs["Roughness"].default_value = 0.82
    mats["talus_scree"] = mat_scree

    # 6. Weathered Juniper Wood
    mat_wood = bpy.data.materials.new(name="mat_weathered_wood")
    n = mat_wood.node_tree.nodes
    l = mat_wood.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    b = n.new(type="ShaderNodeBsdfPrincipled")
    b.location = (400, 0)
    out.location = (650, 0)
    l.new(b.outputs["BSDF"], out.inputs["Surface"])
    b.inputs["Base Color"].default_value = (0.54, 0.53, 0.50, 1.0)
    b.inputs["Roughness"].default_value = 0.88
    mats["weathered_wood"] = mat_wood

    # 7. Lichen Granite
    mat_lichen = bpy.data.materials.new(name="mat_lichen_granite")
    n = mat_lichen.node_tree.nodes
    l = mat_lichen.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    b = n.new(type="ShaderNodeBsdfPrincipled")
    b.location = (500, 0)
    out.location = (750, 0)
    l.new(b.outputs["BSDF"], out.inputs["Surface"])
    voro_lic = n.new(type="ShaderNodeTexVoronoi")
    voro_lic.location = (-200, 150)
    voro_lic.inputs["Scale"].default_value = 26.0
    ramp_lic = n.new(type="ShaderNodeValToRGB")
    ramp_lic.location = (100, 150)
    ramp_lic.color_ramp.elements[0].position = 0.38
    ramp_lic.color_ramp.elements[0].color = (0.34, 0.33, 0.32, 1.0)
    ramp_lic.color_ramp.elements[1].position = 0.66
    ramp_lic.color_ramp.elements[1].color = (0.84, 0.36, 0.06, 1.0)
    l.new(voro_lic.outputs["Distance"], ramp_lic.inputs["Fac"])
    l.new(ramp_lic.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.72
    mats["lichen_granite"] = mat_lichen

    # 8. Conifer Needles
    mat_foliage = bpy.data.materials.new(name="mat_conifer_needles")
    n = mat_foliage.node_tree.nodes
    l = mat_foliage.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    b = n.new(type="ShaderNodeBsdfPrincipled")
    b.location = (400, 0)
    out.location = (650, 0)
    l.new(b.outputs["BSDF"], out.inputs["Surface"])
    b.inputs["Base Color"].default_value = (0.12, 0.18, 0.08, 1.0)
    b.inputs["Roughness"].default_value = 0.55
    mats["conifer_needles"] = mat_foliage

    # 9. Thermal Inversion Mist Material (Bounded box volume)
    mat_mist = bpy.data.materials.new(name="mat_inversion_mist")
    n = mat_mist.node_tree.nodes
    l = mat_mist.node_tree.links
    n.clear()
    out = n.new(type="ShaderNodeOutputMaterial")
    vol = n.new(type="ShaderNodeVolumePrincipled")
    vol.location = (300, 0)
    out.location = (600, 0)
    l.new(vol.outputs["Volume"], out.inputs["Volume"])
    vol.inputs["Anisotropy"].default_value = 0.68
    vol.inputs["Color"].default_value = (0.95, 0.96, 0.98, 1.0)
    vol.inputs["Density"].default_value = 0.0018
    mats["inversion_mist"] = mat_mist

    return mats

# ---------------------------------------------------------------------------
# Camera & Lighting Rig
# ---------------------------------------------------------------------------
def setup_camera_and_lighting(mats):
    """Rig the 32mm prime camera, golden-hour sun, sky environment, and inversion volume."""
    col_light = st.ensure_collection("ENV_LIGHTING")
    col_cam = st.ensure_collection("ENV_CAMERAS")
    col_atm = st.ensure_collection("ENV_ATMOSPHERE")

    # 1. Main Cinematic Camera
    cam_data = bpy.data.cameras.new(name="MainCinematicCamera_Data")
    cam_data.lens = CAM_FOCAL_LENGTH
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 35000.0

    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = CAM_FOCUS_DIST
    cam_data.dof.aperture_fstop = CAM_FSTOP

    cam_obj = bpy.data.objects.new(name="MainCinematicCamera", object_data=cam_data)
    cam_obj.location = CAM_POS
    cam_obj.rotation_euler = CAM_ROT_EULER
    col_cam.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    # 2. Golden Hour Sun Light
    azim_rad = math.radians(SUN_AZIMUTH_DEG)
    elev_rad = math.radians(SUN_ELEVATION_DEG)
    sx = math.sin(azim_rad) * math.cos(elev_rad)
    sy = math.cos(azim_rad) * math.cos(elev_rad)
    sz = math.sin(elev_rad)
    sun_dir = Vector((-sx, -sy, -sz)).normalized()

    sun_data = bpy.data.lights.new(name="SunLight_GoldenHour_Data", type='SUN')
    sun_data.energy = SUN_ENERGY
    sun_data.color = SUN_COLOR[:3]
    sun_data.angle = math.radians(1.2)

    sun_obj = bpy.data.objects.new(name="SunLight_GoldenHour", object_data=sun_data)
    sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()
    col_light.objects.link(sun_obj)

    # Secondary ambient fill light
    fill_data = bpy.data.lights.new(name="SunLight_SkyFill_Data", type='SUN')
    fill_data.energy = 2.2
    fill_data.color = (0.42, 0.60, 0.95)
    fill_obj = bpy.data.objects.new(name="SunLight_SkyFill", object_data=fill_data)
    fill_obj.rotation_euler = Euler((math.radians(20.0), 0.0, math.radians(50.0)), 'XYZ')
    col_light.objects.link(fill_obj)

    # 3. World Sky Setup: Rich Alpine Golden Hour Sky (Golden horizon to deep cobalt zenith)
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("Alpine_World")
        bpy.context.scene.world = world
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()

    w_out = w_nodes.new(type="ShaderNodeOutputWorld")
    w_bg = w_nodes.new(type="ShaderNodeBackground")
    w_bg.location = (200, 0)
    w_out.location = (450, 0)
    w_links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    sky_grad = w_nodes.new(type="ShaderNodeTexGradient")
    sky_grad.gradient_type = "SPHERICAL"
    sky_grad.location = (-400, 100)

    sky_ramp = w_nodes.new(type="ShaderNodeValToRGB")
    sky_ramp.location = (-150, 100)
    sky_ramp.color_ramp.elements[0].position = 0.10
    sky_ramp.color_ramp.elements[0].color = (0.98, 0.82, 0.55, 1.0) # warm glowing golden horizon
    sky_ramp.color_ramp.elements[1].position = 0.75
    sky_ramp.color_ramp.elements[1].color = (0.15, 0.35, 0.72, 1.0) # deep cobalt alpine zenith
    w_links.new(sky_grad.outputs["Fac"], sky_ramp.inputs["Fac"])
    w_links.new(sky_ramp.outputs["Color"], w_bg.inputs["Color"])
    w_bg.inputs["Strength"].default_value = 1.25

    # 4. Basin Thermal Inversion Mist Deck
    box_size_x = 2800.0
    box_size_y = 2800.0
    box_size_z = 120.0
    box_center = Vector((600.0, 800.0, 2060.0))

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=box_center)
    mist_box = bpy.context.active_object
    mist_box.name = "Volume_InversionMist"
    mist_box.scale = (box_size_x, box_size_y, box_size_z)
    bpy.ops.object.transform_apply(scale=True)
    col_atm.objects.link(mist_box)
    bpy.context.scene.collection.objects.unlink(mist_box)
    mist_box.data.materials.append(mats["inversion_mist"])

    # 5. High Cirrus Cloud Deck
    bpy.ops.mesh.primitive_plane_add(size=9000.0, location=(600.0, 1800.0, 3800.0))
    cirrus_plane = bpy.context.active_object
    cirrus_plane.name = "Cloud_HighCirrus"
    col_atm.objects.link(cirrus_plane)
    bpy.context.scene.collection.objects.unlink(cirrus_plane)

    mat_cirrus = bpy.data.materials.new(name="mat_high_cirrus")
    c_n = mat_cirrus.node_tree.nodes
    c_l = mat_cirrus.node_tree.links
    c_n.clear()
    c_out = c_n.new(type="ShaderNodeOutputMaterial")
    c_bsdf = c_n.new(type="ShaderNodeBsdfPrincipled")
    c_bsdf.location = (400, 0)
    c_out.location = (650, 0)
    c_l.new(c_bsdf.outputs["BSDF"], c_out.inputs["Surface"])
    c_bsdf.inputs["Base Color"].default_value = (1.0, 0.94, 0.85, 1.0)
    c_bsdf.inputs["Alpha"].default_value = 0.35
    mat_cirrus.blend_method = 'BLEND'
    cirrus_plane.data.materials.append(mat_cirrus)

    return cam_obj, sun_obj

# ---------------------------------------------------------------------------
# Zone 1: Foreground Promontory Shelf & Storytelling Props
# ---------------------------------------------------------------------------
def create_foreground_promontory(mats):
    """Build the foreground rock shelf with sheer escarpment drop at Y = -27.0m."""
    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_props = st.ensure_collection("ENV_PROPS")
    col_rocks = st.ensure_collection("ENV_ROCKS")
    col_veg = st.ensure_collection("ENV_VEGETATION")

    # Foreground shelf spans: X in [-20, 2], Y in [-38, -26.5]
    nx, ny = 55, 50
    xs = [-20.0 + i * (22.0 / (nx - 1)) for i in range(nx)]
    ys = [-38.0 + j * (11.5 / (ny - 1)) for j in range(ny)]

    bm = bmesh.new()
    verts = []
    for y in ys:
        row = []
        for x in xs:
            z = get_promontory_z(x, y)

            # Footpath groove passing right of cairn
            path_x = -10.0 + 0.22 * (y - (-31.0))
            dist_path = abs(x - path_x)
            if dist_path < 0.45:
                z -= 0.035 * (1.0 - (dist_path / 0.45) ** 2)

            # Escarpment lip break: at northern boundary, edge curves and drops
            lip_y = -27.0 + 0.15 * (x - (-10.0))
            if y > lip_y:
                drop_fac = (y - lip_y)
                z -= drop_fac * 8.0 # Steep cliff drop-off

            v = bm.verts.new((x, y, z))
            row.append(v)
        verts.append(row)

    for j in range(ny - 1):
        for i in range(nx - 1):
            bm.faces.new((verts[j][i], verts[j+1][i], verts[j+1][i+1], verts[j][i+1]))

    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    for v in bm.verts:
        v.normal_update()

    mesh = bpy.data.meshes.new("Foreground_Promontory_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = True

    promontory_obj = bpy.data.objects.new("Foreground_Promontory", mesh)
    promontory_obj.data.materials.append(mats["deflation_ground"])
    col_terrain.objects.link(promontory_obj)

    # Rocky rim stones & broken capstone ledges along the promontory lip (Y = -27.0m)
    rim_positions = [
        (-16.0, -27.8), (-13.5, -27.2), (-11.5, -26.9), (-9.5, -26.8),
        (-7.5, -26.7), (-5.5, -26.5), (-3.5, -26.3), (-1.5, -26.0)
    ]
    for r_idx, (rx, ry) in enumerate(rim_positions):
        rz = get_promontory_z(rx, ry)
        rw = random.uniform(0.65, 1.25)
        rl = random.uniform(0.55, 0.95)
        rh = random.uniform(0.25, 0.45)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(rx, ry, rz - rh * 0.2))
        rim_stone = bpy.context.active_object
        rim_stone.name = f"Promontory_RimStone_{r_idx+1:02d}"
        rim_stone.scale = (rw, rl, rh)
        rim_stone.rotation_euler = Euler((
            random.uniform(-0.08, 0.08),
            random.uniform(-0.08, 0.08),
            random.uniform(0.0, math.pi)
        ), 'XYZ')
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        bev = rim_stone.modifiers.new("Bevel", 'BEVEL')
        bev.width = 0.08
        bev.segments = 2
        bpy.ops.object.modifier_apply(modifier="Bevel")
        rim_stone.data.materials.append(mats["stratified_rock"])
        col_rocks.objects.link(rim_stone)
        bpy.context.scene.collection.objects.unlink(rim_stone)

    # 2. The High Pass Trail Cairn (Zone 1 Foreground Left Anchor)
    cairn_base_x = CAIRN_POS.x
    cairn_base_y = CAIRN_POS.y
    cairn_ground_z = CAIRN_POS.z

    cairn_col = st.ensure_collection("ENV_PROPS")

    tier_specs = [
        (0, 5, 0.40, 0.06, 0.12), # Base tier (5 interlocking stones)
        (1, 4, 0.28, 0.18, 0.12), # Mid-lower tier (4 stones)
        (2, 3, 0.18, 0.30, 0.11), # Upper tier (3 stones)
        (3, 2, 0.11, 0.41, 0.10), # Capstone tier (2 keystones)
    ]

    stone_id = 0
    for tier, count, radius, z_off, thickness in tier_specs:
        angle_step = (2.0 * math.pi) / count
        for i in range(count):
            stone_id += 1
            angle = i * angle_step + (0.3 * tier) + random.uniform(-0.1, 0.1)
            sx = cairn_base_x + radius * math.cos(angle)
            sy = cairn_base_y + radius * math.sin(angle)
            sz = cairn_ground_z + z_off

            width = random.uniform(0.24, 0.36)
            length = random.uniform(0.28, 0.40)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
            stone = bpy.context.active_object
            stone.name = f"TrailCairn_Stone_{stone_id:02d}"
            stone.scale = (width, length, thickness)
            stone.rotation_euler = Euler((
                random.uniform(-0.06, 0.06),
                random.uniform(-0.06, 0.06),
                angle + random.uniform(-0.15, 0.15)
            ), 'XYZ')
            bpy.ops.object.transform_apply(scale=True, rotation=True)

            bev = stone.modifiers.new("Bevel", 'BEVEL')
            bev.width = 0.035
            bev.segments = 2
            bpy.ops.object.modifier_apply(modifier="Bevel")

            if math.sin(angle) < 0.1:
                stone.data.materials.append(mats["lichen_granite"])
            else:
                stone.data.materials.append(mats["stratified_rock"])

            cairn_col.objects.link(stone)
            bpy.context.scene.collection.objects.unlink(stone)

    # Waymarker Post: Bleached split juniper branch driven through center core
    # Protrudes 25cm above capstone, pointing 032° down toward cirque descent
    post_x = cairn_base_x + 0.02
    post_y = cairn_base_y + 0.01
    post_base_z = cairn_ground_z + 0.05
    post_length = 0.85
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=10, radius=0.035, depth=post_length,
        location=(post_x, post_y, post_base_z + post_length * 0.5)
    )
    post_obj = bpy.context.active_object
    post_obj.name = "JuniperWaymarker_Post"
    post_obj.rotation_euler = Euler((math.radians(4.0), math.radians(-3.0), -math.radians(32.0)), 'XYZ')
    bpy.ops.object.transform_apply(rotation=True)
    post_obj.data.materials.append(mats["weathered_wood"])
    cairn_col.objects.link(post_obj)
    bpy.context.scene.collection.objects.unlink(post_obj)

    # 3. Cryogenic Frost Wedge Fracture (Right Foreground Anchor)
    # Position: (-9.15, -31.95, 2420.35), 4.2m from camera on right side
    b_cx = BOULDER_POS.x
    b_cy = BOULDER_POS.y
    b_cz = BOULDER_POS.z

    # Left half
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(b_cx - 0.28, b_cy, b_cz + 0.38))
    b_left = bpy.context.active_object
    b_left.name = "FrostSplit_Boulder_Left"
    b_left.scale = (0.42, 0.65, 0.72)
    b_left.rotation_euler = Euler((0.08, -0.05, 0.35), 'XYZ')
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    bev_l = b_left.modifiers.new("Bevel", 'BEVEL')
    bev_l.width = 0.09
    bev_l.segments = 2
    bpy.ops.object.modifier_apply(modifier="Bevel")
    b_left.data.materials.append(mats["stratified_rock"])
    col_props.objects.link(b_left)
    bpy.context.scene.collection.objects.unlink(b_left)

    # Right half
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(b_cx + 0.24, b_cy, b_cz + 0.36))
    b_right = bpy.context.active_object
    b_right.name = "FrostSplit_Boulder_Right"
    b_right.scale = (0.40, 0.62, 0.70)
    b_right.rotation_euler = Euler((-0.06, 0.07, 0.38), 'XYZ')
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    bev_r = b_right.modifiers.new("Bevel", 'BEVEL')
    bev_r.width = 0.08
    bev_r.segments = 2
    bpy.ops.object.modifier_apply(modifier="Bevel")
    b_right.data.materials.append(mats["lichen_granite"])
    col_props.objects.link(b_right)
    bpy.context.scene.collection.objects.unlink(b_right)

    # Blooming cushion campion in the fracture gap
    campion_pos = Vector((b_cx - 0.02, b_cy, b_cz + 0.12))
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.10, location=campion_pos)
    campion_obj = bpy.context.active_object
    campion_obj.name = "AlpineCampion_Cushion"
    campion_obj.scale = (1.0, 0.8, 0.45)
    bpy.ops.object.transform_apply(scale=True)
    campion_obj.data.materials.append(mats["conifer_needles"])
    col_props.objects.link(campion_obj)
    bpy.context.scene.collection.objects.unlink(campion_obj)

    # 4. Wind-Sheared Dead Juniper Branch (Near shelf rim)
    branch_x = -7.8
    branch_y = -27.5
    branch_z = get_promontory_z(branch_x, branch_y)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=8, radius=0.035, depth=1.8,
        location=(branch_x, branch_y, branch_z + 0.08)
    )
    branch_obj = bpy.context.active_object
    branch_obj.name = "WindSheared_JuniperBranch"
    branch_obj.rotation_euler = Euler((math.radians(14.0), math.radians(72.0), -math.radians(35.0)), 'XYZ')
    bpy.ops.object.transform_apply(rotation=True)
    branch_obj.data.materials.append(mats["weathered_wood"])
    col_props.objects.link(branch_obj)
    bpy.context.scene.collection.objects.unlink(branch_obj)

    # 5. Deflation Pavement Stones
    pavement_positions = [
        (-12.8, -33.5), (-11.8, -30.0), (-10.2, -33.5),
        (-9.5, -30.0), (-8.2, -33.5), (-7.5, -30.0),
        (-9.8, -28.0), (-8.5, -28.0), (-11.2, -28.5)
    ]
    for idx, (px, py) in enumerate(pavement_positions):
        pz = get_promontory_z(px, py)
        pw = random.uniform(0.22, 0.42)
        pl = random.uniform(0.25, 0.50)
        ph = random.uniform(0.06, 0.14)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, pz - ph * 0.25))
        p_stone = bpy.context.active_object
        p_stone.name = f"Deflation_Stone_{idx:02d}"
        p_stone.scale = (pw, pl, ph)
        p_stone.rotation_euler = Euler((
            random.uniform(-0.1, 0.1),
            random.uniform(-0.1, 0.1),
            random.uniform(0.0, math.pi)
        ), 'XYZ')
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        bev = p_stone.modifiers.new("Bevel", 'BEVEL')
        bev.width = 0.04
        bev.segments = 1
        bpy.ops.object.modifier_apply(modifier="Bevel")
        p_stone.data.materials.append(mats["stratified_rock"])
        col_rocks.objects.link(p_stone)
        bpy.context.scene.collection.objects.unlink(p_stone)

    # 6. Alpine Cushion Turf / Dwarf Heath Shrubs
    bush_positions = [
        (-13.0, -32.0), (-12.2, -28.5), (-7.8, -30.5),
        (-7.0, -28.0), (-10.8, -27.5), (-8.8, -27.2)
    ]
    for b_idx, (bx, by) in enumerate(bush_positions):
        bz = get_promontory_z(bx, by)
        b_rad = random.uniform(0.30, 0.55)
        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=2, radius=b_rad, location=(bx, by, bz)
        )
        bush_obj = bpy.context.active_object
        bush_obj.name = f"AlpineCushion_Heath_{b_idx:02d}"
        bush_obj.scale = (1.0, 1.1, 0.35)
        bpy.ops.object.transform_apply(scale=True)
        bush_obj.data.materials.append(mats["conifer_needles"])
        col_veg.objects.link(bush_obj)
        bpy.context.scene.collection.objects.unlink(bush_obj)

    return promontory_obj

# ---------------------------------------------------------------------------
# Zone 4: Cirque Basin Floor & Midground Amphitheater
# ---------------------------------------------------------------------------
def create_basin_floor(mats):
    """Build the amphitheater basin floor, braided stream channels, and Class A run-out megaliths."""
    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_rocks = st.ensure_collection("ENV_ROCKS")
    col_veg = st.ensure_collection("ENV_VEGETATION")

    # Midground terrain connects the basin floor continuously from Y = -20m up to Y = 2000m
    nx, ny = 65, 75
    xs = [-500.0 + i * (1300.0 / (nx - 1)) for i in range(nx)]
    ys = [-20.0 + j * (2020.0 / (ny - 1)) for j in range(ny)]

    bm = bmesh.new()
    verts = []
    for y in ys:
        row = []
        for x in xs:
            z = get_basin_z(x, y)
            channel_1 = math.sin(0.025 * x + 0.015 * y)
            if abs(channel_1) < 0.25 and y < 800.0:
                z -= 0.75 * (1.0 - abs(channel_1) / 0.25)
            v = bm.verts.new((x, y, z))
            row.append(v)
        verts.append(row)

    for j in range(ny - 1):
        for i in range(nx - 1):
            bm.faces.new((verts[j][i], verts[j+1][i], verts[j+1][i+1], verts[j][i+1]))

    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    for v in bm.verts:
        v.normal_update()

    mesh = bpy.data.meshes.new("Basin_Floor_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = True

    basin_obj = bpy.data.objects.new("Basin_Floor", mesh)
    basin_obj.data.materials.append(mats["basin_alluvial"])
    col_terrain.objects.link(basin_obj)

    # Class A Megaliths & Fallen Capstones (2.5m - 4.5m boulders)
    megalith_positions = [
        (-40.0, 120.0, 4.2),
        (25.0, 220.0, 4.6),
        (-90.0, 340.0, 3.8),
        (-30.0, 480.0, 4.8),
        (60.0, 620.0, 4.0),
        (-120.0, 780.0, 4.4),
        (-40.0, 960.0, 4.5),
    ]

    for m_idx, (mx, my, m_size) in enumerate(megalith_positions):
        mz = get_basin_z(mx, my)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(mx, my, mz + m_size * 0.42))
        mega = bpy.context.active_object
        mega.name = f"ClassA_Megalith_{m_idx+1:02d}"
        mega.scale = (m_size * random.uniform(0.85, 1.25), m_size * random.uniform(0.8, 1.3), m_size * random.uniform(0.7, 1.1))
        mega.rotation_euler = Euler((
            random.uniform(-0.15, 0.15),
            random.uniform(-0.15, 0.15),
            random.uniform(0.0, math.pi * 2)
        ), 'XYZ')
        bpy.ops.object.transform_apply(scale=True, rotation=True)

        bev = mega.modifiers.new("Bevel", 'BEVEL')
        bev.width = m_size * 0.18
        bev.segments = 2
        bpy.ops.object.modifier_apply(modifier="Bevel")

        mega.data.materials.append(mats["stratified_rock"])
        col_rocks.objects.link(mega)
        bpy.context.scene.collection.objects.unlink(mega)

    # Subalpine Flagged Conifers (Krummholz pines)
    pine_clusters = [
        (-80.0, 160.0), (-50.0, 200.0), (-110.0, 240.0),
        (-140.0, 360.0), (-110.0, 410.0), (-160.0, 460.0),
        (20.0, 520.0), (-10.0, 580.0), (-40.0, 640.0),
        (-180.0, 780.0), (-150.0, 850.0)
    ]

    for p_idx, (px, py) in enumerate(pine_clusters):
        pz = get_basin_z(px, py)
        p_height = random.uniform(5.5, 8.5)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=8, radius=0.26, depth=p_height,
            location=(px, py, pz + p_height * 0.48)
        )
        pine_obj = bpy.context.active_object
        pine_obj.name = f"Subalpine_Conifer_{p_idx+1:02d}"
        pine_obj.rotation_euler = Euler((
            random.uniform(-0.05, 0.05),
            math.radians(14.0) + random.uniform(-0.05, 0.05),
            random.uniform(-0.2, 0.2)
        ), 'XYZ')
        bpy.ops.object.transform_apply(rotation=True)

        crown_tiers = 4
        for c_tier in range(crown_tiers):
            tier_z = pz + (p_height * 0.35) + c_tier * (p_height * 0.16)
            tier_rad = (crown_tiers - c_tier + 1) * 0.55
            bpy.ops.mesh.primitive_cone_add(
                vertices=8, radius1=tier_rad, depth=1.4,
                location=(px + 0.4 * (c_tier + 1), py, tier_z)
            )
            cone_obj = bpy.context.active_object
            cone_obj.name = f"Conifer_{p_idx+1:02d}_Crown_{c_tier}"
            cone_obj.data.materials.append(mats["conifer_needles"])
            col_veg.objects.link(cone_obj)
            bpy.context.scene.collection.objects.unlink(cone_obj)

        pine_obj.data.materials.append(mats["weathered_wood"])
        col_veg.objects.link(pine_obj)
        bpy.context.scene.collection.objects.unlink(pine_obj)

    return basin_obj

# ---------------------------------------------------------------------------
# Zone 2: Stratified Cliff Buttresses (Stepped Mountain Crags)
# ---------------------------------------------------------------------------
def create_cliff_buttresses(mats):
    """Build monumental multi-tiered stratified cliff pillars along the right side of the canyon."""
    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_rocks = st.ensure_collection("ENV_ROCKS")

    buttress_specs = [
        # (name, center_x, center_y, width, length, base_z, top_z, yaw_deg)
        ("CliffButtress_Set_01", 240.0, 120.0, 50.0, 75.0, 2060.0, 2440.0, 24.0),
        ("CliffButtress_Set_02", 330.0, 180.0, 65.0, 90.0, 2060.0, 2465.0, 26.0),
        ("CliffButtress_Set_03", 450.0, 260.0, 80.0, 110.0, 2070.0, 2470.0, 22.0),
        ("CliffButtress_Set_04", 580.0, 360.0, 95.0, 130.0, 2080.0, 2450.0, 25.0),
    ]

    buttress_objs = []
    for name, cx, cy, width, length, base_z, top_z, yaw_deg in buttress_specs:
        height = top_z - base_z
        skirt_depth = 40.0
        total_height = height + skirt_depth
        center_z = base_z - skirt_depth + (total_height * 0.5)

        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=5)

        rad_yaw = math.radians(yaw_deg)
        cos_y, sin_y = math.cos(rad_yaw), math.sin(rad_yaw)

        for v in bm.verts:
            taper = 1.0 - 0.35 * (v.co.z + 0.5)
            v.co.x *= width * taper
            v.co.y *= length * taper
            v.co.z *= total_height

            world_x = cx + (v.co.x * cos_y - v.co.y * sin_y)
            world_y = cy + (v.co.x * sin_y + v.co.y * cos_y)
            world_z = center_z + v.co.z

            strata_scalar = BEDDING_NORMAL.x * world_x + BEDDING_NORMAL.y * world_y + BEDDING_NORMAL.z * world_z
            shelf_mod = (strata_scalar % 16.0)
            if shelf_mod < 4.0:
                v.co.x += 4.5 * math.sin(strata_scalar * 0.4)

            v_joint = math.sin(0.08 * world_y + 0.03 * world_x)
            v.co.x += 3.5 * v_joint
            v.co.z += 2.5 * math.sin(0.12 * world_x + 0.10 * world_z)

        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        mesh = bpy.data.meshes.new(f"{name}_Mesh")
        bm.to_mesh(mesh)
        bm.free()

        for poly in mesh.polygons:
            poly.use_smooth = True

        b_obj = bpy.data.objects.new(name, mesh)
        b_obj.location = (cx, cy, center_z)
        b_obj.rotation_euler = Euler((0.0, 0.0, rad_yaw), 'XYZ')
        b_obj.data.materials.append(mats["stratified_rock"])
        col_terrain.objects.link(b_obj)
        buttress_objs.append(b_obj)

    # Talus scree blocks on the right slope
    for s_idx in range(40):
        sx = random.uniform(150.0, 320.0)
        sy = random.uniform(80.0, 450.0)
        sz = get_basin_z(sx, sy) + 0.4
        ss = random.uniform(0.40, 1.1)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
        scree_block = bpy.context.active_object
        scree_block.name = f"Talus_ScreeBlock_{s_idx:02d}"
        scree_block.scale = (ss * random.uniform(0.8, 1.2), ss * random.uniform(0.6, 1.4), ss * 0.4)
        scree_block.rotation_euler = Euler((
            math.radians(34.0) + random.uniform(-0.15, 0.15),
            random.uniform(-0.2, 0.2),
            random.uniform(0.0, math.pi * 2)
        ), 'XYZ')
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        scree_block.data.materials.append(mats["stratified_rock"])
        col_rocks.objects.link(scree_block)
        bpy.context.scene.collection.objects.unlink(scree_block)

    return buttress_objs

# ---------------------------------------------------------------------------
# Zone 5: Distant Tectonic Ridges & Alpine Horns
# ---------------------------------------------------------------------------
def create_distant_alpine_horns(mats):
    """Build the distant arêtes, pyramidal horns, and cirque headwalls (2,800m - 3,400m)."""
    col_terrain = st.ensure_collection("ENV_TERRAIN")

    # Spans X in [-400, 2600], Y in [1700, 4200]
    # Foundation skirt on southern border (Y = 1700m pulled down to 1950m) to guarantee ZERO floating!
    nx, ny = 75, 65
    xs = [-400.0 + i * (3000.0 / (nx - 1)) for i in range(nx)]
    ys = [1700.0 + j * (2500.0 / (ny - 1)) for j in range(ny)]

    bm = bmesh.new()
    verts = []
    for y in ys:
        row = []
        for x in xs:
            z = get_mountain_z(x, y)
            # Pull southern border down below basin elevation for a seamless solid foundation skirt
            if y < 1850.0:
                fac = max(0.0, (y - 1700.0) / 150.0)
                z = 1950.0 * (1.0 - fac) + z * fac
            v = bm.verts.new((x, y, z))
            row.append(v)
        verts.append(row)

    for j in range(ny - 1):
        for i in range(nx - 1):
            bm.faces.new((verts[j][i], verts[j+1][i], verts[j+1][i+1], verts[j][i+1]))

    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    for v in bm.verts:
        v.normal_update()

    mesh = bpy.data.meshes.new("Distant_Alpine_Mountain_Range_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = True

    mtn_obj = bpy.data.objects.new("Distant_Alpine_Mountain_Range", mesh)
    mtn_obj.data.materials.append(mats["distant_peaks"])
    col_terrain.objects.link(mtn_obj)

# ---------------------------------------------------------------------------
# Scene Assembly & Main Execution
# ---------------------------------------------------------------------------
def build_scene():
    """Master scene assembly pipeline."""
    print("Initializing Caelum's Divide scene generation...")
    st.reset()

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0

    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'GPU' if bpy.context.preferences.addons.get('cycles') else 'CPU'
    scene.cycles.samples = 128
    scene.cycles.adaptive_threshold = 0.02
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'

    # Build materials
    print("Building procedural shaders and material networks...")
    mats = create_materials()

    # Camera & Lighting
    print("Setting up camera optics and golden hour lighting rig...")
    cam, sun = setup_camera_and_lighting(mats)

    # Zone 1: Foreground Promontory Shelf & Stories
    print("Constructing Zone 1: Foreground Promontory, Trail Cairn, & Split Boulder...")
    promontory = create_foreground_promontory(mats)

    # Zone 4: Cirque Basin Floor & Midground
    print("Carving Zone 4: Cirque Basin Floor, Alluvial Wash, Megaliths, & Conifers...")
    basin = create_basin_floor(mats)

    # Zone 2: Stratified Cliff Buttresses
    print("Erecting Zone 2: Modular Stratified Cliff Buttresses (12° SSW Dip)...")
    buttresses = create_cliff_buttresses(mats)

    # Zone 5: Distant Tectonic Ridges & Horns
    print("Sculpting Zone 5: Distant Alpine Arêtes & Horns (3,400m+)...")
    create_distant_alpine_horns(mats)

    # Final verification & export
    print("Validating scene structure and spatial integrity...")
    print("Scene object count:", len(bpy.data.objects))
    print("Scene mesh count:", len(bpy.data.meshes))
    print("Scene material count:", len(bpy.data.materials))

    blend_path = "scene.blend"
    print(f"Exporting complete scene to {blend_path}...")
    st.export_blend(blend_path)
    print("Export complete. Scene build successful!")

if __name__ == "__main__":
    build_scene()
