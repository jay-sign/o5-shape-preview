import bpy
import math
import os
from mathutils import Vector

blend_path = os.path.abspath("scene.blend")
if os.path.exists(blend_path):
    bpy.ops.wm.open_mainfile(filepath=blend_path)

scene = bpy.context.scene
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Punchy'
scene.view_settings.exposure = 0.15

# Sky backdrop and opposing building should not cast shadows on interior
for obj in bpy.data.objects:
    if any(k in obj.name for k in ["Sky_Backdrop", "Opposing"]):
        obj.visible_shadow = False

# Sun lamp calibration
sun = bpy.data.objects.get("Sun_Golden_Hour")
if sun:
    sun.data.energy = 22.0
    sun.data.color = (1.0, 0.68, 0.32) # Warm 3150K Golden Hour
    sun.data.angle = math.radians(0.85) # Crisp shadows
    sun_ray_dir = Vector((0.85, 0.42, -0.32)).normalized()
    sun_rot_quat = sun_ray_dir.to_track_quat('-Z', 'Y')
    sun.rotation_euler = sun_rot_quat.to_euler()

# Sky fill area light
sky_fill = bpy.data.objects.get("Sky_Blue_Fill")
if sky_fill:
    sky_fill.data.energy = 45.0
    sky_fill.data.color = (0.50, 0.68, 0.90)

# World background
world = bpy.context.scene.world
if world and world.node_tree:
    for node in world.node_tree.nodes:
        if node.type == 'BACKGROUND':
            node.inputs["Strength"].default_value = 1.0

# Render test
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.filepath = os.path.abspath("preview_golden_test.png")
bpy.ops.render.render(write_still=True)
print("Rendered preview_golden_test.png")
