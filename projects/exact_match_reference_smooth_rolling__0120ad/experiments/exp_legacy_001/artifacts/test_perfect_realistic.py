import bpy
import bmesh
import math
import mathutils
import os
import random
import time

t_start = time.time()
print("Building realistic grass & deep cobalt sky...")

bpy.ops.wm.read_homefile(use_empty=True)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transparent_max_bounces = 2
scene.cycles.transmission_bounces = 2
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.20

# -------------------------------------------------------------
# 1. COLLECTIONS
# -------------------------------------------------------------
col_terrain = bpy.data.collections.new("ENV_TERRAIN")
col_assets = bpy.data.collections.new("ENV_GRASS_ASSETS")
col_sky = bpy.data.collections.new("ENV_SKY")
col_lights = bpy.data.collections.new("ENV_LIGHTING")

bpy.context.scene.collection.children.link(col_terrain)
bpy.context.scene.collection.children.link(col_assets)
bpy.context.scene.collection.children.link(col_sky)
bpy.context.scene.collection.children.link(col_lights)

col_assets.hide_render = True
col_assets.hide_viewport = True

# -------------------------------------------------------------
# 2. TERRAIN ELEVATION
# -------------------------------------------------------------
def get_terrain_elevation(x, y):
    dx_knoll = (x - 15.0) / 22.5
    dy_knoll = (y - 14.0) / 22.5
    r2_knoll = dx_knoll**2 + dy_knoll**2
    knoll = 20.4 * math.exp(-0.74 * r2_knoll)
    
    dx_ridge = (x + 16.0) / 38.0
    dy_ridge = (y - 12.0) / 19.0
    r2_ridge = dx_ridge**2 + dy_ridge**2
    ridge_left = 13.9 * math.exp(-0.64 * r2_ridge)
    
    y_norm = (y + 16.0) / 30.0
    t_slope = max(0.0, min(1.0, y_norm))
    base_ramp = (t_slope ** 1.4) * 7.4
    
    # Meso drainage swales
    swale1 = 1.45 * math.sin(x * 0.12 + y * 0.08 + 0.4)
    swale2 = 0.70 * math.cos(x * 0.19 - y * 0.13 + 1.1)
    left_dip = -1.95 * math.exp(-(((x + 7.5)/11.0)**2 + ((y - 1.0)/9.0)**2))
    right_swell = 1.65 * math.exp(-(((x - 2.5)/13.0)**2 + ((y - 1.0)/10.0)**2))
    
    face_factor = math.exp(-((y - 1.0)/15.0)**2)
    return knoll + ridge_left + base_ramp + (swale1 + swale2 + left_dip + right_swell) * face_factor

# Build terrain
grid_x = 140
grid_y = 110
min_x, max_x = -36.0, 36.0
min_y, max_y = -16.0, 26.0

bm_terrain = bmesh.new()
verts = []
for j in range(grid_y):
    y = min_y + (j / (grid_y - 1)) * (max_y - min_y)
    row = []
    for i in range(grid_x):
        x = min_x + (i / (grid_x - 1)) * (max_x - min_x)
        z = get_terrain_elevation(x, y)
        v = bm_terrain.verts.new((x, y, z))
        row.append(v)
    verts.append(row)

for j in range(grid_y - 1):
    for i in range(grid_x - 1):
        bm_terrain.faces.new([verts[j][i], verts[j][i+1], verts[j+1][i+1], verts[j+1][i]])

terrain_mesh = bpy.data.meshes.new("TerrainMesh")
bm_terrain.to_mesh(terrain_mesh)
bm_terrain.free()

terrain_obj = bpy.data.objects.new("Terrain_Meadow", terrain_mesh)
col_terrain.objects.link(terrain_obj)

for poly in terrain_mesh.polygons:
    poly.use_smooth = True

