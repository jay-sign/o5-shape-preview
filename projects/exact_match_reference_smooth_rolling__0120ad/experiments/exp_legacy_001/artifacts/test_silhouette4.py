import bpy
import bmesh
import math
import mathutils
import os

bpy.ops.wm.read_homefile(use_empty=True)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.2

def get_terrain_elevation(x, y):
    # Main rolling hill dome / knoll centered at (X = 14.0, Y = 16.0)
    # Rises from foreground (Y = -15) to knoll (Y = 16)
    
    # 1. Primary Hill Dome (Elliptical Gaussian / Parabolic dome)
    dx_knoll = (x - 12.0) / 22.0
    dy_knoll = (y - 14.0) / 24.0
    r2_knoll = dx_knoll**2 + dy_knoll**2
    knoll = 22.0 * math.exp(-0.75 * r2_knoll)
    
    # 2. Ridge extending to the left (connecting the knoll to the left horizon)
    dx_ridge = (x + 12.0) / 36.0
    dy_ridge = (y - 12.0) / 18.0
    r2_ridge = dx_ridge**2 + dy_ridge**2
    ridge_left = 15.5 * math.exp(-0.65 * r2_ridge)
    
    # 3. Base slope rising from front (y = -15) to midground (y = 10)
    y_norm = (y + 16.0) / 30.0
    t_slope = max(0.0, min(1.0, y_norm))
    base_ramp = (t_slope ** 1.5) * 8.0
    
    # 4. Swales / undulating rolls across the slope (as seen in the reference)
    # Oblique wave:
    swale1 = 0.9 * math.sin(x * 0.14 + y * 0.09 + 0.4)
    # Crossing ripple:
    swale2 = 0.5 * math.cos(x * 0.22 - y * 0.15 + 1.1)
    
    # Mid-left dip
    left_dip = -1.5 * math.exp(-(((x + 6.0)/10.0)**2 + ((y - 2.0)/8.0)**2))
    
    # Mid-right swell
    right_swell = 1.2 * math.exp(-(((x - 4.0)/12.0)**2 + ((y - 2.0)/10.0)**2))
    
    # Modulation factor: swales are strongest on the front face (y between -5 and 12)
    face_factor = math.exp(-((y - 2.0)/14.0)**2)
    
    total_z = knoll + ridge_left + base_ramp + (swale1 + swale2 + left_dip + right_swell) * face_factor
    return total_z

# Build terrain mesh
grid_x = 240
grid_y = 240
size_x = 120.0
size_y = 70.0

bm = bmesh.new()
verts = []
for j in range(grid_y):
    y = -18.0 + (j / (grid_y - 1)) * size_y
    row = []
    for i in range(grid_x):
        x = -size_x * 0.5 + (i / (grid_x - 1)) * size_x
        z = get_terrain_elevation(x, y)
        v = bm.verts.new((x, y, z))
        row.append(v)
    verts.append(row)

for j in range(grid_y - 1):
    for i in range(grid_x - 1):
        bm.faces.new([verts[j][i], verts[j][i+1], verts[j+1][i+1], verts[j+1][i]])

terrain_mesh = bpy.data.meshes.new("TerrainMesh")
bm.to_mesh(terrain_mesh)
bm.free()

terrain_obj = bpy.data.objects.new("Terrain", terrain_mesh)
bpy.context.collection.objects.link(terrain_obj)

for poly in terrain_mesh.polygons:
    poly.use_smooth = True

mat = bpy.data.materials.new("TempGreen")
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.35, 0.58, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.5
terrain_obj.data.materials.append(mat)

# Camera
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 42.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 20.25

cam_obj = bpy.data.objects.new("MainCamera", cam_data)
bpy.context.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_pos_x = 0.0
cam_pos_y = -14.0
cam_pos_z = get_terrain_elevation(cam_pos_x, cam_pos_y) + 1.65
cam_obj.location = (cam_pos_x, cam_pos_y, cam_pos_z)

# Target: look towards crest
target_x = 3.5
target_y = 14.0
target_z = get_terrain_elevation(target_x, target_y) + 1.2

dir_vec = mathutils.Vector((target_x, target_y, target_z)) - cam_obj.location
rot_quat = dir_vec.to_track_quat('-Z', 'Y')
cam_obj.rotation_euler = rot_quat.to_euler()

# Sunlight
sun_data = bpy.data.lights.new("Sun", type='SUN')
sun_data.energy = 4.5
sun_data.color = (1.0, 0.98, 0.92)
sun_data.angle = math.radians(0.54)

sun_obj = bpy.data.objects.new("Sun", sun_data)
bpy.context.collection.objects.link(sun_obj)

elev = math.radians(44.5)
azim = math.radians(238.0)
sun_dir = mathutils.Vector((
    math.cos(elev) * math.sin(azim),
    math.cos(elev) * math.cos(azim),
    -math.sin(elev)
))
sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()

# World background
world = bpy.data.worlds.new("SkyWorld")
scene.world = world
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs["Color"].default_value = (0.12, 0.42, 0.88, 1.0)
    bg_node.inputs["Strength"].default_value = 1.0

scene.render.filepath = os.path.abspath("test_terrain_silhouette4.png")
bpy.ops.render.render(write_still=True)
print("Rendered to test_terrain_silhouette4.png")
