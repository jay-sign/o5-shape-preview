import sys, math
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))
import bpy
from mathutils import Vector, Euler

cam_pos = Vector((-12.4, -34.8, 2421.65))
cam_rot = Euler((math.radians(86.5), 0.0, -math.radians(32.0)), 'XYZ')

R = cam_rot.to_matrix()
forward = R @ Vector((0, 0, -1))
right = R @ Vector((1, 0, 0))
up = R @ Vector((0, 1, 0))

def project_pt(pt, name=""):
    delta = pt - cam_pos
    f = delta.dot(forward)
    r = delta.dot(right)
    u = delta.dot(up)
    tan_x = r / f
    tan_y = u / f
    print(f"{name:30s}: f={f:7.1f}m, r={r:7.1f}m, u={u:7.1f}m -> screen tan=({tan_x:6.3f}, {tan_y:6.3f})")

# Midground basin floor at (100, 600, 2040)
project_pt(Vector((100.0, 600.0, 2040.0)), "Basin Midground")

# Cirque Headwall at (300, 1400, 2250)
project_pt(Vector((300.0, 1400.0, 2250.0)), "Cirque Headwall Base")

# Right Focal Buttress at (260, 160, 2450)
project_pt(Vector((260.0, 160.0, 2450.0)), "Focal Buttress Crest")

# Mountain Peak Beta at (600, 2800, 3420)
project_pt(Vector((600.0, 2800.0, 3420.0)), "Mountain Peak Beta")