# Dark loam base material
mat_loam = bpy.data.materials.new("M_Loam_Thatch")
nodes_l = mat_loam.node_tree.nodes
links_l = mat_loam.node_tree.links
nodes_l.clear()
node_out_l = nodes_l.new("ShaderNodeOutputMaterial")
node_bsdf_l = nodes_l.new("ShaderNodeBsdfPrincipled")
node_bsdf_l.inputs["Base Color"].default_value = (0.05, 0.08, 0.02, 1.0)
node_bsdf_l.inputs["Roughness"].default_value = 0.92
links_l.new(node_bsdf_l.outputs["BSDF"], node_out_l.inputs["Surface"])
terrain_obj.data.materials.append(mat_loam)

# -------------------------------------------------------------
# 2. NATURAL, ORGANIC FOLIAGE SHADER (NOT PLASTIC)
# -------------------------------------------------------------
mat_grass = bpy.data.materials.new("M_Foliage_Natural")
nodes_g = mat_grass.node_tree.nodes
links_g = mat_grass.node_tree.links
nodes_g.clear()

node_out_g = nodes_g.new("ShaderNodeOutputMaterial")
node_mix_g = nodes_g.new("ShaderNodeMixShader")
node_bsdf_g = nodes_g.new("ShaderNodeBsdfPrincipled")
node_trans_g = nodes_g.new("ShaderNodeBsdfTranslucent")

# UV coordinates (V is 0.0 at root, 1.0 at tip)
node_tc = nodes_g.new("ShaderNodeTexCoord")
node_sep_uv = nodes_g.new("ShaderNodeSeparateXYZ")
links_g.new(node_tc.outputs["UV"], node_sep_uv.inputs["Vector"])

# World position from Geometry Node for Macro Wave Banding
node_geom = nodes_g.new("ShaderNodeNewGeometry")
node_sep_world = nodes_g.new("ShaderNodeSeparateXYZ")
links_g.new(node_geom.outputs["Position"], node_sep_world.inputs["Vector"])

# Random per island for subtle organic blade-to-blade variation
node_rand = node_geom.outputs["Random Per Island"]

# Macro wave phase = 1.35 * X + 0.85 * Y
node_wx = nodes_g.new("ShaderNodeMath")
node_wx.operation = 'MULTIPLY'
node_wx.inputs[1].default_value = 1.35
links_g.new(node_sep_world.outputs["X"], node_wx.inputs[0])

node_wy = nodes_g.new("ShaderNodeMath")
node_wy.operation = 'MULTIPLY'
node_wy.inputs[1].default_value = 0.85
links_g.new(node_sep_world.outputs["Y"], node_wy.inputs[0])

node_wsum = nodes_g.new("ShaderNodeMath")
node_wsum.operation = 'ADD'
links_g.new(node_wx.outputs["Value"], node_wsum.inputs[0])
links_g.new(node_wy.outputs["Value"], node_wsum.inputs[1])

node_wsin = nodes_g.new("ShaderNodeMath")
node_wsin.operation = 'SINE'
links_g.new(node_wsum.outputs["Value"], node_wsin.inputs[0])

node_wfac = nodes_g.new("ShaderNodeMapRange")
node_wfac.inputs["From Min"].default_value = -1.0
node_wfac.inputs["From Max"].default_value = 1.0
node_wfac.inputs["To Min"].default_value = 0.0
node_wfac.inputs["To Max"].default_value = 1.0
links_g.new(node_wsin.outputs["Value"], node_wfac.inputs["Value"])

# Color Ramp 1: Wave Crest (Sunlit Warm Golden-Chartreuse Lawn)
# Extracted from reference:
# Stop 0 (Root): Deep earthy olive-ochre #2A360E (RGB: 0.165, 0.212, 0.055)
# Stop 1 (Lower): Rich pasture chlorophyll #426B14 (RGB: 0.259, 0.420, 0.078)
# Stop 2 (Upper): Warm sunlit chartreuse-lime #6E9E1C (RGB: 0.431, 0.620, 0.110)
# Stop 3 (Tip): Golden straw highlight #96B832 (RGB: 0.588, 0.722, 0.196)
node_ramp_crest = nodes_g.new("ShaderNodeValToRGB")
r_crest = node_ramp_crest.color_ramp
r_crest.interpolation = 'LINEAR'
r_crest.elements[0].position = 0.0
r_crest.elements[0].color = (0.165, 0.212, 0.055, 1.0)
r_crest.elements[1].position = 0.26
r_crest.elements[1].color = (0.259, 0.420, 0.078, 1.0)
elem_c2 = r_crest.elements.new(0.76)
elem_c2.color = (0.431, 0.620, 0.110, 1.0)
elem_c3 = r_crest.elements.new(1.0)
elem_c3.color = (0.588, 0.722, 0.196, 1.0)
links_g.new(node_sep_uv.outputs["Y"], node_ramp_crest.inputs["Fac"])

