import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")

# Test a series of positions/rotations for the Earth
# We want the Earth horizon to arc from ~45% height in window 1 to ~55% height in window 4
# Let's test radius = 300.0, location = (-260.0, 40.0, -180.0)

earth.location = (-260.0, 40.0, -180.0)
earth.scale = (2.0, 2.0, 2.0) # makes radius 300m
earth.rotation_euler = (math.radians(12.0), math.radians(-15.0), math.radians(135.0))

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_earth_arc.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_earth_arc.png", flush=True)
