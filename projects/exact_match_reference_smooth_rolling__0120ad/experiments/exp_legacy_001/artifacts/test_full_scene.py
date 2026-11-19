import bpy
import bmesh
import math
import mathutils
import os
import random

# Clean scene
bpy.ops.wm.read_homefile(use_empty=True)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.25

# -------------------------------------------------------------
# 1. COLLECTIONS SETUP
# -------------------------------------------------------------
col_terrain = bpy.data.collections.new("ENV_TERRAIN")
col_veg = bpy.data.collections.new("ENV_VEGETATION")
col_assets = bpy.data.collections.new("ENV_GRASS_ASSETS")
col_sky = bpy.data.collections.new("ENV_SKY")
col_lights = bpy.data.collections.new("ENV_LIGHTING")

bpy.context.scene.collection.children.link(col_terrain)
bpy.context.scene.collection.children.link(col_veg)
bpy.context.scene.collection.children.link(col_assets)
bpy.context.scene.collection.children.link(col_sky)
bpy.context.scene.collection.children.link(col_lights)

# Hide prototype assets from direct render
col_assets.hide_render = True
col_assets.hide_viewport = True

# -------------------------------------------------------------
# 2. TERRAIN ELEVATION FUNCTION
# -------------------------------------------------------------
def get_terrain_elevation(x, y):
    """
    Continuous single-source authority elevation function Z(x, y).
    Creates the iconic rolling green hill:
    - Primary knoll / dome at (X = 13.5, Y = 15.0)
    - Gentle ridge extending to the left horizon
    - Natural sigmoid rise along the line of sight
    - Meso-scale drainage swales and rolls
    """
    # 1. Primary Hill Dome / Knoll
    dx_knoll = (x - 13.0) / 23.0
    dy_knoll = (y - 14.5) / 24.0
    r2_knoll = dx_knoll**2 + dy_knoll**2
    knoll = 21.8 * math.exp(-0.72 * r2_knoll)
    
    # 2. Ridge extending to the left horizon
    dx_ridge = (x + 14.0) / 38.0
    dy_ridge = (y - 12.5) / 19.0
    r2_ridge = dx_ridge**2 + dy_ridge**2
    ridge_left = 15.2 * math.exp(-0.62 * r2_ridge)
    
    # 3. Base slope rising from front (y = -15) to midground (y = 10)
    y_norm = (y + 16.0) / 32.0
    t_slope = max(0.0, min(1.0, y_norm))
    base_ramp = (t_slope ** 1.45) * 8.2
    
    # 4. Swales / undulating rolls across the slope
    swale1 = 0.85 * math.sin(x * 0.13 + y * 0.085 + 0.4)
    swale2 = 0.45 * math.cos(x * 0.21 - y * 0.14 + 1.1)
    
    # Mid-left depression & center-right swell
    left_dip = -1.4 * math.exp(-(((x + 6.5)/11.0)**2 + ((y - 2.0)/8.5)**2))
    right_swell = 1.15 * math.exp(-(((x - 3.5)/13.0)**2 + ((y - 2.0)/10.0)**2))
    
    face_factor = math.exp(-((y - 2.0)/15.0)**2)
    
    total_z = knoll + ridge_left + base_ramp + (swale1 + swale2 + left_dip + right_swell) * face_factor
    return total_z

# -------------------------------------------------------------
# 3. BUILD TERRAIN MESH & MATERIAL
# -------------------------------------------------------------
grid_x = 240
grid_y = 240
size_x = 130.0
size_y = 75.0

bm_terrain = bmesh.new()
verts = []
for j in range(grid_y):
    y = -18.0 + (j / (grid_y - 1)) * size_y
    row = []
    for i in range(grid_x):
        x = -size_x * 0.5 + (i / (grid_x - 1)) * size_x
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

# Soil / Thatch Material for base terrain
mat_loam = bpy.data.materials.new("M_Loam_Thatch")
mat_loam.use_nodes = True
nodes_l = mat_loam.node_tree.nodes
links_l = mat_loam.node_tree.links
nodes_l.clear()