# Color Ramp 2: Wave Trough (Deep Mossy Emerald Meadow)
# Stop 0 (Root): Dark organic loam #182208 (RGB: 0.094, 0.133, 0.031)
# Stop 1 (Lower): Deep emerald lawn #2C4A10 (RGB: 0.173, 0.290, 0.063)
# Stop 2 (Upper): Lush olive meadow #466E16 (RGB: 0.275, 0.431, 0.086)
# Stop 3 (Tip): Natural green tip #608820 (RGB: 0.376, 0.533, 0.125)
node_ramp_trough = nodes_g.new("ShaderNodeValToRGB")
r_trough = node_ramp_trough.color_ramp
r_trough.interpolation = 'LINEAR'
r_trough.elements[0].position = 0.0
r_trough.elements[0].color = (0.094, 0.133, 0.031, 1.0)
r_trough.elements[1].position = 0.28
r_trough.elements[1].color = (0.173, 0.290, 0.063, 1.0)
elem_t2 = r_trough.elements.new(0.80)
elem_t2.color = (0.275, 0.431, 0.086, 1.0)
elem_t3 = r_trough.elements.new(1.0)
elem_t3.color = (0.376, 0.533, 0.125, 1.0)
links_g.new(node_sep_uv.outputs["Y"], node_ramp_trough.inputs["Fac"])

# Mix Crest and Trough based on world wave
node_mix_col = nodes_g.new("ShaderNodeMix")
node_mix_col.data_type = 'RGBA'
links_g.new(node_wfac.outputs["Result"], node_mix_col.inputs[0])
links_g.new(node_ramp_trough.outputs["Color"], node_mix_col.inputs[6])
links_g.new(node_ramp_crest.outputs["Color"], node_mix_col.inputs[7])

# Natural plant cuticular roughness & dielectric specular (eliminates plastic look)
links_g.new(node_mix_col.outputs[2], node_bsdf_g.inputs["Base Color"])
node_bsdf_g.inputs["Roughness"].default_value = 0.46 # Soft matte organic sheen
node_bsdf_g.inputs["Specular IOR Level"].default_value = 0.44

# Translucent BSDF with warm natural chartreuse #76A81C (RGB: 0.463, 0.659, 0.110)
node_trans_g.inputs["Color"].default_value = (0.463, 0.659, 0.110, 1.0)

# Mix Translucent: 0.32 for realistic thin-walled plant transmission
node_mix_g.inputs["Fac"].default_value = 0.32
links_g.new(node_bsdf_g.outputs["BSDF"], node_mix_g.inputs[1])
links_g.new(node_trans_g.outputs["BSDF"], node_mix_g.inputs[2])
links_g.new(node_mix_g.outputs["Shader"], node_out_g.inputs["Surface"])

