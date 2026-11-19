import bpy
from mathutils import Vector

bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Main_Cinematic_Camera')
print(f"Cam loc: {cam.location}")

# Cast a ray from camera forward
direction = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
print(f"Cam forward dir: {direction}")

depsgraph = bpy.context.evaluated_depsgraph_get()
result, location, normal, index, obj, matrix = bpy.context.scene.ray_cast(depsgraph, cam.location, direction)
print(f"Raycast hit: result={result}, location={location}, object={obj.name if obj else None}")
