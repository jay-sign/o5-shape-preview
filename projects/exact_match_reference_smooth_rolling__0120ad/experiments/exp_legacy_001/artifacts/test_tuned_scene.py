import bpy
import bmesh
import math
import mathutils
import os
import random
import time

t_start = time.time()
print("Starting tuned scene build...")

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

# Collections
col_terrain = bpy.data.collections.new("ENV_TERRAIN")
col_assets = bpy.data.collections.new("ENV_GRASS_ASSETS")
col_lights = bpy.data.collections.new("ENV_LIGHTING")

bpy.context.scene.collection.children.link(col_terrain)
bpy.context.scene.collection.children.link(col_assets)
bpy.context.scene.collection.children.link(col_lights)

col_assets.hide_render = True
col_assets.hide_viewport = True

# -------------------------------------------------------------
# 1. TERRAIN ELEVATION (EXACT MATCH TO REFERENCE SILHOUETTE & SWALES)
# -------------------------------------------------------------
def get_terrain_elevation(x, y):
    # Primary knoll centered at (X = 14.0, Y = 15.5)
    dx_knoll = (x - 14.0) / 24.0
    dy_knoll = (y - 15.5) / 24.0
    r2_knoll = dx_knoll**2 + dy_knoll**2
    knoll = 20.6 * math.exp(-0.72 * r2_knoll)
    
    # Left ridge extension (gradual falloff to the left)
    dx_ridge = (x + 16.0) / 38.0
    dy_ridge = (y - 13.5) / 20.0
    r2_ridge = dx_ridge**2 + dy_ridge**2
    ridge_left = 13.8 * math.exp(-0.62 * r2_ridge)
    
    # Base ramp
    y_norm = (y + 16.0) / 32.0
    t_slope = max(0.0, min(1.0, y_norm))
    base_ramp = (t_slope ** 1.35) * 7.2
    
    # Rolling swales across the hillside face
    # Subtle undulating ridges and hollows matching the reference
    swale1 = 1.25 * math.sin(x * 0.16 + y * 0.11 + 0.5)
    swale2 = 0.65 * math.cos(x * 0.24 - y * 0.16 + 1.2)
    left_dip = -1.80 * math.exp(-(((x + 8.0)/11.0)**2 + ((y - 0.5)/9.0)**2))
    right_swell = 1.50 * math.exp(-(((x - 2.5)/13.0)**2 + ((y - 0.5)/10.0)**2))
    
    # Foreground roll (bottom left swell)
    fg_swell = 0.85 * math.exp(-(((x + 10.0)/8.0)**2 + ((y + 10.0)/6.0)**2))
    
    face_factor = math.exp(-((y - 0.0)/16.0)**2)
    return knoll + ridge_left + base_ramp + (swale1 + swale2 + left_dip + right_swell + fg_swell) * face_factor

# Build terrain
grid_x = 160
grid_y = 120
min_x, max_x = -38.0, 38.0
min_y, max_y = -18.0, 28.0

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

# Dark Soil Substrate (no light leaks)
mat_loam = bpy.data.materials.new("M_Loam_Thatch")
nodes_l = mat_loam.node_tree.nodes
links_l = mat_loam.node_tree.links
nodes_l.clear()
node_out_l = nodes_l.new("ShaderNodeOutputMaterial")
node_bsdf_l = nodes_l.new("ShaderNodeBsdfPrincipled")
node_bsdf_l.inputs["Base Color"].default_value = (0.06, 0.09, 0.02, 1.0)
node_bsdf_l.inputs["Roughness"].default_value = 0.92
links_l.new(node_bsdf_l.outputs["BSDF"], node_out_l.inputs["Surface"])
terrain_obj.data.materials.append(mat_loam)

# -------------------------------------------------------------
# 2. VIBRANT BOTANICAL GRASS SHADER (FUJI VELVIA 50)
# -------------------------------------------------------------
mat_grass = bpy.data.materials.new("M_Foliage_Velvia")
nodes_g = mat_grass.node_tree.nodes
links_g = mat_grass.node_tree.links
nodes_g.clear()