# -------------------------------------------------------------
# 3. BOTANICAL GRASS TUFTS & SEED PLUMES
# -------------------------------------------------------------
def create_grass_tuft_with_uv(name, num_blades=7, is_seed_head=False):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    random.seed(100 + hash(name) % 5000)
    
    for b in range(num_blades):
        angle = (b / num_blades) * math.pi * 2.0 + random.uniform(-0.25, 0.25)
        h = random.uniform(0.13, 0.17) if not is_seed_head else random.uniform(0.18, 0.24)
        w_base = random.uniform(0.0024, 0.0034)
        curl_y = random.uniform(0.025, 0.055)
        curl_x = random.uniform(-0.015, 0.015)
        v_fold = 0.00045
        
        segments = 3
        verts_l, verts_m, verts_r = [], [], []
        ca, sa = math.cos(angle), math.sin(angle)
        base_x = random.uniform(-0.004, 0.004)
        base_y = random.uniform(-0.004, 0.004)
        
        for i in range(segments + 1):
            t = i / segments
            y_c = curl_y * (t ** 2)
            x_c = curl_x * (t ** 1.8)
            z_c = h * t * (1.0 - 0.05 * t)
            w = w_base * (1.0 - 0.88 * (t ** 1.4))
            
            lx_l, ly_l = x_c - w * 0.5, y_c + v_fold
            lx_m, ly_m = x_c, y_c - v_fold
            lx_r, ly_r = x_c + w * 0.5, y_c + v_fold
            
            gx_l = base_x + lx_l * ca - ly_l * sa
            gy_l = base_y + lx_l * sa + ly_l * ca
            gx_m = base_x + lx_m * ca - ly_m * sa
            gy_m = base_y + lx_m * sa + ly_m * ca
            gx_r = base_x + lx_r * ca - ly_r * sa
            gy_r = base_y + lx_r * sa + ly_r * ca
            
            verts_l.append(bm.verts.new((gx_l, gy_l, z_c)))
            verts_m.append(bm.verts.new((gx_m, gy_m, z_c)))
            verts_r.append(bm.verts.new((gx_r, gy_r, z_c)))
            
        for i in range(segments):
            t0 = i / segments
            t1 = (i + 1) / segments
            
            f_l = bm.faces.new([verts_l[i], verts_m[i], verts_m[i+1], verts_l[i+1]])
            for loop in f_l.loops:
                v = loop.vert
                v_t = t0 if v in (verts_l[i], verts_m[i]) else t1
                u_coord = 0.0 if v in (verts_l[i], verts_l[i+1]) else 0.5
                loop[uv_layer].uv = (u_coord, v_t)
                
            f_r = bm.faces.new([verts_m[i], verts_r[i], verts_r[i+1], verts_m[i+1]])
            for loop in f_r.loops:
                v = loop.vert
                v_t = t0 if v in (verts_m[i], verts_r[i]) else t1
                u_coord = 0.5 if v in (verts_m[i], verts_m[i+1]) else 1.0
                loop[uv_layer].uv = (u_coord, v_t)
                
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return mesh

for i in range(7):
    is_seed = (i == 6)
    m = create_grass_tuft_with_uv(f"GrassTuft_{i+1}", num_blades=random.randint(6, 8), is_seed_head=is_seed)
    obj = bpy.data.objects.new(f"GrassTuft_{i+1}", m)
    obj.data.materials.append(mat_grass)
    col_assets.objects.link(obj)

# -------------------------------------------------------------
# 4. GEOMETRY NODES: COMBED WAVE ORIENTATION
# -------------------------------------------------------------
gn_mod = terrain_obj.modifiers.new("GN_Meadow_Grass", 'NODES')
gn_tree = bpy.data.node_groups.new("GN_Meadow_Grass_Tree", 'GeometryNodeTree')
gn_mod.node_group = gn_tree

gn_tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
gn_tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

gn_nodes = gn_tree.nodes
gn_links = gn_tree.links

n_in = gn_nodes.new("NodeGroupInput")
n_out = gn_nodes.new("NodeGroupOutput")

n_dist = gn_nodes.new("GeometryNodeDistributePointsOnFaces")
n_dist.distribute_method = 'RANDOM'
n_dist.inputs["Density"].default_value = 350.0

n_pos = gn_nodes.new("GeometryNodeInputPosition")
n_sep_pos = gn_nodes.new("ShaderNodeSeparateXYZ")
gn_links.new(n_pos.outputs["Position"], n_sep_pos.inputs["Vector"])

n_math_x = gn_nodes.new("ShaderNodeMath")
n_math_x.operation = 'MULTIPLY'
n_math_x.inputs[1].default_value = 1.35
gn_links.new(n_sep_pos.outputs["X"], n_math_x.inputs[0])

