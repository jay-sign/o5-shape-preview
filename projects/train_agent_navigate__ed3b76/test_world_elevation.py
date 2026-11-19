import sys, math
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))
import bpy
from mathutils import Vector, Euler

def get_world_z(x, y):
    dist_n = max(0.0, y - (-15.0))
    dist_e = x - 50.0
    basin_base = 2015.0 + 0.08 * dist_n + 0.00004 * (dist_n ** 1.3)
    
    cliff_h = 0.0
    if x > 100.0 and y < 1100.0:
        cliff_dist_x = max(0.0, x - 150.0)
        cliff_profile = min(1.0, cliff_dist_x / 120.0) ** 0.8
        cliff_top = 2450.0 - 0.02 * y
        cliff_h = cliff_profile * max(0.0, cliff_top - basin_base)
        joint = 12.0 * math.sin(0.08 * y + 0.03 * x)
        cliff_h += cliff_profile * joint

    wash = 0.0
    if y < 1200.0 and x < 200.0:
        ch = math.sin(0.022 * x + 0.015 * y)
        if abs(ch) < 0.28:
            wash = -2.5 * (1.0 - abs(ch) / 0.28)
            
    mountain_h = 0.0
    if y > 1600.0:
        dist_p1 = math.hypot(x - 1400.0, y - 2900.0)
        dist_p2 = math.hypot(x - 550.0, y - 3200.0)
        dist_p3 = math.hypot(x - 2200.0, y - 3600.0)
        dist_p4 = math.hypot(x - 0.0, y - 3000.0)
        
        h1 = max(0.0, 1.0 - (dist_p1 / 1050.0)) ** 1.7 * 1400.0
        h2 = max(0.0, 1.0 - (dist_p2 / 1150.0)) ** 1.6 * 1480.0
        h3 = max(0.0, 1.0 - (dist_p3 / 1100.0)) ** 1.7 * 1380.0
        h4 = max(0.0, 1.0 - (dist_p4 / 950.0)) ** 1.6 * 1250.0
        
        peak_max = max(h1, max(h2, max(h3, h4)))
        
        n1 = abs(math.sin(0.005 * x + 0.004 * y) + math.cos(0.004 * x - 0.006 * y))
        n2 = abs(math.sin(0.014 * x - 0.012 * y)) * 0.5
        ridge = (1.0 - n1) * 200.0 + (1.0 - n2) * 90.0
        
        blend_y = min(1.0, (y - 1600.0) / 600.0)
        mountain_h = blend_y * (peak_max + ridge)

    return basin_base + cliff_h + wash + mountain_h

cam_pos = Vector((-12.4, -34.8, 2421.65))
cam_rot = Euler((math.radians(86.5), 0.0, -math.radians(32.0)), 'XYZ')
R = cam_rot.to_matrix()
forward = R @ Vector((0, 0, -1))
right = R @ Vector((1, 0, 0))
up = R @ Vector((0, 1, 0))

def test_pt(x, y, name=""):
    z = get_world_z(x, y)
    pt = Vector((x, y, z))
    delta = pt - cam_pos
    f = delta.dot(forward)
    r = delta.dot(right)
    u = delta.dot(up)
    tan_x = r / f
    tan_y = u / f
    print(f"{name:25s} @ ({x:6.1f}, {y:6.1f}, {z:6.1f}): f={f:7.1f}m -> screen tan=({tan_x:6.3f}, {tan_y:6.3f})")

test_pt(0.0, 50.0, "Near Basin Drop")
test_pt(100.0, 300.0, "Mid Basin Floor")
test_pt(350.0, 250.0, "Right Cliff Buttress")
test_pt(400.0, 1200.0, "Cirque Headwall")
test_pt(600.0, 2800.0, "Alpine Horn Beta")
test_pt(1400.0, 2700.0, "Alpine Horn Alpha")
