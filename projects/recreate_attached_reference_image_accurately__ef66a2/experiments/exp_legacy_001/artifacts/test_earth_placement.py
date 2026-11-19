import bpy
import math
import os

# Open scene.blend
bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
if earth:
    # Test large radius and position
    earth.scale = (2.5, 2.5, 2.5) # Equivalent to Radius = 350m
    earth.location = (-240.0, 40.0, -220.0)
    earth.rotation_euler = (math.radians(10.0), math.radians(-5.0), math.radians(155.0))

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16 # Fast preview
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath("test_earth_preview.png")

print("Rendering Earth test...", flush=True)
bpy.ops.render.render(write_still=True)
print("Saved test_earth_preview.png", flush=True)