n_math_y = gn_nodes.new("ShaderNodeMath")
n_math_y.operation = 'MULTIPLY'
n_math_y.inputs[1].default_value = 0.85
gn_links.new(n_sep_pos.outputs["Y"], n_math_y.inputs[0])

n_math_sum = gn_nodes.new("ShaderNodeMath")
n_math_sum.operation = 'ADD'
gn_links.new(n_math_x.outputs["Value"], n_math_sum.inputs[0])
gn_links.new(n_math_y.outputs["Value"], n_math_sum.inputs[1])

n_math_sin = gn_nodes.new("ShaderNodeMath")
n_math_sin.operation = 'SINE'
gn_links.new(n_math_sum.outputs["Value"], n_math_sin.inputs[0])

# Tilt angle oscillation: base tilt 0.50 rad (~29 deg) +/- 0.38 rad (~22 deg)
n_math_tilt = gn_nodes.new("ShaderNodeMath")
n_math_tilt.operation = 'MULTIPLY_ADD'
n_math_tilt.inputs[1].default_value = 0.38
n_math_tilt.inputs[2].default_value = 0.50
gn_links.new(n_math_sin.outputs["Value"], n_math_tilt.inputs[0])

n_math_yaw = gn_nodes.new("ShaderNodeMath")
n_math_yaw.operation = 'MULTIPLY_ADD'
n_math_yaw.inputs[1].default_value = 0.32
n_math_yaw.inputs[2].default_value = 0.75
gn_links.new(n_math_sin.outputs["Value"], n_math_yaw.inputs[0])

n_comb_rot = gn_nodes.new("ShaderNodeCombineXYZ")
gn_links.new(n_math_tilt.outputs["Value"], n_comb_rot.inputs["X"])
n_comb_rot.inputs["Y"].default_value = 0.12
gn_links.new(n_math_yaw.outputs["Value"], n_comb_rot.inputs["Z"])

n_norm = gn_nodes.new("GeometryNodeInputNormal")
n_align = gn_nodes.new("FunctionNodeAlignEulerToVector")
n_align.axis = 'Z'
gn_links.new(n_norm.outputs["Normal"], n_align.inputs["Vector"])

n_rot_inst = gn_nodes.new("FunctionNodeRotateEuler")
n_rot_inst.space = 'LOCAL'
gn_links.new(n_align.outputs["Rotation"], n_rot_inst.inputs["Rotation"])
gn_links.new(n_comb_rot.outputs["Vector"], n_rot_inst.inputs["Rotate By"])

n_inst = gn_nodes.new("GeometryNodeInstanceOnPoints")
n_col = gn_nodes.new("GeometryNodeCollectionInfo")
n_col.inputs["Collection"].default_value = col_assets
n_col.inputs["Separate Children"].default_value = True
n_col.inputs["Reset Children"].default_value = True
n_inst.inputs["Pick Instance"].default_value = True

gn_links.new(n_in.outputs["Geometry"], n_dist.inputs["Mesh"])
gn_links.new(n_dist.outputs["Points"], n_inst.inputs["Points"])
gn_links.new(n_col.outputs["Instances"], n_inst.inputs["Instance"])
gn_links.new(n_rot_inst.outputs["Rotation"], n_inst.inputs["Rotation"])

n_rand_scale = gn_nodes.new("FunctionNodeRandomValue")
n_rand_scale.data_type = 'FLOAT'
n_rand_scale.inputs["Min"].default_value = 0.95
n_rand_scale.inputs["Max"].default_value = 1.35
gn_links.new(n_rand_scale.outputs["Value"], n_inst.inputs["Scale"])

n_join = gn_nodes.new("GeometryNodeJoinGeometry")
gn_links.new(n_in.outputs["Geometry"], n_join.inputs["Geometry"])
gn_links.new(n_inst.outputs["Instances"], n_join.inputs["Geometry"])
gn_links.new(n_join.outputs["Geometry"], n_out.inputs["Geometry"])

