import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
if earth:
    earth.location = (-460.0, 50.0, -335.0)
    earth.scale = (3.5, 3.5, 3.5)
    earth.rotation_euler = (math.radians(8.0), math.radians(-8.0), math.radians(145.0))

# Door light in 02_LIGHTING
col = bpy.data.collections.get("02_LIGHTING") or bpy.context.scene.collection
dl_data = bpy.data.lights.new(name="Door_Accent_Light", type='SPOT')
dl_data.energy = 8.0
dl_data.spot_size = math.radians(50.0)
dl_data.spot_blend = 0.5
dl_data.color = (0.75, 0.88, 1.0)
door_light = bpy.data.objects.new("Door_Accent_Light_Obj", dl_data)
door_light.location = (0.0, 8.8, 2.8)
door_light.rotation_euler = (math.radians(45.0), 0.0, 0.0)
col.objects.link(door_light)

scene = bpy.context.scene
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.cycles.samples = 32
scene.render.filepath = os.path.abspath("test_door_earth.png")
print("Rendering test...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved to test_door_earth.png", flush=True)
