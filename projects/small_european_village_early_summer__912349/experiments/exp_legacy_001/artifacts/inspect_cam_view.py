import bpy
import os
from mathutils import Vector

bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Main_Cinematic_Camera')
print(f"Cam loc: {cam.location}, rot: {cam.rotation_euler}")

# Check distances of all objects to camera
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        dist = (obj.location - cam.location).length
        # Check bounding box distance
        bbox = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        min_y = min(v.y for v in bbox)
        max_y = max(v.y for v in bbox)
        min_x = min(v.x for v in bbox)
        max_x = max(v.x for v in bbox)
        if min_y < cam.location.y + 4.0: # Close to camera in Y
            print(f"{obj.name:30s} X:[{min_x:5.2f}, {max_x:5.2f}] Y:[{min_y:5.2f}, {max_y:5.2f}]")
