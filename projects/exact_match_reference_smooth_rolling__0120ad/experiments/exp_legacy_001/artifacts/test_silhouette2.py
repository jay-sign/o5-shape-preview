import bpy
import bmesh
import math
import mathutils
import os

bpy.ops.wm.read_homefile(use_empty=True)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.2

def get_terrain_elevation(x, y):
    # Base slope rising along Y from y = -30 to y = +25
    # y = -30 is near foreground, y = 25 is ridge crest
    y_rel = (y + 30.0) / 55.0  # 0 at camera, 1 at ridge
    
    # Smooth cubic sigmoid rise
    # Base height at y = -30 is 0.0, rises to ~16.0m
    t = max(0.0, y_rel)
    # Sigmoidal curve: slow start, steep mid-rise, rounding over at crest
    s_curve = (3.0 * t**2 - 2.0 * t**3) if t <= 1.0 else (1.0 - 0.25 * ((t - 1.0) ** 1.8))
    base_rise = s_curve * 17.5
    
    # Asymmetric ridge profile along X (crest at X = +14.0)
    # Slopes down gently to the left, and drops smoothly to the right
    dx = x - 14.0
    if dx < 0:
        # Left side: gradual downward slope
        crest_shape = 5.0 * math.exp(-((dx / 45.0) ** 2)) - 0.04 * abs(dx)
    else:
        # Right side: rounded shoulder dropping off
        crest_shape = 5.0 * math.exp(-((dx / 24.0) ** 2))
        
    # Scale crest shape by y_rel so foreground is level and crest builds up along Y
    crest_mod = crest_shape * (max(0.0, y_rel) ** 1.2)
    
    # Meso swales: gentle diagonal undulating waves across the face
    # Creates the subtle light-shadow depressions on the face
    swale_1 = 0.45 * math.sin(x * 0.11 + y * 0.07 + 0.8) * (max(0.0, y_rel) ** 0.8)
    swale_2 = 0.30 * math.cos(x * 0.18 - y * 0.12 - 0.5) * (max(0.0, y_rel) ** 0.8)
    
    # Concave dip in the left midground (visible in reference)
    left_dip = -1.2 * math.exp(-(((x + 10.0) / 16.0)**2 + ((y - 2.0) / 14.0)**2))
    
    # Right convex swell
    right_swell = 0.8 * math.exp(-(((x - 8.0) / 18.0)**2 + ((y - 8.0) / 16.0)**2))
    
    # Subtle foreground roll
    fg_roll = 0.25 * math.sin(x * 0.2) * math.cos(y * 0.3) if y < 0 else 0.0
    
    z = base_rise + crest_mod + swale_1 + swale_2 + left_dip + right_swell + fg_roll
    return z

# Build terrain
grid_x = 240
grid_y = 240
size_x = 160.0
size_y = 100.0

bm = bmesh.new()
verts = []
for j in range(grid_y):
    y = -35.0 + (j / (grid_y - 1)) * size_y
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

# Add a simple green material to see slope
mat = bpy.data.materials.new("TempGreen")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.32, 0.55, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.6
terrain_obj.data.materials.append(mat)

# Camera
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 46.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 20.25

cam_obj = bpy.data.objects.new("MainCamera", cam_data)
bpy.context.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_z = get_terrain_elevation(0.0, -26.0) + 1.65
cam_obj.location = (0.0, -26.0, cam_z)

# Target: look towards crest
target_x = 4.8
target_y = 18.0
target_z = get_terrain_elevation(target_x, target_y) - 1.5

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

elev = math.radians(42.0)
azim = math.radians(235.0)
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

scene.render.filepath = os.path.abspath("test_terrain_silhouette2.png")
bpy.ops.render.render(write_still=True)
print("Rendered to test_terrain_silhouette2.png")