node_out_l = nodes_l.new("ShaderNodeOutputMaterial")
node_bsdf_l = nodes_l.new("ShaderNodeBsdfPrincipled")
node_bsdf_l.inputs["Base Color"].default_value = (0.08, 0.12, 0.04, 1.0) # Deep olive-black loam
node_bsdf_l.inputs["Roughness"].default_value = 0.88
links_l.new(node_bsdf_l.outputs["BSDF"], node_out_l.inputs["Surface"])

terrain_obj.data.materials.append(mat_loam)

# -------------------------------------------------------------
# 4. BOTANICAL GRASS BLADES & SHADER
# -------------------------------------------------------------
# Grass Material (Velvia foliage with translucent transmission)
mat_grass = bpy.data.materials.new("M_Foliage_Velvia")
mat_grass.use_nodes = True
nodes_g = mat_grass.node_tree.nodes
links_g = mat_grass.node_tree.links
nodes_g.clear()

node_out_g = nodes_g.new("ShaderNodeOutputMaterial")
node_mix_g = nodes_g.new("ShaderNodeMixShader")
node_bsdf_g = nodes_g.new("ShaderNodeBsdfPrincipled")
node_trans_g = nodes_g.new("ShaderNodeBsdfTranslucent")

# UV / Gradient along blade length (Z coordinate)
node_texcoord = nodes_g.new("ShaderNodeTexCoord")
node_sep_xyz = nodes_g.new("ShaderNodeSeparateXYZ")
links_g.new(node_texcoord.outputs["Generated"], node_sep_xyz.inputs["Vector"])

# 4-Stop Color Ramp for foliage gradient
node_ramp = nodes_g.new("ShaderNodeValToRGB")
ramp = node_ramp.color_ramp
ramp.interpolation = 'LINEAR'
# Stop 0: Root (Deep olive moss)
ramp.elements[0].position = 0.0
ramp.elements[0].color = (0.16, 0.22, 0.04, 1.0)
# Stop 1: Lower mid (Rich emerald)
ramp.elements[1].position = 0.30
ramp.elements[1].color = (0.24, 0.44, 0.07, 1.0)
# Stop 2: Tip (Luminous chartreuse)
elem2 = ramp.elements.new(0.82)
elem2.color = (0.46, 0.68, 0.10, 1.0)
# Stop 3: Sun highlight / Senescence
elem3 = ramp.elements.new(1.0)
elem3.color = (0.64, 0.76, 0.18, 1.0)

links_g.new(node_sep_xyz.outputs["Z"], node_ramp.inputs["Fac"])

# Connect to Principled BSDF
links_g.new(node_ramp.outputs["Color"], node_bsdf_g.inputs["Base Color"])
node_bsdf_g.inputs["Roughness"].default_value = 0.28
node_bsdf_g.inputs["Specular IOR Level"].default_value = 0.52

# Translucent BSDF (for brilliant chlorophyll transmission)
node_trans_g.inputs["Color"].default_value = (0.42, 0.72, 0.09, 1.0)

# Mix Principled (0.62) + Translucent (0.38)
node_mix_g.inputs["Fac"].default_value = 0.38
links_g.new(node_bsdf_g.outputs["BSDF"], node_mix_g.inputs[1])
links_g.new(node_trans_g.outputs["BSDF"], node_mix_g.inputs[2])
links_g.new(node_mix_g.outputs["Shader"], node_out_g.inputs["Surface"])