node_out_g = nodes_g.new("ShaderNodeOutputMaterial")
node_mix_g = nodes_g.new("ShaderNodeMixShader")
node_bsdf_g = nodes_g.new("ShaderNodeBsdfPrincipled")
node_trans_g = nodes_g.new("ShaderNodeBsdfTranslucent")

# UV coordinates for blade root-to-tip gradient (V)
node_tc = nodes_g.new("ShaderNodeTexCoord")
node_sep_uv = nodes_g.new("ShaderNodeSeparateXYZ")
links_g.new(node_tc.outputs["UV"], node_sep_uv.inputs["Vector"])

# Geometry world position for wave pattern
node_geom = nodes_g.new("ShaderNodeNewGeometry")
node_sep_world = nodes_g.new("ShaderNodeSeparateXYZ")
links_g.new(node_geom.outputs["Position"], node_sep_world.inputs["Vector"])

# Wave phase calculation:
# Wave direction: 2.2 * Y + 1.1 * X (wavy bands across slope)
node_wx = nodes_g.new("ShaderNodeMath")
node_wx.operation = 'MULTIPLY'
node_wx.inputs[1].default_value = 1.10
links_g.new(node_sep_world.outputs["X"], node_wx.inputs[0])

node_wy = nodes_g.new("ShaderNodeMath")
node_wy.operation = 'MULTIPLY'
node_wy.inputs[1].default_value = 2.20
links_g.new(node_sep_world.outputs["Y"], node_wy.inputs[0])

node_wsum = nodes_g.new("ShaderNodeMath")
node_wsum.operation = 'ADD'
links_g.new(node_wx.outputs["Value"], node_wsum.inputs[0])
links_g.new(node_wy.outputs["Value"], node_wsum.inputs[1])

# Add subtle organic noise distortion to the waves
node_wnoise = nodes_g.new("ShaderNodeTexNoise")
node_wnoise.inputs["Scale"].default_value = 0.35
node_wnoise.inputs["Detail"].default_value = 2.0
links_g.new(node_geom.outputs["Position"], node_wnoise.inputs["Vector"])

node_wnoise_scale = nodes_g.new("ShaderNodeMath")
node_wnoise_scale.operation = 'MULTIPLY'
node_wnoise_scale.inputs[1].default_value = 1.80
links_g.new(node_wnoise.outputs["Fac"], node_wnoise_scale.inputs[0])

node_wphase = nodes_g.new("ShaderNodeMath")
node_wphase.operation = 'ADD'
links_g.new(node_wsum.outputs["Value"], node_wphase.inputs[0])
links_g.new(node_wnoise_scale.outputs["Value"], node_wphase.inputs[1])

node_wsin = nodes_g.new("ShaderNodeMath")
node_wsin.operation = 'SINE'
links_g.new(node_wphase.outputs["Value"], node_wsin.inputs[0])

node_wfac = nodes_g.new("ShaderNodeMapRange")
node_wfac.inputs["From Min"].default_value = -1.0
node_wfac.inputs["From Max"].default_value = 1.0
node_wfac.inputs["To Min"].default_value = 0.0
node_wfac.inputs["To Max"].default_value = 1.0
links_g.new(node_wsin.outputs["Value"], node_wfac.inputs["Value"])

# Color Ramp 1: Wave Crest (Warm Sunlit Chartreuse / Golden-Lime)
node_ramp_crest = nodes_g.new("ShaderNodeValToRGB")
r_crest = node_ramp_crest.color_ramp
r_crest.interpolation = 'LINEAR'
# Stop 0 (Root): Olive
r_crest.elements[0].position = 0.0
r_crest.elements[0].color = (0.16, 0.22, 0.04, 1.0)
# Stop 1 (Lower): Warm chlorophyll
r_crest.elements[1].position = 0.22
r_crest.elements[1].color = (0.36, 0.55, 0.08, 1.0)
# Stop 2 (Upper): Vivid sunlit chartreuse
elem_c2 = r_crest.elements.new(0.72)
elem_c2.color = (0.60, 0.80, 0.11, 1.0)
# Stop 3 (Tip): Golden straw highlight
elem_c3 = r_crest.elements.new(1.0)
elem_c3.color = (0.80, 0.92, 0.24, 1.0)
links_g.new(node_sep_uv.outputs["Y"], node_ramp_crest.inputs["Fac"])

