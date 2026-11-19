import sys, math
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))
import bpy
from mathutils import Vector, Euler

# Test with rot_z = -math.radians(32.0)
cam_pos = Vector((-12.4, -34.8, 2421.65))
cam_rot = Euler((math.radians(86.5), 0.0, -math.radians(32.0)), 'XYZ')

R = cam_rot.to_matrix()
forward = R @ Vector((0, 0, -1))
right = R @ Vector((1, 0, 0))
up = R @ Vector((0, 1, 0))

print("Forward vector (NNE):", forward)
print("Right vector:", right)
print("Up vector:", up)

# Test cairn at (-10.8, -32.5, 2421.0)
cairn_pos = Vector((-10.8, -32.5, 2420.35))
delta = cairn_pos - cam_pos
f_dist = delta.dot(forward)
r_dist = delta.dot(right)
u_dist = delta.dot(up)
print(f"Cairn in camera space: forward={f_dist:.2f}m, right={r_dist:.2f}m, up={u_dist:.2f}m")
tan_x = r_dist / f_dist
tan_y = u_dist / f_dist
print(f"Screen tan: x={tan_x:.3f}, y={tan_y:.3f}")
print(f"Frame limits: X in [-0.562, +0.562], Y in [-0.375, +0.375]")
if -0.562 <= tan_x <= 0.562 and -0.375 <= tan_y <= 0.375:
    print("SUCCESS: Cairn is INSIDE camera frame!")
    if tan_x < -0.05:
        print("SUCCESS: Cairn is in the LEFT portion of the frame!")
    elif tan_x > 0.05:
        print("Cairn is in the RIGHT portion of the frame!")
    else:
        print("Cairn is near CENTER of the frame!")
else:
    print("WARNING: Cairn is outside frame!")
