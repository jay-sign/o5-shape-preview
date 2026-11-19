import bpy
import math
from mathutils import Vector, Euler, Matrix

# Clear scene
bpy.ops.wm.read_factory_settings(use_empty=True)

cam_data = bpy.data.cameras.new("Hero_Marshal_Bunker_Cam")
cam_data.lens = 24.0 # 24mm Cine Prime
cam_data.sensor_width = 36.0
cam_data.sensor_height = 24.0
cam_obj = bpy.data.objects.new("Hero_Marshal_Bunker_Cam", cam_data)
bpy.context.scene.collection.objects.link(cam_obj)
bpy.context.scene.camera = cam_obj

cam_obj.location = Vector((4.80, -18.20, 1.95))

# Design doc specifies:
# Location: X = +4.80 m, Y = -18.20 m, Z = +1.95 m
# Rotation: Pitch = 84.0 deg, Roll = 3.5 deg, Yaw = -32.0 deg
# Let's test Euler rotation order:
# In Blender, default Euler order is XYZ.
# Pitch = 84.0° is rotation around X. 90° is pointing along +Y (horizontal). 84° is pointing 6° down or up?
# In Blender: camera default points along -Z, +Y is up.
# When rot X = 90°, camera points along +Y, +Z is up!
# Rot X = 84° means looking 6° down towards the foreground track!
# Yaw = -32°: rotation around global Z by -32° turns the camera towards -X (to the left, looking across the track)!
# Roll = 3.5°: slight camera tilt.
# Let's test:
cam_obj.rotation_euler = Euler((math.radians(84.0), math.radians(3.5), math.radians(-32.0)), 'XYZ')

print("Camera placed at:", cam_obj.location)
print("Camera rotation:", [math.degrees(a) for a in cam_obj.rotation_euler])

# Forward vector of the camera:
# Camera looks along -Z in local space:
forward = cam_obj.matrix_world.to_3x3() @ Vector((0, 0, -1))
print("Camera forward vector:", forward)
# If Y is positive, X is negative, Z is slightly negative or positive:
# forward.x should be negative (looking across track to -X)
# forward.y should be positive (looking forward along track to +Y)
# forward.z gives vertical angle
