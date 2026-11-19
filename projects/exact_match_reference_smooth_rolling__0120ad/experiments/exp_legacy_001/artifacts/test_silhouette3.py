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
    # Foreground starts at y = -15, crest ridge is at y = +25
    y_rel = (y + 15.0) / 40.0 # 0 at y = -15, 1.0 at y = 25
    
    # Sigmoidal rise along Y: rises from 0m to ~18.5m
    t = max(0.0, y_rel)
    if t <= 1.0:
        # Smooth S-curve
        s_curve = (t ** 1.35)
    else:
        # Rounding over and dropping behind crest
        s_curve = 1.0 - 0.35 * ((t - 1.0) ** 1.5)
        
    base_rise = s_curve * 19.5
    
    # Asymmetric ridge crest profile along X
    # Peak is at X = +12.0
    dx = x - 12.0
    if dx < 0:
        # Left side: slopes downward smoothly
        crest_shape = 4.2 * math.exp(-((dx / 32.0) ** 2)) - 0.055 * abs(dx)
    else:
        # Right side: rounded crest dropping to the right
        crest_shape = 4.2 * math.exp(-((dx / 18.0) ** 2)) - 0.04 * abs(dx)
        
    crest_mod = crest_shape * (max(0.0, y_rel) ** 1.0)
    
    # Meso rolls across the hill face:
    # 1. Main diagonal swale (sloping down to lower left)
    swale_diag = 0.85 * math.sin(x * 0.12 + y * 0.08 + 1.2) * (max(0.0, y_rel) ** 0.7)
    
    # 2. Midground concave depression on the left
    left_depression = -1.4 * math.exp(-(((x + 8.0) / 12.0)**2 + ((y - 2.0) / 10.0)**2))
    
    # 3. Midground convex roll in center-right
    center_roll = 1.1 * math.exp(-(((x - 6.0) / 14.0)**2 + ((y - 4.0) / 12.0)**2))
    
    # 4. Subtle undulating ripples
    ripples = 0.25 * math.sin(x * 0.35) * math.cos(y * 0.28) * (max(0.0, y_rel) ** 0.5)
    
    z = base_rise + crest_mod + swale_diag + left_depression + center_roll + ripples
    return z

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

# Material
mat = bpy.data.materials.new("TempGreen")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.35, 0.58, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.5
terrain_obj.data.materials.append(mat)

# Camera
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 48.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 20.25

cam_obj = bpy.data.objects.new("MainCamera", cam_data)
bpy.context.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_pos_y = -14.0
cam_pos_x = 0.0
cam_pos_z = get_terrain_elevation(cam_pos_x, cam_pos_y) + 1.65
cam_obj.location = (cam_pos_x, cam_pos_y, cam_pos_z)

# Target: look towards crest
target_x = 4.2
target_y = 20.0
target_z = get_terrain_elevation(target_x, target_y) - 2.8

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
world.use_nodes = True
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs["Color"].default_value = (0.12, 0.42, 0.88, 1.0)
    bg_node.inputs["Strength"].default_value = 1.0

scene.render.filepath = os.path.abspath("test_terrain_silhouette3.png")
bpy.ops.render.render(write_still=True)
print("Rendered to test_terrain_silhouette3.png")
