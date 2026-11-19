import bpy
import os
from mathutils import Vector

bpy.ops.wm.open_mainfile(filepath='scene.blend')
for obj in bpy.data.objects:
    if obj.type == 'MESH' and ('Boulangerie' in obj.name or 'East_Cottage' in obj.name or 'Cafe' in obj.name or 'Chapel' in obj.name):
        # Calculate world bounding box
        bbox = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        min_x = min(v.x for v in bbox)
        max_x = max(v.x for v in bbox)
        min_y = min(v.y for v in bbox)
        max_y = max(v.y for v in bbox)
        min_z = min(v.z for v in bbox)
        max_z = max(v.z for v in bbox)
        print(f"{obj.name:30s} X: [{min_x:6.2f}, {max_x:6.2f}]  Y: [{min_y:6.2f}, {max_y:6.2f}]  Z: [{min_z:6.2f}, {max_z:6.2f}]")
