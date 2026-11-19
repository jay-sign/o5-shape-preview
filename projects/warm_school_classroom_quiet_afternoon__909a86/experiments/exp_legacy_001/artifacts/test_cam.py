import bpy
import math
from mathutils import Vector

cam_loc = Vector((2.65, 3.40, 1.35))
target_loc = Vector((0.00, -1.80, 0.85))
direction = target_loc - cam_loc
rot_quat = direction.to_track_quat('-Z', 'Y')
eul = rot_quat.to_euler()
print("Euler deg:", [math.degrees(a) for a in eul])
