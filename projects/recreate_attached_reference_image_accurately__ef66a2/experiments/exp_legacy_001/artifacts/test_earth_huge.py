import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")

# Let's test a massive sphere with radius 500m
# Camera at (0.34, -7.2, 1.32)
# Window center at X ≈ -2.8, Y ≈ 0.0, Z ≈ 1.7
# Line of sight from camera through window: dx = -3.1, dy = 7.2, dz = 0.4
# We want the top of the sphere (limb) to be at Z_limb ≈ -5 to 0 near the station, or seen at angle -10° to 0°

earth.location = (-420.0, 80.0, -320.0)
earth.scale = (3.5, 3.5, 3.5) # radius = 525m
earth.rotation_euler = (math.radians(10.0), math.radians(-8.0), math.radians(140.0))

scene = bpy.context.scene
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_earth_huge.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_earth_huge.png", flush=True)