# Create Grass Blade Variations and Tufts
def create_grass_blade_mesh(name, height, width_base, curl_y, curl_x, v_fold_depth):
    bm = bmesh.new()
    segments = 4
    verts_l, verts_m, verts_r = [], [], []
    for i in range(segments + 1):
        t = i / segments
        y_c = curl_y * (t ** 2)
        x_c = curl_x * (t ** 1.8)
        z_c = height * t * (1.0 - 0.06 * t)
        w = width_base * (1.0 - 0.88 * (t ** 1.4))
        
        # V-fold: mid vertex indented along Y
        v_l = bm.verts.new((x_c - w * 0.5, y_c + v_fold_depth, z_c))
        v_m = bm.verts.new((x_c, y_c - v_fold_depth, z_c))
        v_r = bm.verts.new((x_c + w * 0.5, y_c + v_fold_depth, z_c))
        
        verts_l.append(v_l)
        verts_m.append(v_m)
        verts_r.append(v_r)
        
    for i in range(segments):
        bm.faces.new([verts_l[i], verts_m[i], verts_m[i+1], verts_l[i+1]])
        bm.faces.new([verts_m[i], verts_r[i], verts_r[i+1], verts_m[i+1]])
        
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return mesh

def create_grass_tuft(name, num_blades=5):
    """Creates a multi-blade tuft/clump asset with varying blade angles."""
    bm = bmesh.new()
    random.seed(42 + hash(name) % 1000)
    for b in range(num_blades):
        angle = (b / num_blades) * math.pi * 2.0 + random.uniform(-0.3, 0.3)
        h = random.uniform(0.12, 0.16)
        w_base = random.uniform(0.0022, 0.0028)
        curl_y = random.uniform(0.02, 0.045)
        curl_x = random.uniform(-0.015, 0.015)
        v_fold = 0.0004
        
        segments = 4
        verts_l, verts_m, verts_r = [], [], []
        ca, sa = math.cos(angle), math.sin(angle)
        
        # Base radial offset
        base_x = random.uniform(-0.003, 0.003)
        base_y = random.uniform(-0.003, 0.003)
        
        for i in range(segments + 1):
            t = i / segments
            y_c = curl_y * (t ** 2)
            x_c = curl_x * (t ** 1.8)
            z_c = h * t * (1.0 - 0.05 * t)
            w = w_base * (1.0 - 0.88 * (t ** 1.4))
            
            # Local blade coords
            lx_l, ly_l = x_c - w * 0.5, y_c + v_fold
            lx_m, ly_m = x_c, y_c - v_fold
            lx_r, ly_r = x_c + w * 0.5, y_c + v_fold
            
            # Rotate around tuft center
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
            bm.faces.new([verts_l[i], verts_m[i], verts_m[i+1], verts_l[i+1]])
            bm.faces.new([verts_m[i], verts_r[i], verts_r[i+1], verts_m[i+1]])
            
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return mesh

# Create 6 tuft variations
tuft_objects = []
for i in range(6):
    m = create_grass_tuft(f"GrassTuft_{i+1}", num_blades=random.randint(5, 7))
    obj = bpy.data.objects.new(f"GrassTuft_{i+1}", m)
    obj.data.materials.append(mat_grass)
    col_assets.objects.link(obj)
    tuft_objects.append(obj)

# -------------------------------------------------------------
# 5. GEOMETRY NODES FOR COMBED WAVE GRASS SCATTERING
# -------------------------------------------------------------
gn_mod = terrain_obj.modifiers.new("GN_Meadow_Grass", 'NODES')
gn_tree = bpy.data.node_groups.new("GN_Meadow_Grass_Tree", 'GeometryNodeTree')
gn_mod.node_group = gn_tree

# Sockets
gn_tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
gn_tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

gn_nodes = gn_tree.nodes
gn_links = gn_tree.links

n_in = gn_nodes.new("NodeGroupInput")
n_out = gn_nodes.new("NodeGroupOutput")

# Distribute Points on Faces
n_dist = gn_nodes.new("GeometryNodeDistributePointsOnFaces")
n_dist.distribute_method = 'POISSON'
n_dist.inputs["Density Max"].default_value = 22000.0  # 22,000 tufts/m^2 (~110,000 blades/m^2)
n_dist.inputs["Distance Min"].default_value = 0.006

# Join geometry: terrain ground + grass instances
n_join = gn_nodes.new("GeometryNodeJoinGeometry")

