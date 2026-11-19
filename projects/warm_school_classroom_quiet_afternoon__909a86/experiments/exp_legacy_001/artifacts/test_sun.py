import bpy
import math
from mathutils import Vector

elev = math.radians(20.0)
# Sun enters from West-South-West: rays travel +X (East) and +Y (North) and -Z (Down)
# Let's say +X is 0.85, +Y is 0.40, -Z is -0.35
ray_dir = Vector((0.85, 0.35, -0.38)).normalized()
rot_quat = ray_dir.to_track_quat('-Z', 'Y')
eul = rot_quat.to_euler()
print("Sun Ray Direction Vector:", ray_dir)
print("Sun Euler (degrees):", [math.degrees(a) for a in eul])