# -------------------------------------------------------------
# 5. DEEP COBALT RAYLEIGH SKY DOME WITH REALISTIC CIRRUS
# -------------------------------------------------------------
bpy.ops.mesh.primitive_uv_sphere_add(radius=900.0, segments=64, ring_count=32, location=(0, 0, 0))
sky_dome = bpy.context.active_object
sky_dome.name = "SkyDome"
col_sky.objects.link(sky_dome)
bpy.context.scene.collection.objects.unlink(sky_dome)

bm_sky = bmesh.new()
bm_sky.from_mesh(sky_dome.data)
bmesh.ops.reverse_faces(bm_sky, faces=bm_sky.faces)
bm_sky.to_mesh(sky_dome.data)
bm_sky.free()

for poly in sky_dome.data.polygons:
    poly.use_smooth = True

mat_sky = bpy.data.materials.new("M_Cirrus_DeepCobalt")
nodes_s = mat_sky.node_tree.nodes
links_s = mat_sky.node_tree.links
nodes_s.clear()

node_out_s = nodes_s.new("ShaderNodeOutputMaterial")
node_emit_s = nodes_s.new("ShaderNodeEmission")
node_emit_s.inputs["Strength"].default_value = 1.12

# Tex coord Object coords
node_tc_s = nodes_s.new("ShaderNodeTexCoord")
node_sep_s = nodes_s.new("ShaderNodeSeparateXYZ")
links_s.new(node_tc_s.outputs["Object"], node_sep_s.inputs["Vector"])

# Rayleigh Gradient mapped to elevation Z
# Deep saturated rich cobalt blue at zenith, bright cyan at horizon
node_map_z = nodes_s.new("ShaderNodeMapRange")
node_map_z.inputs["From Min"].default_value = 0.0
node_map_z.inputs["From Max"].default_value = 850.0
node_map_z.inputs["To Min"].default_value = 0.0
node_map_z.inputs["To Max"].default_value = 1.0
links_s.new(node_sep_s.outputs["Z"], node_map_z.inputs["Value"])

node_ramp_sky = nodes_s.new("ShaderNodeValToRGB")
r_sky = node_ramp_sky.color_ramp
r_sky.interpolation = 'EASE'
# Stop 0 (Horizon): Luminous Cyan-Blue #3894EE RGB(0.22, 0.58, 0.93)
r_sky.elements[0].position = 0.0
r_sky.elements[0].color = (0.220, 0.580, 0.933, 1.0)
# Stop 1 (Mid): Deep Saturated Azure #0E56D0 RGB(0.055, 0.337, 0.816)
r_sky.elements[1].position = 0.35
r_sky.elements[1].color = (0.055, 0.337, 0.816, 1.0)
# Stop 2 (Zenith): Deep Rich Cobalt / Navy #041E7A RGB(0.016, 0.118, 0.478)
elem_zenith = r_sky.elements.new(0.92)
elem_zenith.color = (0.016, 0.118, 0.478, 1.0)
links_s.new(node_map_z.outputs["Result"], node_ramp_sky.inputs["Fac"])

# Cirrus Clouds Mapping (delicate horizontally sheared filaments)
node_map_cirrus = nodes_s.new("ShaderNodeMapping")
node_map_cirrus.vector_type = 'POINT'
node_map_cirrus.inputs["Scale"].default_value = (0.0015, 0.0030, 0.022)
node_map_cirrus.inputs["Location"].default_value = (50.0, 150.0, 0.0)
links_s.new(node_tc_s.outputs["Object"], node_map_cirrus.inputs["Vector"])

node_noise_cirrus1 = nodes_s.new("ShaderNodeTexNoise")
node_noise_cirrus1.inputs["Scale"].default_value = 2.8
node_noise_cirrus1.inputs["Detail"].default_value = 8.0
node_noise_cirrus1.inputs["Roughness"].default_value = 0.58
node_noise_cirrus1.inputs["Distortion"].default_value = 2.2
links_s.new(node_map_cirrus.outputs["Vector"], node_noise_cirrus1.inputs["Vector"])

