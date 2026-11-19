import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
if earth:
    # Test sphere radius and position
    earth.location = (-135.0, 35.0, -100.0)
    earth.scale = (1.0, 1.0, 1.0)
    earth.rotation_euler = (math.radians(5.0), math.radians(-10.0), math.radians(160.0))

scene = bpy.context.scene
scene.view_settings.exposure = -0.6
scene.render.filepath = os.path.abspath("test_earth_check.png")
bpy.ops.render.render(write_still=True)
print("Rendered test_earth_check.png")
