import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")

# Testing sphere further down Y (+Y) and further left (-X) with radius 500m
# Center at X = -450.0, Y = 120.0, Z = -260.0
earth.location = (-450.0, 120.0, -260.0)
earth.scale = (3.333, 3.333, 3.333) # 500m radius
earth.rotation_euler = (math.radians(10.0), math.radians(-10.0), math.radians(140.0))

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_earth_forward.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_earth_forward.png", flush=True)
