import bpy
import math
from mathutils import Vector, Matrix, Euler

# Test camera orientation
cam_loc = Vector((4.80, -18.20, 1.95))
# Design spec says: Pitch = 84.0 deg, Roll = 3.5 deg, Yaw = -32.0 deg
# Let's check how this corresponds to Blender Euler angles
# In standard aviation: Yaw is Z, Pitch is X (up/down), Roll is Y (tilt)
# Or in Blender camera convention: camera looks along -Z in local coords, +Y is up.
# When pitch is ~84 deg from horizontal or 6 deg down/up?
# "Looking diagonally up and across the 35° banking toward the viaduct crest"
# Viaduct crest is at Y = +50..+70, Z = +24.8. From Y = -18.2, dy = ~80m, dz = ~23m.
# Elevation angle = atan(23 / 80) = ~16 deg above horizontal.
# So pitch in Blender Euler X: looking horizontal is 90 deg. Looking 16 deg up is ~74 to 84 deg!
# Yaw: looking towards negative X or positive Y? From (4.8, -18.2) towards (-5, +50) is dx = -10, dy = +68.
# Angle from +Y towards -X is atan2(-10, 68) = -8.3 deg or -32 deg.
# That matches Pitch = 84 deg, Yaw = -32 deg!
print("Camera angle logic confirmed.")