# Color Ramp 2: Wave Trough (Deep Emerald / Olive Pasture)
node_ramp_trough = nodes_g.new("ShaderNodeValToRGB")
r_trough = node_ramp_trough.color_ramp
r_trough.interpolation = 'LINEAR'
# Stop 0 (Root): Deep organic olive
r_trough.elements[0].position = 0.0
r_trough.elements[0].color = (0.10, 0.14, 0.025, 1.0)
# Stop 1 (Lower): Emerald lawn
r_trough.elements[1].position = 0.28
r_trough.elements[1].color = (0.22, 0.38, 0.06, 1.0)
# Stop 2 (Upper): Olive meadow
elem_t2 = r_trough.elements.new(0.78)
elem_t2.color = (0.38, 0.54, 0.08, 1.0)
# Stop 3 (Tip): Chartreuse tip
elem_t3 = r_trough.elements.new(1.0)
elem_t3.color = (0.54, 0.68, 0.12, 1.0)
links_g.new(node_sep_uv.outputs["Y"], node_ramp_trough.inputs["Fac"])

# Mix Crest and Trough based on wave factor
node_mix_col = nodes_g.new("ShaderNodeMix")
node_mix_col.data_type = 'RGBA'
links_g.new(node_wfac.outputs["Result"], node_mix_col.inputs[0])
links_g.new(node_ramp_trough.outputs["Color"], node_mix_col.inputs[6])
links_g.new(node_ramp_crest.outputs["Color"], node_mix_col.inputs[7])

links_g.new(node_mix_col.outputs[2], node_bsdf_g.inputs["Base Color"])
node_bsdf_g.inputs["Roughness"].default_value = 0.35
node_bsdf_g.inputs["Specular IOR Level"].default_value = 0.52

# Translucent BSDF with vivid glowing chartreuse
node_trans_g.inputs["Color"].default_value = (0.56, 0.80, 0.11, 1.0)

# Mix Translucent: 0.38
node_mix_g.inputs["Fac"].default_value = 0.38
links_g.new(node_bsdf_g.outputs["BSDF"], node_mix_g.inputs[1])
links_g.new(node_trans_g.outputs["BSDF"], node_mix_g.inputs[2])
links_g.new(node_mix_g.outputs["Shader"], node_out_g.inputs["Surface"])

# -------------------------------------------------------------
# 3. BOTANICAL GRASS BLADES & SEED PLUMES
# -------------------------------------------------------------
def create_grass_tuft_with_uv(name, num_blades=7, is_seed_head=False):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    random.seed(100 + hash(name) % 5000)
    
    for b in range(num_blades):
        angle = (b / num_blades) * math.pi * 2.0 + random.uniform(-0.25, 0.25)
        h = random.uniform(0.11, 0.15) if not is_seed_head else random.uniform(0.16, 0.21)
        w_base = random.uniform(0.0020, 0.0028)
        curl_y = random.uniform(0.022, 0.045)
        curl_x = random.uniform(-0.010, 0.010)
        v_fold = 0.00035
        
        segments = 3
        verts_l, verts_m, verts_r = [], [], []
        ca, sa = math.cos(angle), math.sin(angle)
        base_x = random.uniform(-0.003, 0.003)
        base_y = random.uniform(-0.003, 0.003)
        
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
                u_coord = 0.5 if v in (verts_m[i], verts_r[i]) else 1.0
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
n_dist.inputs["Density"].default_value = 380.0

n_pos = gn_nodes.new("GeometryNodeInputPosition")
n_sep_pos = gn_nodes.new("ShaderNodeSeparateXYZ")
gn_links.new(n_pos.outputs["Position"], n_sep_pos.inputs["Vector"])

# Wave calculation in Geometry Nodes matching the shader
n_math_x = gn_nodes.new("ShaderNodeMath")
n_math_x.operation = 'MULTIPLY'
n_math_x.inputs[1].default_value = 1.10
gn_links.new(n_sep_pos.outputs["X"], n_math_x.inputs[0])

