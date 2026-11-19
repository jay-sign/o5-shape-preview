import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")

# Testing Z = -290, Y = 40, X = -320
# Radius = 400m
earth.location = (-320.0, 45.0, -290.0)
earth.scale = (2.667, 2.667, 2.667)
earth.rotation_euler = (math.radians(8.0), math.radians(-12.0), math.radians(145.0))

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_earth_z290.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_earth_z290.png", flush=True)
