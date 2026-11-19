import bpy
import math
from mathutils import Vector, Matrix

cam_loc = Vector((4.80, -18.20, 1.95))
# Target: looking across Turn 4B towards the straight/banking transition and viaduct
# At 14.5m distance, target is along the line towards (-4.5, 55.0, 24.8)
viaduct_crest = Vector((-4.5, 60.0, 24.8))
dir_to_viaduct = (viaduct_crest - cam_loc).normalized()
focus_target = cam_loc + dir_to_viaduct * 14.5

print("Direction to viaduct:", dir_to_viaduct)
print("14.5m focus target:", focus_target)

# Compute camera orientation looking along dir_to_viaduct
# In Blender, camera -Z is forward, +Y is up.
def look_at(cam_pos, target, roll_deg=3.5):
    forward = (target - cam_pos).normalized()
    up = Vector((0, 0, 1))
    right = forward.cross(up).normalized()
    actual_up = right.cross(forward).normalized()
    
    # 3x3 rotation matrix where columns are right (X), actual_up (Y), -forward (Z)
    R = Matrix((
        (right.x, actual_up.x, -forward.x),
        (right.y, actual_up.y, -forward.y),
        (right.z, actual_up.z, -forward.z)
    ))
    # Apply slight roll if desired
    roll_mat = Matrix.Rotation(math.radians(roll_deg), 3, -forward)
    R = roll_mat @ R
    return R.to_euler()

rot_euler = look_at(cam_loc, viaduct_crest, roll_deg=3.5)
print("Computed Euler angles (deg):", [math.degrees(a) for a in rot_euler])
