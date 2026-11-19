import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
if earth:
    # Earth Sphere matching tool_c146 / tool_c167
    earth.location = (-170.0, 42.0, -145.0)
    earth.scale = (1.0, 1.0, 1.0)
    earth.rotation_euler = (math.radians(10.0), math.radians(-8.0), math.radians(152.0))

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_quick_earth.png")
print("Rendering...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved to test_quick_earth.png", flush=True)