# Cloud color ramp with soft feathered alpha
node_ramp_cloud = nodes_s.new("ShaderNodeValToRGB")
r_c = node_ramp_cloud.color_ramp
r_c.interpolation = 'LINEAR'
r_c.elements[0].position = 0.50
r_c.elements[0].color = (0.0, 0.0, 0.0, 0.0)
r_c.elements[1].position = 0.74
r_c.elements[1].color = (1.0, 1.0, 1.0, 0.92)
links_s.new(node_noise_cirrus1.outputs["Fac"], node_ramp_cloud.inputs["Fac"])

node_cloud_zmask = nodes_s.new("ShaderNodeMapRange")
node_cloud_zmask.inputs["From Min"].default_value = 90.0
node_cloud_zmask.inputs["From Max"].default_value = 340.0
node_cloud_zmask.inputs["To Min"].default_value = 0.0
node_cloud_zmask.inputs["To Max"].default_value = 1.0
links_s.new(node_sep_s.outputs["Z"], node_cloud_zmask.inputs["Value"])

node_cloud_fac = nodes_s.new("ShaderNodeMath")
node_cloud_fac.operation = 'MULTIPLY'
links_s.new(node_ramp_cloud.outputs["Color"], node_cloud_fac.inputs[0])
links_s.new(node_cloud_zmask.outputs["Result"], node_cloud_fac.inputs[1])

# Mix sky Rayleigh with pure white cirrus
node_mix_sky = nodes_s.new("ShaderNodeMix")
node_mix_sky.data_type = 'RGBA'
node_mix_sky.inputs[7].default_value = (1.0, 1.0, 1.0, 1.0)
links_s.new(node_cloud_fac.outputs["Value"], node_mix_sky.inputs[0])
links_s.new(node_ramp_sky.outputs["Color"], node_mix_sky.inputs[6])

links_s.new(node_mix_sky.outputs[2], node_emit_s.inputs["Color"])
links_s.new(node_emit_s.outputs["Emission"], node_out_s.inputs["Surface"])

sky_dome.data.materials.append(mat_sky)

# -------------------------------------------------------------
# 6. CAMERA SETUP (62% HILL, 38% SKY)
# -------------------------------------------------------------
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 45.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 20.25

cam_obj = bpy.data.objects.new("MainCamera", cam_data)
bpy.context.scene.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_pos_x = 0.0
cam_pos_y = -14.0
cam_pos_z = get_terrain_elevation(cam_pos_x, cam_pos_y) + 1.65
cam_obj.location = (cam_pos_x, cam_pos_y, cam_pos_z)

target_x = 4.0
target_y = 14.5
target_z = get_terrain_elevation(target_x, target_y) - 2.1

dir_vec = mathutils.Vector((target_x, target_y, target_z)) - cam_obj.location
rot_quat = dir_vec.to_track_quat('-Z', 'Y')
cam_obj.rotation_euler = rot_quat.to_euler()

# -------------------------------------------------------------
# 7. SUNLIGHT & WORLD SETUP
# -------------------------------------------------------------
sun_data = bpy.data.lights.new("KeySun", type='SUN')
sun_data.energy = 5.6
sun_data.color = (1.0, 0.98, 0.92) # 5600K clean daylight
sun_data.angle = math.radians(0.54)

sun_obj = bpy.data.objects.new("KeySun", sun_data)
col_lights.objects.link(sun_obj)

elev = math.radians(44.5)
azim = math.radians(238.0)
sun_dir = mathutils.Vector((
    math.cos(elev) * math.sin(azim),
    math.cos(elev) * math.cos(azim),
    -math.sin(elev)
))
sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()

world = bpy.data.worlds.new("SkyWorld")
scene.world = world
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs["Color"].default_value = (0.08, 0.32, 0.85, 1.0)
    bg_node.inputs["Strength"].default_value = 0.80

print(f"Build took {time.time() - t_start:.2f}s. Rendering realistic preview...")
scene.render.filepath = os.path.abspath("test_perfect_realistic.png")
bpy.ops.render.render(write_still=True)
print(f"Total time: {time.time() - t_start:.2f}s. Saved to test_perfect_realistic.png")
