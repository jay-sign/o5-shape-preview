import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")

# Let's test radius = 400m (scale = 2.667)
# Center at X = -320.0, Y = 25.0
# Let's test Z = -350.0

earth.location = (-320.0, 25.0, -350.0)
earth.scale = (2.667, 2.667, 2.667)
earth.rotation_euler = (math.radians(12.0), math.radians(-10.0), math.radians(130.0))

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_earth_z350.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_earth_z350.png", flush=True)
