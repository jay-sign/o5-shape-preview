import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler
import random

def river_cx(y):
    return 1.0 + 0.38 * y + 0.0032 * y * y

def river_w(y):
    return 24.0 + 4.0 * math.sin(y * 0.06)

def get_terrain_z(x, y):
    cx = river_cx(y)
    w = river_w(y)
    xl = cx - w * 0.5
    xr = cx + w * 0.5
    
    # Rainforest Plateau & Cliff
    if x < xl:
        d = xl - x
        z_cliff = 5.2 * math.tanh(d / 0.9)
        z_plat = 5.2 + 0.7 * math.sin(x * 0.07) * math.cos(y * 0.06) + 0.3 * math.sin((x - y) * 0.04)
        z = z_cliff + (z_plat - 5.2) * min(1.0, d / 3.0)
        
        # Slump blocks
        s1 = math.exp(-((x - (xl + 0.5))**2 + (y - (-4.0))**2) / 3.0) * 0.9
        s2 = math.exp(-((x - (xl + 0.8))**2 + (y - 22.0)**2) / 4.0) * 1.1
        return z + s1 + s2
        
    # Savanna Point Bar & Grassland
    elif x > xr:
        d = x - xr
        z_slope = 1.8 * min(1.0, d / 8.0) ** 0.8
        z_plain = 1.8 + 0.4 * math.sin(x * 0.05) + 0.3 * math.cos(y * 0.04) + 0.2 * math.sin((x + y) * 0.06)
        z = z_slope + (z_plain - 1.8) * min(1.0, max(0.0, (d - 5.0) / 10.0))
        
        # Animal trail depression near (x ~ xr + 3, y ~ -10)
        trail_dist = abs((y + 10.0) - 0.4 * (x - xr))
        if d < 12.0 and trail_dist < 0.6:
            trail_dip = 0.15 * (math.cos(trail_dist / 0.6 * math.pi * 0.5) ** 2)
            z -= trail_dip
        return z
        
    # Riverbed
    else:
        u = (x - xl) / w # 0 to 1
        # Asymmetrical thalweg: minimum at u=0.15, value = -2.8m
        if u < 0.15:
            t = u / 0.15
            z = -0.5 - 2.3 * (math.sin(t * math.pi * 0.5) ** 1.5)
        else:
            t = (u - 0.15) / 0.85
            # smoothly rise from -2.8 to 0.0
            z = -2.8 + 2.8 * (t ** 0.8)
        # small riverbed ripples
        z += 0.06 * math.sin(x * 0.8 + y * 0.4)
        return z

def test_elevation():
    cam_x, cam_y = -4.20, -11.50
    cx = river_cx(cam_y)
    w = river_w(cam_y)
    print(f"Cam at ({cam_x}, {cam_y}): river cx={cx:.2f}, xl={cx-w/2:.2f}, xr={cx+w/2:.2f}, z_ground={get_terrain_z(cam_x, cam_y):.3f}")
    print(f"Hero nurse log start (-6.2, -13.0): z={get_terrain_z(-6.2, -13.0):.3f}")
    print(f"Midground snag (+4.2, +2.8): z={get_terrain_z(4.2, 2.8):.3f}")
    print(f"Far Savanna (30, 20): z={get_terrain_z(30, 20):.3f}")
    print(f"Far Rainforest (-30, 20): z={get_terrain_z(-30, 20):.3f}")

if __name__ == "__main__":
    test_elevation()
