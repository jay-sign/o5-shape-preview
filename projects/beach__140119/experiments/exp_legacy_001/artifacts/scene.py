"""
Smuggler's Cove: The Fractured Karst & Tide
Master procedural 3D environment script targeting Blender 5.0.
Implements the full specification from design.md.
"""

import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler
import shape_tools as st

# -----------------------------------------------------------------------------
# 0. Deterministic Setup & Collections
# -----------------------------------------------------------------------------
random.seed(42)
st.reset()

def bmesh_create_torus(bm, major_r, minor_r, segs_u=12, segs_v=8, matrix=None):
    if matrix is None:
        matrix = Matrix.Identity(4)
    vert_rings = []
    for i in range(segs_u):
        u = (i / segs_u) * math.pi * 2
        cos_u, sin_u = math.cos(u), math.sin(u)
        ring = []
        for j in range(segs_v):
            v = (j / segs_v) * math.pi * 2
            x = (major_r + minor_r * math.cos(v)) * cos_u
            y = (major_r + minor_r * math.cos(v)) * sin_u
            z = minor_r * math.sin(v)
            pos = matrix @ Vector((x, y, z))
            ring.append(bm.verts.new(pos))
        vert_rings.append(ring)
    for i in range(segs_u):
        i_next = (i + 1) % segs_u
        for j in range(segs_v):
            j_next = (j + 1) % segs_v
            v1 = vert_rings[i][j]
            v2 = vert_rings[i_next][j]
            v3 = vert_rings[i_next][j_next]
            v4 = vert_rings[i][j_next]
            bm.faces.new((v1, v2, v3, v4))


col_terrain = st.ensure_collection("ENV_TERRAIN")
col_arch = st.ensure_collection("ENV_ARCHITECTURE")
col_ship = st.ensure_collection("ENV_SHIPWRECK")
col_veg = st.ensure_collection("ENV_VEGETATION")
col_props = st.ensure_collection("ENV_PROPS")
col_rocks = st.ensure_collection("ENV_ROCKS")
col_water = st.ensure_collection("ENV_WATER")
col_details = st.ensure_collection("ENV_DETAILS")
col_light = st.ensure_collection("ENV_LIGHTING")
col_atmo = st.ensure_collection("ENV_ATMOSPHERE")

# Scene render settings (AgX, Medium High Contrast, -0.35 EV)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 2048
scene.render.resolution_y = 857  # 2.39:1 Cinema Widescreen
scene.render.resolution_percentage = 100

if hasattr(scene, "view_settings"):
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
        scene.view_settings.exposure = -0.35
    except Exception:
        try:
            scene.view_settings.look = 'Medium High Contrast'
            scene.view_settings.exposure = -0.35
        except Exception:
            pass

# -----------------------------------------------------------------------------
# 1. Single-Source Ground Elevation Function
# -----------------------------------------------------------------------------
def get_terrain_z(x, y):
    """
    Unified ground elevation authority across the 250m x 250m domain.
    """
    # 1. Intertidal beach slope: gentle 1.5° slope dipping towards +Y (ocean)
    base_z = 0.80 - 0.026 * y
    
    # Backshore dry sand dunes (y < -12)
    if y < -12.0:
        dy = (-12.0 - y)
        dune_lift = (dy * 0.18) + 0.6 * math.sin(x * 0.12) + 0.4 * math.sin(y * 0.15)
        base_z += min(dune_lift, 4.5)
        
    # Micro sand ripples
    ripple = 0.018 * math.sin(x * 1.5 + y * 0.4) + 0.012 * math.cos(x * 0.8 - y * 1.2)
    base_z += ripple
    
    # 2. Left Headland Karst Limestone Cliffs (45m bluff)
    if x < -7.0:
        dist = -7.0 - x
        t = min(dist / 14.0, 1.0)
        smooth_t = t * t * (3.0 - 2.0 * t)
        cliff_height = smooth_t * 43.5
        strata = 0.8 * math.sin(cliff_height * 0.75) + 0.4 * math.sin(y * 0.35 + dist * 0.5)
        fluting = 0.5 * math.sin(y * 1.2) * (1.0 if dist > 4.0 else dist / 4.0)
        base_z += cliff_height + strata + fluting
        
    # 3. Right Headland (rising to 36m-40m for x > 11.0, y > 18.0)
    if x > 9.0 and y > 14.0:
        dist_r = (x - 9.0) * 0.7 + (y - 14.0) * 0.3
        t_r = min(dist_r / 15.0, 1.0)
        smooth_r = t_r * t_r * (3.0 - 2.0 * t_r)
        cliff_r = smooth_r * 38.0
        strata_r = 0.7 * math.sin(cliff_r * 0.7) + 0.5 * math.cos(x * 0.4 + y * 0.3)
        base_z += cliff_r + strata_r
        
    # 4. Elevated Wave-Cut Intertidal Bedrock Bench (Z ~ +0.45m to +1.4m)
    bench_dx = (x - 4.5) / 4.2
    bench_dy = (y - 0.0) / 5.5
    bench_dist_sq = bench_dx * bench_dx + bench_dy * bench_dy
    if bench_dist_sq < 1.0:
        bench_weight = math.exp(-bench_dist_sq * 2.2)
        bench_target = 1.35 + 0.08 * math.sin(x * 1.8) + 0.05 * math.cos(y * 1.6)
        base_z = base_z * (1.0 - bench_weight) + bench_target * bench_weight

    # 5. Foreground S-Curving Intertidal Drainage Runnel (8-14cm deep)
    runnel_pts = [
        (-1.2, -6.8), (-0.6, -5.5), (0.1, -4.2), (-0.3, -2.5),
        (-0.9, -0.5), (-1.5, 1.8), (-2.2, 4.5), (-3.0, 7.8),
        (-3.8, 12.0), (-4.2, 16.0), (-4.5, 22.0)
    ]
    min_d_runnel = 999.0
    for i in range(len(runnel_pts) - 1):
        p1 = runnel_pts[i]
        p2 = runnel_pts[i+1]
        vx, vy = p2[0] - p1[0], p2[1] - p1[1]
        seg_len_sq = vx * vx + vy * vy
        if seg_len_sq > 1e-6:
            u = max(0.0, min(1.0, ((x - p1[0]) * vx + (y - p1[1]) * vy) / seg_len_sq))
            proj_x = p1[0] + u * vx
            proj_y = p1[1] + u * vy
            d = math.hypot(x - proj_x, y - proj_y)
            if d < min_d_runnel:
                min_d_runnel = d
                
    runnel_width = 0.75
    if min_d_runnel < runnel_width:
        depth = 0.12 * (1.0 - (min_d_runnel / runnel_width) ** 2)
        base_z -= depth

    # 6. Foreground Mirror Pool Basin
    pool_dx = (x - 0.75) / 1.5
    pool_dy = (y + 3.6) / 1.8
    pool_d_sq = pool_dx * pool_dx + pool_dy * pool_dy
    if pool_d_sq < 1.0:
        pool_depth = 0.18 * (1.0 - pool_d_sq)
        base_z -= pool_depth

    return base_z

# -----------------------------------------------------------------------------
# 2. Advanced PBR Shader Materials
# -----------------------------------------------------------------------------
def create_shader_material(name):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    return mat, nodes, links