n_math_y = gn_nodes.new("ShaderNodeMath")
n_math_y.operation = 'MULTIPLY'
n_math_y.inputs[1].default_value = 2.20
gn_links.new(n_sep_pos.outputs["Y"], n_math_y.inputs[0])

n_math_sum = gn_nodes.new("ShaderNodeMath")
n_math_sum.operation = 'ADD'
gn_links.new(n_math_x.outputs["Value"], n_math_sum.inputs[0])
gn_links.new(n_math_y.outputs["Value"], n_math_sum.inputs[1])

n_math_sin = gn_nodes.new("ShaderNodeMath")
n_math_sin.operation = 'SINE'
gn_links.new(n_math_sum.outputs["Value"], n_math_sin.inputs[0])

# Tilt angle oscillation: base tilt 0.45 rad +/- 0.38 rad
n_math_tilt = gn_nodes.new("ShaderNodeMath")
n_math_tilt.operation = 'MULTIPLY_ADD'
n_math_tilt.inputs[1].default_value = 0.38
n_math_tilt.inputs[2].default_value = 0.45
gn_links.new(n_math_sin.outputs["Value"], n_math_tilt.inputs[0])

n_math_yaw = gn_nodes.new("ShaderNodeMath")
n_math_yaw.operation = 'MULTIPLY_ADD'
n_math_yaw.inputs[1].default_value = 0.35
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
n_rand_scale.inputs["Min"].default_value = 0.90
n_rand_scale.inputs["Max"].default_value = 1.30
gn_links.new(n_rand_scale.outputs["Value"], n_inst.inputs["Scale"])

n_join = gn_nodes.new("GeometryNodeJoinGeometry")
gn_links.new(n_in.outputs["Geometry"], n_join.inputs["Geometry"])
gn_links.new(n_inst.outputs["Instances"], n_join.inputs["Geometry"])
gn_links.new(n_join.outputs["Geometry"], n_out.inputs["Geometry"])

# -------------------------------------------------------------
# 5. REAL PHOTOREALISTIC SKY TEXTURE SETUP & PACKING
# -------------------------------------------------------------
sky_image_path = os.path.abspath("sky_photoreal_clean.png")
sky_img = bpy.data.images.load(sky_image_path)
sky_img.pack()

# Setup World Shader using Window coordinates for exact camera view match
world = bpy.data.worlds.new("SkyWorld_Photoreal")
scene.world = world
nodes_w = world.node_tree.nodes
links_w = world.node_tree.links
nodes_w.clear()

node_w_out = nodes_w.new("ShaderNodeOutputMaterial")
node_w_bg = nodes_w.new("ShaderNodeBackground")
node_w_bg.inputs["Strength"].default_value = 1.05

node_w_tc = nodes_w.new("ShaderNodeTexCoord")
node_w_tex = nodes_w.new("ShaderNodeTexImage")
node_w_tex.image = sky_img
node_w_tex.interpolation = 'Smart'
node_w_tex.extension = 'EXTEND'

links_w.new(node_w_tc.outputs["Window"], node_w_tex.inputs["Vector"])
links_w.new(node_w_tex.outputs["Color"], node_w_bg.inputs["Color"])
links_w.new(node_w_bg.outputs["Background"], node_w_out.inputs["Surface"])

# -------------------------------------------------------------
# 6. CAMERA SETUP: EXACT FRAMING (62% HILL, 38% SKY)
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

# Target adjusted to lower the crest in frame (apex at ~76% height)
target_x = 4.0
target_y = 14.5
target_z = get_terrain_elevation(target_x, target_y) - 2.25

dir_vec = mathutils.Vector((target_x, target_y, target_z)) - cam_obj.location
rot_quat = dir_vec.to_track_quat('-Z', 'Y')
cam_obj.rotation_euler = rot_quat.to_euler()

# -------------------------------------------------------------
# 7. SUNLIGHT & ILLUMINATION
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

# Pack all external files
bpy.ops.file.pack_all()

# Render test image
scene.render.filepath = os.path.abspath("test_tuned_render.png")
bpy.ops.render.render(write_still=True)
print(f"Tuned build rendered in {time.time() - t_start:.2f}s")
