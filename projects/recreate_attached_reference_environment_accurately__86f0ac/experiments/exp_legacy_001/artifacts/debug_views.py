import bpy
import bmesh
import math
import os
from mathutils import Vector, Euler

import test_union_cutters

for obj in bpy.data.objects:
    print(f"Object: {obj.name}, type: {obj.type}, loc: {obj.location}, dim: {obj.dimensions}")

cam = bpy.data.objects["CAM_Test"]
cam.location = Vector((0.0, -8.0, 6.0))
cam.rotation_euler = Euler((math.radians(55.0), 0.0, 0.0), 'XYZ')

scene = bpy.context.scene
scene.render.filepath = os.path.abspath("overview_debug.png")
bpy.ops.render.render(write_still=True)
print("Overview rendered to overview_debug.png")