# Instance on points
n_inst = gn_nodes.new("GeometryNodeInstanceOnPoints")

# Collection Info
n_col = gn_nodes.new("GeometryNodeCollectionInfo")
n_col.inputs["Collection"].default_value = col_assets
n_col.inputs["Separate Children"].default_value = True
n_col.inputs["Reset Children"].default_value = True

n_inst.inputs["Pick Instance"].default_value = True

# Position input for wave calculation
n_pos = gn_nodes.new("GeometryNodeInputPosition")
n_sep_pos = gn_nodes.new("ShaderNodeSeparateXYZ")
gn_links.new(n_pos.outputs["Position"], n_sep_pos.inputs["Vector"])

# Wave calculation for combed rippling effect:
# WavePhase = 0.7 * X + 0.45 * Y
n_math_x = gn_nodes.new("ShaderNodeMath")
n_math_x.operation = 'MULTIPLY'
n_math_x.inputs[1].default_value = 0.75
gn_links.new(n_sep_pos.outputs["X"], n_math_x.inputs[0])

n_math_y = gn_nodes.new("ShaderNodeMath")
n_math_y.operation = 'MULTIPLY'
n_math_y.inputs[1].default_value = 0.45
gn_links.new(n_sep_pos.outputs["Y"], n_math_y.inputs[0])

n_math_sum = gn_nodes.new("ShaderNodeMath")
n_math_sum.operation = 'ADD'
gn_links.new(n_math_x.outputs["Value"], n_math_sum.inputs[0])
gn_links.new(n_math_y.outputs["Value"], n_math_sum.inputs[1])

# Sinusoid wave
n_math_sin = gn_nodes.new("ShaderNodeMath")
n_math_sin.operation = 'SINE'
gn_links.new(n_math_sum.outputs["Value"], n_math_sin.inputs[0])

# Tilt angle modulation: base tilt 0.35 rad (20 deg) + 0.22 rad * sin(wave)
n_math_tilt = gn_nodes.new("ShaderNodeMath")
n_math_tilt.operation = 'MULTIPLY_ADD'
n_math_tilt.inputs[1].default_value = 0.22 # Amplitude
n_math_tilt.inputs[2].default_value = 0.42 # Base tilt
gn_links.new(n_math_sin.outputs["Value"], n_math_tilt.inputs[0])

# Combine into Euler rotation
n_comb_rot = gn_nodes.new("ShaderNodeCombineXYZ")
# Base wind yaw ~ 0.6 rad (35 deg)
n_comb_rot.inputs["Z"].default_value = 0.65
gn_links.new(n_math_tilt.outputs["Value"], n_comb_rot.inputs["X"])
n_comb_rot.inputs["Y"].default_value = 0.12

# Align Euler to Vector with Normal
n_norm = gn_nodes.new("GeometryNodeInputNormal")
n_align = gn_nodes.new("FunctionNodeAlignEulerToVector")
n_align.axis = 'Z'
gn_links.new(n_norm.outputs["Normal"], n_align.inputs["Vector"])

# Rotate Euler (combining surface normal alignment and combed wave tilt)
n_rot_inst = gn_nodes.new("FunctionNodeRotateEuler")
n_rot_inst.space = 'LOCAL'
gn_links.new(n_align.outputs["Rotation"], n_rot_inst.inputs["Rotation"])
gn_links.new(n_comb_rot.outputs["Vector"], n_rot_inst.inputs["Rotate By"])

# Connect to Distribute and Instance
gn_links.new(n_in.outputs["Geometry"], n_dist.inputs["Mesh"])
gn_links.new(n_dist.outputs["Points"], n_inst.inputs["Points"])
gn_links.new(n_col.outputs["Instances"], n_inst.inputs["Instance"])
gn_links.new(n_rot_inst.outputs["Rotation"], n_inst.inputs["Rotation"])

