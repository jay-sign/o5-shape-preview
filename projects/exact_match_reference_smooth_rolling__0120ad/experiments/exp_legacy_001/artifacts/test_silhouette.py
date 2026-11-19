import bpy
import bmesh
import math
import mathutils

# Clean scene
bpy.ops.wm.read_homefile(use_empty=True)

# Set render settings
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.25

# 1. Terrain Elevation Function
def get_terrain_elevation(x, y):
    """
    Returns exact terrain elevation Z for any (x, y).
    Hill profile matches the reference:
    - Ascends from left (X ~ -60) to apex (X ~ +26, Y ~ +45, Z ~ 27)
    - Curves down on right
    - Sigmoidal rise along Y with gentle swales
    """
    # Main ridge S-curve along Y (from Y = -30 to Y = +60)
    # y_t is normalized parameter along slope
    y_norm = (y + 30.0) / 75.0  # 0 near camera, 1 near ridge
    y_norm = max(0.0, min(1.2, y_norm))
    
    # Smooth S-curve (sigmoid-like)
    # Base height rise from 0m at y=-30 to ~25m at ridge
    s_rise = (y_norm ** 1.6) * 23.0
    
    # Asymmetric ridge crest profile along X
    # Peak at X = +24.0, sloping down to left and right
    dx = (x - 24.0)
    if dx < 0:
        # Left slope: gentler, drops ~12m over 80m
        x_crest_mod = 4.5 * math.exp(-((dx / 55.0) ** 2))
        x_slope = -0.06 * dx
    else:
        # Right slope: steeper drop
        x_crest_mod = 4.5 * math.exp(-((dx / 32.0) ** 2))
        x_slope = 0.0
        
    base_z = s_rise + x_crest_mod
    
    # Falloff behind the ridge (Y > 45) so the crest forms a clean silhouette
    if y > 42.0:
        dy_back = y - 42.0
        base_z -= 0.12 * (dy_back ** 1.8)
        
    # Meso-scale swales (drainage channels running obliquely at ~35 degrees)
    swale_1 = 0.65 * math.sin((x * 0.08) + (y * 0.05) + 0.5)
    swale_2 = 0.35 * math.cos((x * 0.14) - (y * 0.09) + 1.2)
    
    # Gentle undulating surface noise
    noise_subtle = 0.15 * math.sin(x * 0.25) * math.cos(y * 0.22)
    
    z = base_z + swale_1 + swale_2 + noise_subtle
    
    # Ground at camera position (x=0, y=-32) should be 0.0
    return z

print("Elevation function defined.")

# 2. Build Terrain Mesh
grid_x = 240
grid_y = 240
size_x = 240.0
size_y = 200.0
offset_x = 0.0
offset_y = 30.0  # Center terrain slightly forward in front of camera

bm = bmesh.new()
# Create grid vertices
verts = []
for j in range(grid_y):
    y = -40.0 + (j / (grid_y - 1)) * size_y
    row = []
    for i in range(grid_x):
        x = -size_x * 0.5 + (i / (grid_x - 1)) * size_x
        z = get_terrain_elevation(x, y)
        v = bm.verts.new((x, y, z))
        row.append(v)
    verts.append(row)

# Create grid faces
for j in range(grid_y - 1):
    for i in range(grid_x - 1):
        bm.faces.new([verts[j][i], verts[j][i+1], verts[j+1][i+1], verts[j+1][i]])

terrain_mesh = bpy.data.meshes.new("TerrainMesh")
bm.to_mesh(terrain_mesh)
bm.free()

terrain_obj = bpy.data.objects.new("Terrain", terrain_mesh)
bpy.context.collection.objects.link(terrain_obj)

# Smooth shading
for poly in terrain_mesh.polygons:
    poly.use_smooth = True

print("Terrain created with", len(terrain_mesh.vertices), "vertices")

# 3. Create Camera
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 48.0
cam_data.sensor_width = 36.0
cam_data.sensor_height = 20.25  # 16:9

cam_obj = bpy.data.objects.new("MainCamera", cam_data)
bpy.context.collection.objects.link(cam_obj)
scene.camera = cam_obj

# Camera position at (0.0, -32.0, Z_cam)
cam_z = get_terrain_elevation(0.0, -32.0) + 1.65
cam_obj.location = (0.0, -32.0, cam_z)

# Target: look towards crest
target_x = 5.4
target_y = 22.0
target_z = get_terrain_elevation(target_x, target_y) + 3.0

dir_vec = mathutils.Vector((target_x, target_y, target_z)) - cam_obj.location
rot_quat = dir_vec.to_track_quat('-Z', 'Y')
cam_obj.rotation_euler = rot_quat.to_euler()

print("Camera placed at:", cam_obj.location, "rotation:", cam_obj.rotation_euler)

# 4. Sunlight
sun_data = bpy.data.lights.new("Sun", type='SUN')
sun_data.energy = 4.5
sun_data.color = (1.0, 0.98, 0.94)
sun_data.angle = math.radians(0.54)

sun_obj = bpy.data.objects.new("Sun", sun_data)
bpy.context.collection.objects.link(sun_obj)

# Solar elevation: 44.5 deg, Azimuth: 238 deg
elev = math.radians(44.5)
azim = math.radians(238.0)
sun_dir = mathutils.Vector((
    math.cos(elev) * math.sin(azim),
    math.cos(elev) * math.cos(azim),
    -math.sin(elev)
))
sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()

# 5. World background
world = bpy.data.worlds.new("SkyWorld")
scene.world = world
world.use_nodes = True
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs["Color"].default_value = (0.15, 0.45, 0.90, 1.0)
    bg_node.inputs["Strength"].default_value = 1.0

# Render quick test
import os
scene.render.filepath = os.path.abspath("test_terrain_silhouette.png")
bpy.ops.render.render(write_still=True)
print("Silhouette rendered successfully to test_terrain_silhouette.png")
