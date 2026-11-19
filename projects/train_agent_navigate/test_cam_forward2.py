import bpy
import math
from mathutils import Vector, Euler

bpy.ops.wm.read_factory_settings(use_empty=True)
cam_data = bpy.data.cameras.new("Cam")
cam_obj = bpy.data.objects.new("Cam", cam_data)
bpy.context.scene.collection.objects.link(cam_obj)

cam_obj.location = Vector((4.80, -18.20, 1.95))
cam_obj.rotation_euler = Euler((math.radians(84.0), math.radians(3.5), math.radians(-32.0)), 'XYZ')
bpy.context.view_layer.update()

forward = cam_obj.matrix_world.to_3x3() @ Vector((0, 0, -1))
print("Camera forward vector:", forward)
print("Pitch angle from horizontal:", math.degrees(math.asin(forward.z)))
print("Yaw angle in XY plane:", math.degrees(math.atan2(forward.y, forward.x)))