# 2.1 Stratified Sand Shader (Physics-Based Optical Index Matching & Glint)
def build_sand_material():
    mat, nodes, links = create_shader_material("Mat_Sand_Stratified")
    
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (250, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-800, 0)
    
    sep_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_xyz.location = (-600, 150)
    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    
    ramp_wet = nodes.new(type='ShaderNodeValToRGB')
    ramp_wet.location = (-350, 100)
    ramp_wet.color_ramp.elements[0].position = 0.1
    ramp_wet.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)  # Wet at low Z
    ramp_wet.color_ramp.elements[1].position = 1.8
    ramp_wet.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)  # Dry at high Z
    links.new(sep_xyz.outputs['Z'], ramp_wet.inputs['Factor'])
    
    # Diffuse Albedo Blend: Dry Sand RGB(0.76, 0.65, 0.48) vs Wet Sand RGB(0.32, 0.24, 0.16)
    mix_albedo = nodes.new(type='ShaderNodeMix')
    mix_albedo.data_type = 'RGBA'
    mix_albedo.location = (-50, 150)
    mix_albedo.inputs[6].default_value = (0.76, 0.65, 0.48, 1.0)  # Dry
    mix_albedo.inputs[7].default_value = (0.32, 0.24, 0.16, 1.0)  # Wet (-58% darkening)
    links.new(ramp_wet.outputs['Color'], mix_albedo.inputs[0])
    links.new(mix_albedo.outputs[2], bsdf.inputs['Base Color'])
    
    # Roughness: lerp(0.85, 0.038, W)
    map_rough = nodes.new(type='ShaderNodeMapRange')
    map_rough.location = (-50, -50)
    map_rough.inputs['From Min'].default_value = 0.0
    map_rough.inputs['From Max'].default_value = 1.0
    map_rough.inputs['To Min'].default_value = 0.85
    map_rough.inputs['To Max'].default_value = 0.038
    links.new(ramp_wet.outputs['Color'], map_rough.inputs['Value'])
    links.new(map_rough.outputs['Result'], bsdf.inputs['Roughness'])
    
    # Micro quartz sparkle bump
    voronoi_glint = nodes.new(type='ShaderNodeTexVoronoi')
    voronoi_glint.location = (-350, -300)
    voronoi_glint.inputs['Scale'].default_value = 450.0
    links.new(tex_coord.outputs['Object'], voronoi_glint.inputs['Vector'])
    
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (-50, -250)
    bump.inputs['Strength'].default_value = 0.045
    bump.inputs['Distance'].default_value = 0.01
    links.new(voronoi_glint.outputs['Distance'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    if 'Coat Weight' in bsdf.inputs:
        links.new(ramp_wet.outputs['Color'], bsdf.inputs['Coat Weight'])
        if 'Coat Roughness' in bsdf.inputs:
            bsdf.inputs['Coat Roughness'].default_value = 0.015
    elif 'Clearcoat' in bsdf.inputs:
        links.new(ramp_wet.outputs['Color'], bsdf.inputs['Clearcoat'])
        if 'Clearcoat Roughness' in bsdf.inputs:
            bsdf.inputs['Clearcoat Roughness'].default_value = 0.015
            
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.2 Triplanar Karst Limestone Shader
def build_karst_material():
    mat, nodes, links = create_shader_material("Mat_Karst_Limestone")
    
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (700, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (350, 0)
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-700, 0)
    
    sep_xyz = nodes.new(type='ShaderNodeSeparateXYZ')
    sep_xyz.location = (-500, 150)
    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    
    # Ecological band color ramp
    ramp_strata = nodes.new(type='ShaderNodeValToRGB')
    ramp_strata.location = (-250, 150)
    ramp_strata.color_ramp.elements.new(0.04)
    ramp_strata.color_ramp.elements.new(0.12)
    # Band 1: Algae slime (< 1.5m)
    ramp_strata.color_ramp.elements[0].position = 0.0
    ramp_strata.color_ramp.elements[0].color = (0.12, 0.16, 0.05, 1.0)
    # Band 2: Barnacle crust (1.5 - 3.2m)
    ramp_strata.color_ramp.elements[1].position = 0.06
    ramp_strata.color_ramp.elements[1].color = (0.68, 0.67, 0.62, 1.0)
    # Band 3: Black Verrucaria lichen (3.2 - 8.0m)
    ramp_strata.color_ramp.elements[2].position = 0.18
    ramp_strata.color_ramp.elements[2].color = (0.08, 0.08, 0.07, 1.0)
    # Band 4: Oxidized cream-ochre limestone (> 8.0m)
    ramp_strata.color_ramp.elements[3].position = 0.45
    ramp_strata.color_ramp.elements[3].color = (0.62, 0.58, 0.50, 1.0)
    
    map_z = nodes.new(type='ShaderNodeMapRange')
    map_z.location = (-450, 150)
    map_z.inputs['From Min'].default_value = -1.0
    map_z.inputs['From Max'].default_value = 45.0
    map_z.inputs['To Min'].default_value = 0.0
    map_z.inputs['To Max'].default_value = 1.0
    links.new(sep_xyz.outputs['Z'], map_z.inputs['Value'])
    links.new(map_z.outputs['Result'], ramp_strata.inputs['Factor'])
    
    bump_strata = nodes.new(type='ShaderNodeBump')
    bump_strata.location = (50, -150)
    bump_strata.inputs['Strength'].default_value = 0.35
    bump_strata.inputs['Distance'].default_value = 0.15
    
    wave_strata = nodes.new(type='ShaderNodeTexWave')
    wave_strata.location = (-250, -250)
    wave_strata.wave_type = 'BANDS'
    wave_strata.bands_direction = 'Z'
    wave_strata.inputs['Scale'].default_value = 1.2
    wave_strata.inputs['Distortion'].default_value = 2.5
    links.new(tex_coord.outputs['Object'], wave_strata.inputs['Vector'])
    links.new(wave_strata.outputs['Color'], bump_strata.inputs['Height'])
    
    links.new(ramp_strata.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.82
    links.new(bump_strata.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.3 Ocean Water & SSS Wave Shader
def build_ocean_material():
    mat, nodes, links = create_shader_material("Mat_Ocean_Water")
    mat.blend_method = 'OPAQUE'
    
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (600, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (250, 0)
    
    bsdf.inputs['Base Color'].default_value = (0.05, 0.22, 0.30, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.08
    bsdf.inputs['IOR'].default_value = 1.333
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 0.85
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 0.85
        
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.45
        bsdf.inputs['Subsurface Radius'].default_value = (0.07, 0.47, 0.51)
    elif 'Subsurface' in bsdf.inputs:
        bsdf.inputs['Subsurface'].default_value = 0.45
        bsdf.inputs['Subsurface Color'].default_value = (0.07, 0.47, 0.51, 1.0)
        
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-600, -100)
    
    noise_waves = nodes.new(type='ShaderNodeTexNoise')
    noise_waves.location = (-400, -100)
    noise_waves.inputs['Scale'].default_value = 8.0
    noise_waves.inputs['Detail'].default_value = 5.0
    noise_waves.inputs['Roughness'].default_value = 0.65
    links.new(tex_coord.outputs['Object'], noise_waves.inputs['Vector'])
    
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (-50, -100)
    bump.inputs['Strength'].default_value = 0.22
    bump.inputs['Distance'].default_value = 0.08
    links.new(noise_waves.outputs['Factor'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.4 Mirror Pool Glass Water Shader
def build_mirror_pool_material():
    mat, nodes, links = create_shader_material("Mat_Mirror_Pool")
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (400, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 0)
    bsdf.inputs['Base Color'].default_value = (0.04, 0.16, 0.22, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.005  # Glassy smooth mirror
    bsdf.inputs['IOR'].default_value = 1.333
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 0.95
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 0.95
        
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.5 Weathered Oak Ship Timbers Shader
def build_weathered_oak_material():
    mat, nodes, links = create_shader_material("Mat_Weathered_Oak")
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (500, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (200, 0)
    bsdf.inputs['Base Color'].default_value = (0.48, 0.45, 0.42, 1.0)  # Silver-grey bleached oak
    bsdf.inputs['Roughness'].default_value = 0.78
    
    tex_coord = nodes.new(type='ShaderNodeTexCoord')
    tex_coord.location = (-600, 0)
    
    wave_wood = nodes.new(type='ShaderNodeTexWave')
    wave_wood.location = (-350, 0)
    wave_wood.wave_type = 'RINGS'
    wave_wood.inputs['Scale'].default_value = 3.5
    wave_wood.inputs['Distortion'].default_value = 4.0
    links.new(tex_coord.outputs['Object'], wave_wood.inputs['Vector'])
    
    bump = nodes.new(type='ShaderNodeBump')
    bump.location = (-50, -100)
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.03
    links.new(wave_wood.outputs['Color'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.6 Verdigris Copper Patina Shader
def build_copper_verdigris_material():
    mat, nodes, links = create_shader_material("Mat_Copper_Verdigris")
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (500, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (200, 0)
    bsdf.inputs['Base Color'].default_value = (0.16, 0.63, 0.55, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.35
    bsdf.inputs['Roughness'].default_value = 0.68
    
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.7 Rust Iron Shader
def build_rust_material():
    mat, nodes, links = create_shader_material("Mat_Rust_Ferric")
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (500, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (200, 0)
    bsdf.inputs['Base Color'].default_value = (0.38, 0.12, 0.04, 1.0)
    bsdf.inputs['Metallic'].default_value = 0.0
    bsdf.inputs['Roughness'].default_value = 0.94
    
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.8 Translucent Bull Kelp Shader
def build_bull_kelp_material():
    mat, nodes, links = create_shader_material("Mat_Bull_Kelp")
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (500, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (200, 0)
    bsdf.inputs['Base Color'].default_value = (0.28, 0.38, 0.10, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.18
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.85
    elif 'Clearcoat' in bsdf.inputs:
        bsdf.inputs['Clearcoat'].default_value = 0.85
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.65
        bsdf.inputs['Subsurface Radius'].default_value = (0.45, 0.55, 0.12)
        
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# 2.9 Frosted Sea Glass Shader
def build_sea_glass_material(color=(0.08, 0.45, 0.75, 1.0)):
    name = "Mat_Sea_Glass_Blue" if color[2] > color[1] else "Mat_Sea_Glass_Green"
    mat, nodes, links = create_shader_material(name)
    out_node = nodes.new(type='ShaderNodeOutputMaterial')
    out_node.location = (400, 0)
    
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.location = (100, 0)
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = 0.16
    bsdf.inputs['IOR'].default_value = 1.52
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = 0.92
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = 0.92
        
    links.new(bsdf.outputs['BSDF'], out_node.inputs['Surface'])
    return mat

# Build all materials
mat_sand = build_sand_material()
mat_karst = build_karst_material()
mat_ocean = build_ocean_material()
mat_pool = build_mirror_pool_material()
mat_oak = build_weathered_oak_material()
mat_copper = build_copper_verdigris_material()
mat_rust = build_rust_material()
mat_kelp = build_bull_kelp_material()
mat_glass_blue = build_sea_glass_material((0.08, 0.42, 0.85, 1.0))
mat_glass_green = build_sea_glass_material((0.08, 0.72, 0.42, 1.0))
mat_stone = st.material("stone")
mat_metal = st.material("metal")
mat_bark = st.material("bark")
mat_leaf = st.material("leaf")

print("All advanced PBR materials constructed successfully.")

# -----------------------------------------------------------------------------
# 3. Terrain & Geological Architecture
# -----------------------------------------------------------------------------
def build_cove_terrain():
    mesh = bpy.data.meshes.new("Cove_Terrain_Mesh")
    obj = bpy.data.objects.new("Cove_Terrain", mesh)
    col_terrain.objects.link(obj)
    
    bm = bmesh.new()
    
    xs = []
    for x_val in range(-125, -15, 4):
        xs.append(float(x_val))
    for x_val in range(-150, 150, 2):
        xs.append(x_val * 0.1)
    for x_val in range(16, 126, 4):
        xs.append(float(x_val))
    xs = sorted(list(set(xs)))
    
    ys = []
    for y_val in range(-125, -15, 4):
        ys.append(float(y_val))
    for y_val in range(-150, 250, 2):
        ys.append(y_val * 0.1)
    for y_val in range(26, 126, 4):
        ys.append(float(y_val))
    ys = sorted(list(set(ys)))
    
    grid = {}
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            z = get_terrain_z(x, y)
            vert = bm.verts.new((x, y, z))
            grid[(i, j)] = vert
            
    bm.verts.ensure_lookup_table()
    
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            v1 = grid[(i, j)]
            v2 = grid[(i + 1, j)]
            v3 = grid[(i + 1, j + 1)]
            v4 = grid[(i, j + 1)]
            bm.faces.new((v1, v2, v3, v4))
            
    bm.to_mesh(mesh)
    bm.free()
    
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
        
    st.apply_material(obj, mat_sand)
    return obj

terrain_obj = build_cove_terrain()

# 3.2 Monolithic 38m Karst Sea Arch
def build_sea_arch():
    mesh = bpy.data.meshes.new("Karst_Sea_Arch_Mesh")
    obj = bpy.data.objects.new("Karst_Sea_Arch", mesh)
    col_arch.objects.link(obj)
    
    bm = bmesh.new()
    segments = 36
    rings = 14
    
    def arch_profile(u, v):
        x_span = 8.0 + u * 22.0
        h_norm = 4.0 * u * (1.0 - u)
        arch_z = 8.0 + h_norm * 30.0
        
        radius_x = 3.2 + (1.0 - h_norm) * 2.0
        radius_z = 2.8 + (1.0 - h_norm) * 1.5
        depth_y = 6.5
        
        angle = v * 2.0 * math.pi
        px = x_span + radius_x * math.cos(angle) * 0.4
        py = 42.0 + (depth_y * 0.5) * math.sin(angle)
        pz = arch_z + radius_z * math.cos(angle)
        
        noise_k = 0.6 * math.sin(px * 0.4) + 0.5 * math.cos(pz * 0.3)
        return (px + noise_k * 0.5, py + noise_k * 0.3, pz + noise_k * 0.8)

    vert_grid = []
    for i in range(segments + 1):
        u = i / segments
        row = []
        for j in range(rings):
            v = j / rings
            pos = arch_profile(u, v)
            row.append(bm.verts.new(pos))
        vert_grid.append(row)
        
    for i in range(segments):
        for j in range(rings):
            j_next = (j + 1) % rings
            v1 = vert_grid[i][j]
            v2 = vert_grid[i+1][j]
            v3 = vert_grid[i+1][j_next]
            v4 = vert_grid[i][j_next]
            bm.faces.new((v1, v2, v3, v4))
            
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
        
    st.apply_material(obj, mat_karst)
    return obj

sea_arch = build_sea_arch()

# 3.3 Large Karst Boulders and Sea Stacks
def build_karst_boulders():
    boulder_data = [
        (-6.5, -4.2, 2.4, 101),
        (-8.2, 5.0, 3.8, 102),
        (-7.8, 18.0, 4.2, 103),
        (3.5, -2.2, 1.6, 104),
        (6.8, 2.5, 2.8, 105),
        (12.5, 28.0, 4.5, 106),
        (16.0, 38.0, 3.9, 107),
        (2.8, 8.5, 2.2, 108),
    ]
    for i, (bx, by, bscale, bseed) in enumerate(boulder_data):
        bz = get_terrain_z(bx, by)
        mesh = bpy.data.meshes.new(f"Karst_Boulder_{i+1}_Mesh")
        b_obj = bpy.data.objects.new(f"Karst_Boulder_{i+1}", mesh)
        col_rocks.objects.link(b_obj)
        
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=bscale * 0.5)
        for v in bm.verts:
            n_val = 0.35 * math.sin(v.co.x * 2.5 + bseed) + 0.25 * math.cos(v.co.z * 3.2)
            strata_step = math.sin(v.co.z * 4.0) * 0.15
            v.co += v.co.normalized() * (n_val + strata_step)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        for poly in mesh.polygons:
            poly.use_smooth = True
            
        b_obj.location = (bx, by, bz - bscale * 0.18)
        b_obj.rotation_euler = (random.uniform(-0.2, 0.2), random.uniform(-0.2, 0.2), random.uniform(0, math.pi*2))
        st.apply_material(b_obj, mat_karst)

build_karst_boulders()

# -----------------------------------------------------------------------------
# 4. Hero Focal Point: Shipwreck "The Wanderer" (18th-Century Sloop)
# -----------------------------------------------------------------------------
def build_shipwreck():
    ship_root = bpy.data.objects.new("Shipwreck_The_Wanderer", None)
    col_ship.objects.link(ship_root)
    
    ship_x, ship_y = -3.8, 12.0
    ship_z = get_terrain_z(ship_x, ship_y)
    ship_root.location = (ship_x, ship_y, ship_z)
    ship_root.rotation_euler = Euler((math.radians(6.5), math.radians(24.0), math.radians(14.0)), 'XYZ')
    
    # 4.1 Keel Beam & Bow Stem
    keel_mesh = bpy.data.meshes.new("Keel_Beam_Mesh")
    keel_obj = bpy.data.objects.new("Keel_Beam", keel_mesh)
    keel_obj.parent = ship_root
    col_ship.objects.link(keel_obj)
    
    bm = bmesh.new()
    num_k_segs = 24
    for i in range(num_k_segs):
        y_loc = -9.0 + (i / (num_k_segs - 1)) * 18.2
        z_lift = 0.0
        if y_loc > 3.0:
            dy = y_loc - 3.0
            z_lift = (dy / 6.2) ** 2.2 * 4.2
        w = 0.28
        h = 0.35
        v1 = bm.verts.new((-w*0.5, y_loc, z_lift - h*0.5))
        v2 = bm.verts.new((w*0.5, y_loc, z_lift - h*0.5))
        v3 = bm.verts.new((w*0.5, y_loc, z_lift + h*0.5))
        v4 = bm.verts.new((-w*0.5, y_loc, z_lift + h*0.5))
        
    bm.verts.ensure_lookup_table()
    for i in range(num_k_segs - 1):
        base_idx = i * 4
        v1 = bm.verts[base_idx]
        v2 = bm.verts[base_idx + 1]
        v3 = bm.verts[base_idx + 2]
        v4 = bm.verts[base_idx + 3]
        
        n1 = bm.verts[base_idx + 4]
        n2 = bm.verts[base_idx + 5]
        n3 = bm.verts[base_idx + 6]
        n4 = bm.verts[base_idx + 7]
        
        bm.faces.new((v1, n1, n2, v2))
        bm.faces.new((v2, n2, n3, v3))
        bm.faces.new((v3, n3, n4, v4))
        bm.faces.new((v4, n4, n1, v1))
        
    bm.to_mesh(keel_mesh)
    bm.free()
    keel_mesh.update()
    st.apply_material(keel_obj, mat_oak)
    
    # 4.2 Verdigris Copper Keel Sheathing Plates
    copper_mesh = bpy.data.meshes.new("Copper_Keel_Sheathing_Mesh")
    copper_obj = bpy.data.objects.new("Copper_Keel_Sheathing", copper_mesh)
    copper_obj.parent = ship_root
    col_ship.objects.link(copper_obj)
    
    bm_c = bmesh.new()
    for i in range(8):
        y_pos = -6.0 + i * 1.6
        bmesh.ops.create_grid(bm_c, x_segments=4, y_segments=4, size=0.42)
        for v in bm_c.verts[-25:]:
            v.co.y += y_pos
            v.co.z -= 0.19
            v.co.x += math.sin(v.co.y * 3.0) * 0.08
            v.co.z += (random.random() - 0.5) * 0.04
    bm_c.to_mesh(copper_mesh)
    bm_c.free()
    copper_mesh.update()
    st.apply_material(copper_obj, mat_copper)
    
    # 4.3 14 Framing Ribs with Splintered Tops
    rib_positions = [-7.5, -6.2, -4.9, -3.6, -2.3, -1.0, 0.3, 1.6, 2.9, 4.2, 5.5, 6.8, 7.8]
    
    for r_idx, ry in enumerate(rib_positions):
        is_breached_port = (r_idx in [2])
        is_breached_stbd = (r_idx in [5, 8])
        
        norm_y = abs(ry) / 9.0
        beam_half = math.sqrt(max(0.01, 1.0 - norm_y ** 2)) * 2.7
        
        z_keel = 0.0
        if ry > 3.0:
            z_keel = ((ry - 3.0) / 6.2) ** 2.2 * 4.2
            
        for side in [-1, 1]:
            if side == -1 and is_breached_port:
                continue
            if side == 1 and is_breached_stbd:
                continue
                
            mesh_rib = bpy.data.meshes.new(f"Rib_{r_idx}_{'STBD' if side==1 else 'PORT'}_Mesh")
            rib_obj = bpy.data.objects.new(f"Rib_{r_idx}_{'STBD' if side==1 else 'PORT'}", mesh_rib)
            rib_obj.parent = ship_root
            col_ship.objects.link(rib_obj)
            
            bm_r = bmesh.new()
            
            rib_pts = []
            num_pts = 16
            max_t = 1.0
            if (side == -1 and r_idx % 3 == 0) or (side == 1 and r_idx % 4 == 0):
                max_t = 0.65
                
            for p in range(num_pts):
                t = (p / (num_pts - 1)) * max_t
                rx = side * (t * beam_half)
                rz = z_keel + (t ** 1.6) * 3.8
                if p == num_pts - 1 and max_t < 1.0:
                    rz += (random.random() - 0.5) * 0.25
                rib_pts.append((rx, ry, rz))
                
            w_timber, d_timber = 0.22, 0.18
            for p_i, (px, py, pz) in enumerate(rib_pts):
                v1 = bm_r.verts.new((px - w_timber*0.5, py - d_timber*0.5, pz))
                v2 = bm_r.verts.new((px + w_timber*0.5, py - d_timber*0.5, pz))
                v3 = bm_r.verts.new((px + w_timber*0.5, py + d_timber*0.5, pz))
                v4 = bm_r.verts.new((px - w_timber*0.5, py + d_timber*0.5, pz))
                
            bm_r.verts.ensure_lookup_table()
            for p_i in range(len(rib_pts) - 1):
                b_idx = p_i * 4
                bm_r.faces.new((bm_r.verts[b_idx], bm_r.verts[b_idx+4], bm_r.verts[b_idx+5], bm_r.verts[b_idx+1]))
                bm_r.faces.new((bm_r.verts[b_idx+1], bm_r.verts[b_idx+5], bm_r.verts[b_idx+6], bm_r.verts[b_idx+2]))
                bm_r.faces.new((bm_r.verts[b_idx+2], bm_r.verts[b_idx+6], bm_r.verts[b_idx+7], bm_r.verts[b_idx+3]))
                bm_r.faces.new((bm_r.verts[b_idx+3], bm_r.verts[b_idx+7], bm_r.verts[b_idx+4], bm_r.verts[b_idx]))
                
            if len(rib_pts) > 0:
                top_b = (len(rib_pts) - 1) * 4
                bm_r.faces.new((bm_r.verts[top_b], bm_r.verts[top_b+1], bm_r.verts[top_b+2], bm_r.verts[top_b+3]))
                
            bm_r.to_mesh(mesh_rib)
            bm_r.free()
            mesh_rib.update()
            st.apply_material(rib_obj, mat_oak)

    # 4.4 Remaining Lower Hull Strake Planks
    strakes_mesh = bpy.data.meshes.new("Hull_Strakes_Mesh")
    strakes_obj = bpy.data.objects.new("Hull_Strakes", strakes_mesh)
    strakes_obj.parent = ship_root
    col_ship.objects.link(strakes_obj)
    
    bm_s = bmesh.new()
    for strake_idx in range(4):
        s_t = 0.15 + strake_idx * 0.12
        for i_seg in range(len(rib_positions) - 1):
            ry1 = rib_positions[i_seg]
            ry2 = rib_positions[i_seg + 1]
            b1 = math.sqrt(max(0.01, 1.0 - (abs(ry1)/9.0)**2)) * 2.7
            b2 = math.sqrt(max(0.01, 1.0 - (abs(ry2)/9.0)**2)) * 2.7
            
            px1, pz1 = s_t * b1, (s_t ** 1.6) * 3.8
            px2, pz2 = s_t * b2, (s_t ** 1.6) * 3.8
            
            v1 = bm_s.verts.new((px1, ry1, pz1))
            v2 = bm_s.verts.new((px2, ry2, pz2))
            v3 = bm_s.verts.new((px2 + 0.06, ry2, pz2 + 0.18))
            v4 = bm_s.verts.new((px1 + 0.06, ry1, pz1 + 0.18))
            bm_s.faces.new((v1, v2, v3, v4))
            
    bm_s.to_mesh(strakes_mesh)
    bm_s.free()
    strakes_mesh.update()
    st.apply_material(strakes_obj, mat_oak)
    
    # 4.5 Square Iron Drift Bolts with Weeping Rust Streaks
    bolts_mesh = bpy.data.meshes.new("Iron_Drift_Bolts_Mesh")
    bolts_obj = bpy.data.objects.new("Iron_Drift_Bolts", bolts_mesh)
    bolts_obj.parent = ship_root
    col_ship.objects.link(bolts_obj)
    
    bm_b = bmesh.new()
    for ry in rib_positions[::2]:
        for s_t in [0.2, 0.45]:
            b_w = math.sqrt(max(0.01, 1.0 - (abs(ry)/9.0)**2)) * 2.7
            bx = s_t * b_w + 0.04
            bz = (s_t ** 1.6) * 3.8 + 0.09
            bmesh.ops.create_cube(bm_b, size=0.038, matrix=Matrix.Translation((bx, ry, bz)))
    bm_b.to_mesh(bolts_mesh)
    bm_b.free()
    bolts_mesh.update()
    st.apply_material(bolts_obj, mat_rust)

build_shipwreck()
print("Shipwreck 'The Wanderer' built successfully.")

# -----------------------------------------------------------------------------
# 5. Narrative Props & Storytelling
# -----------------------------------------------------------------------------
def build_kedge_anchor():
    anchor_mesh = bpy.data.meshes.new("Kedge_Anchor_Mesh")
    anchor_obj = bpy.data.objects.new("Kedge_Anchor", anchor_mesh)
    col_props.objects.link(anchor_obj)
    
    bm = bmesh.new()
    shank_len = 1.9
    bmesh.ops.create_cube(bm, size=0.08, matrix=Matrix.Scale(shank_len/0.08, 4, Vector((0, 1, 0))))
    
    stock_mat = Matrix.Translation((0, -0.65, 0.05)) @ Matrix.Rotation(math.radians(90), 4, Vector((0, 0, 1)))
    bmesh.ops.create_cube(bm, size=0.06, matrix=stock_mat @ Matrix.Scale(1.4/0.06, 4, Vector((0, 1, 0))))
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.07, matrix=Matrix.Translation((0.7, -0.65, 0.05)))
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.07, matrix=Matrix.Translation((-0.7, -0.65, 0.05)))
    
    arm_pts = 12
    for s in [-1, 1]:
        for i in range(arm_pts):
            a_t = i / (arm_pts - 1)
            ang = a_t * math.radians(85)
            ax = s * math.sin(ang) * 0.62
            ay = 0.75 + math.cos(ang) * 0.35
            az = math.sin(ang) * 0.15
            bmesh.ops.create_cube(bm, size=0.055, matrix=Matrix.Translation((ax, ay, az)))
        fx = s * math.sin(math.radians(85)) * 0.62
        fy = 0.75 + math.cos(math.radians(85)) * 0.35
        bmesh.ops.create_cone(bm, segments=3, radius1=0.18, depth=0.22, matrix=Matrix.Translation((fx, fy, 0.15)) @ Matrix.Rotation(math.radians(s * 45), 4, Vector((0, 1, 0))))

    bmesh_create_torus(bm, 0.14, 0.03, segs_u=8, segs_v=8, matrix=Matrix.Translation((0, -0.9, 0.05)))
    
    bm.to_mesh(anchor_mesh)
    bm.free()
    anchor_mesh.update()
    
    ax, ay = -1.8, 3.2
    az = get_terrain_z(ax, ay)
    anchor_obj.location = (ax, ay, az + 0.18)
    anchor_obj.rotation_euler = (math.radians(-32.0), math.radians(18.0), math.radians(45.0))
    st.apply_material(anchor_obj, mat_rust)
    
    rope_mesh = bpy.data.meshes.new("Anchor_Hawser_Mesh")
    rope_obj = bpy.data.objects.new("Anchor_Hawser", rope_mesh)
    col_props.objects.link(rope_obj)
    
    bm_rope = bmesh.new()
    rope_pts = [
        (-1.8, 3.2), (-1.6, 2.5), (-1.4, 1.8), (-1.2, 1.0),
        (-0.9, 0.2), (-0.7, -0.6), (-0.5, -1.2)
    ]
    for i in range(len(rope_pts) - 1):
        p1 = rope_pts[i]
        p2 = rope_pts[i+1]
        z1 = get_terrain_z(p1[0], p1[1]) + 0.03
        z2 = get_terrain_z(p2[0], p2[1]) + 0.03
        mid = ((p1[0]+p2[0])*0.5, (p1[1]+p2[1])*0.5, (z1+z2)*0.5)
        vec = Vector((p2[0]-p1[0], p2[1]-p1[1], z2-z1))
        length = vec.length
        rot = vec.to_track_quat('Z', 'Y').to_euler()
        bmesh.ops.create_cone(bm_rope, segments=6, radius1=0.035, radius2=0.035, depth=length, matrix=Matrix.Translation(mid) @ rot.to_matrix().to_4x4())
        
    bm_rope.to_mesh(rope_mesh)
    bm_rope.free()
    rope_mesh.update()
    st.apply_material(rope_obj, mat_sand)

build_kedge_anchor()

def build_navigation_cairn():
    cx, cy = 2.2, -1.5
    cz = get_terrain_z(cx, cy)
    
    cairn_mesh = bpy.data.meshes.new("Navigation_Cairn_Mesh")
    cairn_obj = bpy.data.objects.new("Navigation_Cairn", cairn_mesh)
    col_props.objects.link(cairn_obj)
    
    bm = bmesh.new()
    num_layers = 7
    for l in range(num_layers):
        l_z = cz + l * 0.17
        r_layer = 0.55 * (1.0 - l / num_layers) + 0.12
        num_stones = max(4, int(10 * (1.0 - l / num_layers)))
        for s in range(num_stones):
            ang = (s / num_stones) * math.pi * 2 + (l * 0.6)
            sx = cx + math.cos(ang) * r_layer + (random.random() - 0.5) * 0.05
            sy = cy + math.sin(ang) * r_layer + (random.random() - 0.5) * 0.05
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.11, matrix=Matrix.Translation((sx, sy, l_z)))
            
    bm.to_mesh(cairn_mesh)
    bm.free()
    cairn_mesh.update()
    st.apply_material(cairn_obj, mat_stone)
    
    lantern_mesh = bpy.data.meshes.new("Brass_Lantern_Mesh")
    lantern_obj = bpy.data.objects.new("Brass_Lantern", lantern_mesh)
    col_props.objects.link(lantern_obj)
    
    bm_l = bmesh.new()
    lz = cz + 1.22
    bmesh.ops.create_cone(bm_l, segments=8, radius1=0.12, radius2=0.12, depth=0.28, matrix=Matrix.Translation((cx, cy, lz)))
    bmesh.ops.create_cone(bm_l, segments=8, radius1=0.13, radius2=0.02, depth=0.12, matrix=Matrix.Translation((cx, cy, lz + 0.2)))
    bmesh_create_torus(bm_l, 0.04, 0.01, segs_u=8, segs_v=6, matrix=Matrix.Translation((cx, cy, lz + 0.28)))
    
    bm_l.to_mesh(lantern_mesh)
    bm_l.free()
    lantern_mesh.update()
    st.apply_material(lantern_obj, mat_metal)

build_navigation_cairn()

def build_shattered_casks():
    cask_data = [
        (-4.8, 17.5, math.radians(35), math.radians(20)),
        (-5.4, 18.8, math.radians(-45), math.radians(-15)),
    ]
    for i, (cx, cy, rot_x, rot_z) in enumerate(cask_data):
        cz = get_terrain_z(cx, cy)
        cask_mesh = bpy.data.meshes.new(f"Shattered_Cask_{i+1}_Mesh")
        cask_obj = bpy.data.objects.new(f"Shattered_Cask_{i+1}", cask_mesh)
        col_props.objects.link(cask_obj)
        
        bm = bmesh.new()
        num_staves = 14
        for s in range(num_staves):
            if s % 3 == 0:
                continue
            ang = (s / num_staves) * math.pi * 2
            stave_x = math.cos(ang) * 0.42
            stave_y = math.sin(ang) * 0.42
            stave_mat = Matrix.Translation((cx + stave_x, cy + stave_y, cz + 0.35)) @ Matrix.Rotation(ang, 4, Vector((0, 0, 1)))
            bmesh.ops.create_cube(bm, size=0.08, matrix=stave_mat @ Matrix.Scale(0.85/0.08, 4, Vector((0, 0, 1))))
            
        bmesh_create_torus(bm, 0.46, 0.018, segs_u=8, segs_v=6, matrix=Matrix.Translation((cx, cy, cz + 0.18)))
        bmesh_create_torus(bm, 0.48, 0.018, segs_u=8, segs_v=6, matrix=Matrix.Translation((cx, cy, cz + 0.52)))
        
        bm.to_mesh(cask_mesh)
        bm.free()
        cask_mesh.update()
        st.apply_material(cask_obj, mat_oak)

build_shattered_casks()

# -----------------------------------------------------------------------------
# 6. Marine & Terrestrial Ecology
# -----------------------------------------------------------------------------
def build_maritime_pines():
    pine_locations = [
        (-14.0, -10.0, 11.5, math.radians(35)),
        (-16.5, 0.0, 13.0, math.radians(38)),
        (-18.0, 12.0, 12.2, math.radians(32)),
        (-15.5, 25.0, 14.0, math.radians(36)),
        (-19.0, 38.0, 12.8, math.radians(34)),
        (-22.0, 50.0, 13.5, math.radians(35)),
        (22.0, 32.0, 11.0, math.radians(-30)),
        (25.0, 45.0, 12.5, math.radians(-35)),
        (28.0, 55.0, 13.2, math.radians(-32)),
    ]
    for i, (px, py, p_height, lean_angle) in enumerate(pine_locations):
        pz = get_terrain_z(px, py)
        pine_mesh = bpy.data.meshes.new(f"Maritime_Pine_{i+1}_Mesh")
        pine_obj = bpy.data.objects.new(f"Maritime_Pine_{i+1}", pine_mesh)
        col_veg.objects.link(pine_obj)
        
        bm = bmesh.new()
        t_segs = 10
        trunk_pts = []
        for s in range(t_segs):
            t = s / (t_segs - 1)
            lean_dir = 1.0 if px < 0 else -1.0
            tx = px + (t ** 1.5) * math.sin(abs(lean_angle)) * (p_height * 0.45) * lean_dir
            ty = py - t * 1.5
            tz = pz + t * p_height
            trunk_pts.append((tx, ty, tz))
            
        for s in range(t_segs - 1):
            p1 = trunk_pts[s]
            p2 = trunk_pts[s+1]
            rad = 0.45 * (1.0 - s/t_segs * 0.7) + 0.1
            vec = Vector((p2[0]-p1[0], p2[1]-p1[1], p2[2]-p1[2]))
            mid = ((p1[0]+p2[0])*0.5, (p1[1]+p2[1])*0.5, (p1[2]+p2[2])*0.5)
            rot = vec.to_track_quat('Z', 'Y').to_euler()
            bmesh.ops.create_cone(bm, segments=8, radius1=rad, radius2=rad, depth=vec.length, matrix=Matrix.Translation(mid) @ rot.to_matrix().to_4x4())
            
        top_x, top_y, top_z = trunk_pts[-1]
        for tier in range(3):
            tier_z = top_z - tier * 1.8
            tier_rad = 3.2 + tier * 0.8
            tier_x = top_x + (tier * 0.6) * (1.0 if px < 0 else -1.0)
            tier_mat = Matrix.Translation((tier_x, top_y, tier_z)) @ Matrix.Scale(0.35, 4, Vector((0, 0, 1)))
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=tier_rad, matrix=tier_mat)
            
        bm.to_mesh(pine_mesh)
        bm.free()
        pine_mesh.update()
        for poly in pine_mesh.polygons:
            poly.use_smooth = True
            
        st.apply_material(pine_obj, mat_leaf)

build_maritime_pines()

def build_bull_kelp():
    kelp_mesh = bpy.data.meshes.new("Bull_Kelp_Mesh")
    kelp_obj = bpy.data.objects.new("Bull_Kelp_Fronds", kelp_mesh)
    col_veg.objects.link(kelp_obj)
    
    bm = bmesh.new()
    kelp_locs = [
        (0.6, -3.2, 0.42),
        (0.9, -3.8, 0.40),
        (1.2, -4.2, 0.41),
        (-3.2, 8.5, 0.55),
        (-2.5, 5.2, 0.62),
    ]
    for kx, ky, kz in kelp_locs:
        num_frond_pts = 14
        for f in range(num_frond_pts):
            t = f / (num_frond_pts - 1)
            fx = kx + math.sin(t * 5.0) * 0.35 + t * 1.4
            fy = ky + math.cos(t * 4.0) * 0.25 + t * 0.8
            fz = kz + math.sin(t * 3.0) * 0.04
            bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=0.18, matrix=Matrix.Translation((fx, fy, fz)))
            
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.065, matrix=Matrix.Translation((kx + 0.4, ky + 0.3, kz + 0.05)))
        
    bm.to_mesh(kelp_mesh)
    bm.free()
    kelp_mesh.update()
    for poly in kelp_mesh.polygons:
        poly.use_smooth = True
    st.apply_material(kelp_obj, mat_kelp)

build_bull_kelp()

def build_seagulls():
    gulls_mesh = bpy.data.meshes.new("Herring_Gulls_Mesh")
    gulls_obj = bpy.data.objects.new("Herring_Gulls", gulls_mesh)
    col_veg.objects.link(gulls_obj)
    
    bm = bmesh.new()
    gull_data = [
        (-8.0, 15.0, 32.0, 0.8),
        (-12.0, 28.0, 42.0, 1.2),
        (14.0, 35.0, 36.0, -0.6),
        (18.0, 44.0, 41.0, -1.0),
        (5.0, 22.0, 28.0, 0.4),
        (-4.0, 38.0, 39.0, 1.5),
        (10.0, 48.0, 45.0, -0.8),
        (0.0, 52.0, 35.0, 0.2),
    ]
    for gx, gy, gz, rot_yaw in gull_data:
        bmesh.ops.create_cone(bm, segments=4, radius1=0.12, depth=0.85, matrix=Matrix.Translation((gx, gy, gz)) @ Matrix.Rotation(rot_yaw, 4, Vector((0, 0, 1))))
        wing_mat_l = Matrix.Translation((gx - 0.75, gy, gz + 0.08)) @ Matrix.Rotation(math.radians(-12), 4, Vector((0, 1, 0)))
        wing_mat_r = Matrix.Translation((gx + 0.75, gy, gz + 0.08)) @ Matrix.Rotation(math.radians(12), 4, Vector((0, 1, 0)))
        bmesh.ops.create_cube(bm, size=0.08, matrix=wing_mat_l @ Matrix.Scale(1.4/0.08, 4, Vector((1, 0, 0))))
        bmesh.ops.create_cube(bm, size=0.08, matrix=wing_mat_r @ Matrix.Scale(1.4/0.08, 4, Vector((1, 0, 0))))
        
    bm.to_mesh(gulls_mesh)
    bm.free()
    gulls_mesh.update()
    st.apply_material(gulls_obj, mat_sand)

build_seagulls()

# -----------------------------------------------------------------------------
# 7. Foreground Micro-Details (Zone 1: 0m to 5m Proximity)
# -----------------------------------------------------------------------------
def build_foreground_micro_details():
    pebbles_mesh = bpy.data.meshes.new("Foreground_Pebbles_Mesh")
    pebbles_obj = bpy.data.objects.new("Foreground_Pebbles", pebbles_mesh)
    col_details.objects.link(pebbles_obj)
    
    bm_p = bmesh.new()
    for _ in range(180):
        px = random.uniform(-3.5, 3.5)
        py = random.uniform(-8.0, -1.5)
        pz = get_terrain_z(px, py)
        p_rad = random.uniform(0.015, 0.065)
        p_mat = Matrix.Translation((px, py, pz + p_rad * 0.6)) @ Matrix.Scale(random.uniform(0.5, 0.8), 4, Vector((0, 0, 1)))
        bmesh.ops.create_icosphere(bm_p, subdivisions=2, radius=p_rad, matrix=p_mat)
        
    bm_p.to_mesh(pebbles_mesh)
    bm_p.free()
    pebbles_mesh.update()
    for poly in pebbles_mesh.polygons:
        poly.use_smooth = True
    st.apply_material(pebbles_obj, mat_stone)
    
    glass_mesh_b = bpy.data.meshes.new("Sea_Glass_Blue_Mesh")
    glass_obj_b = bpy.data.objects.new("Sea_Glass_Blue", glass_mesh_b)
    col_details.objects.link(glass_obj_b)
    
    bm_gb = bmesh.new()
    for _ in range(15):
        gx = random.uniform(-1.5, 1.2)
        gy = random.uniform(-6.5, -3.0)
        gz = get_terrain_z(gx, gy)
        g_rad = random.uniform(0.018, 0.038)
        g_mat = Matrix.Translation((gx, gy, gz + g_rad * 0.5)) @ Matrix.Scale(0.45, 4, Vector((0, 0, 1)))
        bmesh.ops.create_icosphere(bm_gb, subdivisions=2, radius=g_rad, matrix=g_mat)
    bm_gb.to_mesh(glass_mesh_b)
    bm_gb.free()
    glass_mesh_b.update()
    st.apply_material(glass_obj_b, mat_glass_blue)
    
    glass_mesh_g = bpy.data.meshes.new("Sea_Glass_Green_Mesh")
    glass_obj_g = bpy.data.objects.new("Sea_Glass_Green", glass_mesh_g)
    col_details.objects.link(glass_obj_g)
    
    bm_gg = bmesh.new()
    for _ in range(12):
        gx = random.uniform(-1.0, 1.8)
        gy = random.uniform(-5.5, -2.5)
        gz = get_terrain_z(gx, gy)
        g_rad = random.uniform(0.016, 0.035)
        g_mat = Matrix.Translation((gx, gy, gz + g_rad * 0.5)) @ Matrix.Scale(0.45, 4, Vector((0, 0, 1)))
        bmesh.ops.create_icosphere(bm_gg, subdivisions=2, radius=g_rad, matrix=g_mat)
    bm_gg.to_mesh(glass_mesh_g)
    bm_gg.free()
    glass_mesh_g.update()
    st.apply_material(glass_obj_g, mat_glass_green)
    
    pellets_mesh = bpy.data.meshes.new("Crab_Pellets_Mesh")
    pellets_obj = bpy.data.objects.new("Crab_Pellets", pellets_mesh)
    col_details.objects.link(pellets_obj)
    
    bm_pel = bmesh.new()
    burrow_centers = [
        (-1.5, -4.8), (-0.4, -3.5), (1.1, -5.2), (-2.1, -3.0), (0.5, -2.2)
    ]
    for bx, by in burrow_centers:
        bz = get_terrain_z(bx, by)
        for spoke in range(8):
            s_ang = (spoke / 8.0) * math.pi * 2 + random.uniform(-0.15, 0.15)
            for dist_step in range(1, 6):
                pel_d = dist_step * 0.05 + random.uniform(-0.01, 0.01)
                pel_x = bx + math.cos(s_ang) * pel_d
                pel_y = by + math.sin(s_ang) * pel_d
                pel_z = get_terrain_z(pel_x, pel_y) + 0.005
                bmesh.ops.create_icosphere(bm_pel, subdivisions=1, radius=0.006, matrix=Matrix.Translation((pel_x, pel_y, pel_z)))
                
    bm_pel.to_mesh(pellets_mesh)
    bm_pel.free()
    pellets_mesh.update()
    st.apply_material(pellets_obj, mat_sand)

build_foreground_micro_details()

# -----------------------------------------------------------------------------
# 8. Ocean Water Surfaces & Glassy Mirror Pool
# -----------------------------------------------------------------------------
def build_ocean_surface():
    mesh = bpy.data.meshes.new("Ocean_Surface_Mesh")
    obj = bpy.data.objects.new("Ocean_Surface", mesh)
    col_water.objects.link(obj)
    
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=64, y_segments=64, size=150.0, matrix=Matrix.Translation((0.0, 90.0, 0.0)))
    
    for v in bm.verts:
        wave1 = 0.35 * math.sin(v.co.x * 0.08 + v.co.y * 0.12)
        wave2 = 0.18 * math.sin(v.co.x * 0.22 - v.co.y * 0.15)
        wave3 = 0.08 * math.cos(v.co.x * 0.45 + v.co.y * 0.35)
        shoal_factor = max(0.0, min(1.0, (v.co.y - 5.0) / 25.0))
        v.co.z = (wave1 + wave2 + wave3) * shoal_factor
        
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    st.apply_material(obj, mat_ocean)
    return obj

ocean_obj = build_ocean_surface()

def build_mirror_pool_sheet():
    mesh = bpy.data.meshes.new("Mirror_Pool_Sheet_Mesh")
    obj = bpy.data.objects.new("Mirror_Pool_Sheet", mesh)
    col_water.objects.link(obj)
    
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, segments=24, radius=1.45, cap_ends=True, matrix=Matrix.Translation((0.75, -3.6, 0.40)))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    st.apply_material(obj, mat_pool)
    return obj

pool_obj = build_mirror_pool_sheet()

# -----------------------------------------------------------------------------
# 9. Atmospheric Volumetrics & Lighting Setup
# -----------------------------------------------------------------------------
def setup_lighting():
    sun_data = bpy.data.lights.new(name="Sun_Golden_Hour", type='SUN')
    sun_data.energy = 4.5
    sun_data.color = (1.0, 0.78, 0.52)
    sun_data.angle = math.radians(0.545)
    
    sun_obj = bpy.data.objects.new("Sun_Light", sun_data)
    col_light.objects.link(sun_obj)
    sun_obj.location = (-40.0, -40.0, 35.0)
    sun_obj.rotation_euler = Euler((math.radians(90.0 - 16.5), math.radians(0.0), math.radians(218.0 - 180.0)), 'XYZ')
    
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("Smuggler_Cove_World")
        bpy.context.scene.world = world
    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()
    
    w_out = w_nodes.new(type='ShaderNodeOutputWorld')
    w_out.location = (400, 0)
    w_bg = w_nodes.new(type='ShaderNodeBackground')
    w_bg.location = (100, 0)
    w_bg.inputs['Color'].default_value = (0.45, 0.65, 0.98, 1.0)
    w_bg.inputs['Strength'].default_value = 1.35
    w_links.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

setup_lighting()

def setup_volumetrics():
    haze_mesh = bpy.data.meshes.new("Atmospheric_Haze_Mesh")
    haze_obj = bpy.data.objects.new("Atmospheric_Haze_Domain", haze_mesh)
    col_atmo.objects.link(haze_obj)
    
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, 30.0, 25.0)) @ Matrix.Scale(280.0, 4, Vector((1, 0, 0))) @ Matrix.Scale(280.0, 4, Vector((0, 1, 0))) @ Matrix.Scale(60.0, 4, Vector((0, 0, 1))))
    bm.to_mesh(haze_mesh)
    bm.free()
    haze_mesh.update()
    
    mat_haze = bpy.data.materials.new(name="Mat_Coastal_Haze")
    mat_haze.use_nodes = True
    h_nodes = mat_haze.node_tree.nodes
    h_links = mat_haze.node_tree.links
    h_nodes.clear()
    
    h_out = h_nodes.new(type='ShaderNodeOutputMaterial')
    h_out.location = (400, 0)
    h_vol = h_nodes.new(type='ShaderNodeVolumePrincipled')
    h_vol.location = (100, 0)
    h_vol.inputs['Color'].default_value = (0.92, 0.95, 1.0, 1.0)
    h_vol.inputs['Density'].default_value = 0.0032
    h_vol.inputs['Anisotropy'].default_value = 0.30
    h_links.new(h_vol.outputs['Volume'], h_out.inputs['Volume'])
    
    st.apply_material(haze_obj, mat_haze)

setup_volumetrics()

# -----------------------------------------------------------------------------
# 10. Master Camera Setup & Cinematography
# -----------------------------------------------------------------------------
def setup_cinematic_camera():
    cam_data = bpy.data.cameras.new("Cinema_Camera_33mm")
    cam_data.lens = 33.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 15.06
    cam_data.clip_start = 0.1
    cam_data.clip_end = 600.0
    
    cam_obj = bpy.data.objects.new("Camera_Master", cam_data)
    col_light.objects.link(cam_obj)
    scene.camera = cam_obj
    
    cam_obj.location = (-2.4, -8.5, 0.88)
    cam_obj.rotation_euler = Euler((math.radians(85.8), math.radians(-0.8), math.radians(-14.5)), 'XYZ')

setup_cinematic_camera()

# -----------------------------------------------------------------------------
# 11. Final Save & Export
# -----------------------------------------------------------------------------
st.export_blend("scene.blend")
print("Smuggler's Cove scene constructed and exported to scene.blend successfully.")