# Random scale
n_rand_scale = gn_nodes.new("FunctionNodeRandomValue")
n_rand_scale.data_type = 'FLOAT'
n_rand_scale.inputs["Min"].default_value = 0.85
n_rand_scale.inputs["Max"].default_value = 1.25
gn_links.new(n_rand_scale.outputs["Value"], n_inst.inputs["Scale"])

# Join terrain ground mesh + instanced grass
gn_links.new(n_in.outputs["Geometry"], n_join.inputs["Geometry"])
gn_links.new(n_inst.outputs["Instances"], n_join.inputs["Geometry"])
gn_links.new(n_join.outputs["Geometry"], n_out.inputs["Geometry"])

print("Geometry Nodes graph constructed successfully.")

# -------------------------------------------------------------
# 6. SKY DOME & PROCEDURAL CIRRUS MATERIAL
# -------------------------------------------------------------
bpy.ops.mesh.primitive_uv_sphere_add(radius=900.0, segments=64, ring_count=32, location=(0, 0, 0))
sky_dome = bpy.context.active_object
sky_dome.name = "SkyDome"
col_sky.objects.link(sky_dome)
bpy.context.scene.collection.objects.unlink(sky_dome)

# Flip normals inside
bm_sky = bmesh.new()
bm_sky.from_mesh(sky_dome.data)
bmesh.ops.reverse_faces(bm_sky, faces=bm_sky.faces)
bm_sky.to_mesh(sky_dome.data)
bm_sky.free()

for poly in sky_dome.data.polygons:
    poly.use_smooth = True

# Sky Shader (Rayleigh gradient + sheared cirrus clouds)
mat_sky = bpy.data.materials.new("M_Cirrus_Rayleigh")
mat_sky.use_nodes = True
nodes_s = mat_sky.node_tree.nodes
links_s = mat_sky.node_tree.links
nodes_s.clear()

node_out_s = nodes_s.new("ShaderNodeOutputMaterial")
node_emit_s = nodes_s.new("ShaderNodeEmission")
node_emit_s.inputs["Strength"].default_value = 1.15

# Tex coord (Generated / Object)
node_tc_s = nodes_s.new("ShaderNodeTexCoord")
node_sep_s = nodes_s.new("ShaderNodeSeparateXYZ")
links_s.new(node_tc_s.outputs["Object"], node_sep_s.inputs["Vector"])

# Rayleigh Gradient Color Ramp (Z height from 0 to 900)
node_map_z = nodes_s.new("ShaderNodeMapRange")
node_map_z.inputs["From Min"].default_value = 0.0
node_map_z.inputs["From Max"].default_value = 850.0
node_map_z.inputs["To Min"].default_value = 0.0
node_map_z.inputs["To Max"].default_value = 1.0
links_s.new(node_sep_s.outputs["Z"], node_map_z.inputs["Value"])

node_ramp_sky = nodes_s.new("ShaderNodeValToRGB")
r_sky = node_ramp_sky.color_ramp
r_sky.interpolation = 'EASE'
# Horizon: Luminous cyan-azure
r_sky.elements[0].position = 0.0
r_sky.elements[0].color = (0.34, 0.65, 0.98, 1.0)
# Mid: Saturated azure
r_sky.elements[1].position = 0.45
r_sky.elements[1].color = (0.10, 0.44, 0.90, 1.0)
# Zenith: Deep cobalt
elem_zenith = r_sky.elements.new(1.0)
elem_zenith.color = (0.04, 0.21, 0.72, 1.0)

links_s.new(node_map_z.outputs["Result"], node_ramp_sky.inputs["Fac"])

# Cirrus Clouds procedural texture (horizontally stretched noise)
node_map_cirrus = nodes_s.new("ShaderNodeMapping")
node_map_cirrus.vector_type = 'POINT'
# Stretched 16x along X
node_map_cirrus.inputs["Scale"].default_value = (0.018, 0.0012, 0.0012)
links_s.new(node_tc_s.outputs["Object"], node_map_cirrus.inputs["Vector"])

