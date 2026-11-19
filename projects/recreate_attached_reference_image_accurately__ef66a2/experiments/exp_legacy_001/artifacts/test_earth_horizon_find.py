import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")

# Let's test lowering Z and adjusting X/Y
# For example: Radius 400m
# If sphere center is at (-350.0, 50.0, -380.0), top is at Z = -380 + 400 = +20
# If sphere center is at (-320.0, 40.0, -395.0), top is at Z = -395 + 400 = +5

earth.location = (-320.0, 40.0, -395.0)
earth.scale = (2.67, 2.67, 2.67) # radius = 400m
earth.rotation_euler = (math.radians(10.0), math.radians(-10.0), math.radians(140.0))

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_earth_horizon_find.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_earth_horizon_find.png", flush=True)
