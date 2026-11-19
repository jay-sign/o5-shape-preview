import bpy
import os
from mathutils import Vector

bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Main_Cinematic_Camera')

for obj in bpy.data.objects:
    if obj.type == 'MESH':
        for poly in obj.data.polygons:
            # Check center of polygon in world space
            v_world = [obj.matrix_world @ obj.data.vertices[idx].co for idx in poly.vertices]
            poly_center = sum(v_world, Vector((0,0,0))) / len(v_world)
            if poly_center.x > 1.5 and poly_center.y < -3.0:
                print(f"Object '{obj.name}' has poly near ({poly_center.x:.2f}, {poly_center.y:.2f}, {poly_center.z:.2f})")
                break