node_noise_cirrus = nodes_s.new("ShaderNodeTexNoise")
node_noise_cirrus.inputs["Scale"].default_value = 1.8
node_noise_cirrus.inputs["Detail"].default_value = 8.0
node_noise_cirrus.inputs["Roughness"].default_value = 0.65
node_noise_cirrus.inputs["Distortion"].default_value = 1.2
links_s.new(node_map_cirrus.outputs["Vector"], node_noise_cirrus.inputs["Vector"])

node_ramp_cloud = nodes_s.new("ShaderNodeValToRGB")
r_c = node_ramp_cloud.color_ramp
r_c.interpolation = 'LINEAR'
r_c.elements[0].position = 0.48
r_c.elements[0].color = (0.0, 0.0, 0.0, 0.0)
r_c.elements[1].position = 0.72
r_c.elements[1].color = (1.0, 1.0, 1.0, 0.85)
links_s.new(node_noise_cirrus.outputs["Fac"], node_ramp_cloud.inputs["Fac"])

# Mask clouds so they only appear in upper sky (Z > 120m)
node_cloud_mask = nodes_s.new("ShaderNodeMapRange")
node_cloud_mask.inputs["From Min"].default_value = 100.0
node_cloud_mask.inputs["From Max"].default_value = 350.0
node_cloud_mask.inputs["To Min"].default_value = 0.0
node_cloud_mask.inputs["To Max"].default_value = 1.0
links_s.new(node_sep_s.outputs["Z"], node_cloud_mask.inputs["Value"])

node_cloud_fac = nodes_s.new("ShaderNodeMath")
node_cloud_fac.operation = 'MULTIPLY'
links_s.new(node_ramp_cloud.outputs["Color"], node_cloud_fac.inputs[0])
links_s.new(node_cloud_mask.outputs["Result"], node_cloud_fac.inputs[1])

# Mix sky Rayleigh color with pure white Cirrus clouds
node_mix_sky = nodes_s.new("ShaderNodeMixRGB")
node_mix_sky.blend_type = 'MIX'
node_mix_sky.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1.0)
links_s.new(node_cloud_fac.outputs["Value"], node_mix_sky.inputs["Fac"])
links_s.new(node_ramp_sky.outputs["Color"], node_mix_sky.inputs["Color1"])

links_s.new(node_mix_sky.outputs["Color"], node_emit_s.inputs["Color"])
links_s.new(node_emit_s.outputs["Emission"], node_out_s.inputs["Surface"])

sky_dome.data.materials.append(mat_sky)

# -------------------------------------------------------------
# 7. CAMERA SETUP
# -------------------------------------------------------------
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 42.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 20.25

cam_obj = bpy.data.objects.new("MainCamera", cam_data)
bpy.context.scene.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_pos_x = 0.0
cam_pos_y = -14.0
cam_pos_z = get_terrain_elevation(cam_pos_x, cam_pos_y) + 1.65
cam_obj.location = (cam_pos_x, cam_pos_y, cam_pos_z)

target_x = 3.5
target_y = 14.0
target_z = get_terrain_elevation(target_x, target_y) + 1.2

dir_vec = mathutils.Vector((target_x, target_y, target_z)) - cam_obj.location
rot_quat = dir_vec.to_track_quat('-Z', 'Y')
cam_obj.rotation_euler = rot_quat.to_euler()

# -------------------------------------------------------------
# 8. LIGHTING SETUP
# -------------------------------------------------------------
sun_data = bpy.data.lights.new("KeySun", type='SUN')
sun_data.energy = 4.8
sun_data.color = (1.0, 0.98, 0.93)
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

# World background fill
world = bpy.data.worlds.new("SkyWorld")
scene.world = world
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs["Color"].default_value = (0.12, 0.44, 0.90, 1.0)
    bg_node.inputs["Strength"].default_value = 0.85

print("Scene setup complete. Rendering preview...")

scene.render.filepath = os.path.abspath("test_full_scene.png")
bpy.ops.render.render(write_still=True)
print("Preview rendered to test_full_scene.png")
