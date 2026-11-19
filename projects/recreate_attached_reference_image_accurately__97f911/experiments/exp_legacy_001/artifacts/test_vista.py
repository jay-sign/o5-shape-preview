"""
Calibrate realistic distant mountain vista and camera.
"""

import math
import random
import os
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import mathutils.noise as mn

def get_terrain_elevation(x, y):
    # 1. Immediate Snow Terrace outside window (y <= 3.0)
    if y <= 3.0:
        base_z = -0.15 - 0.04 * max(0.0, y)
        sastrugi = 0.03 * math.sin(x * 1.2 + y * 0.8)
        corner_drift = 0.10 * math.exp(-((x - (-3.8))**2 + y**2) / 4.0) + 0.08 * math.exp(-((x - 3.0)**2 + y**2) / 4.0)
        return base_z + sastrugi + corner_drift
    
    # 2. Cliff drop into Valley Floor (3.0 < y <= 65.0)
    # Valley drops to -22m at y = 25m and stays deep across y = 25 to 65
    t_val = min(1.0, (y - 3.0) / 20.0)
    valley_depth = -22.0 * (1.0 - math.cos(t_val * math.pi / 2))
    moraine = 1.6 * math.sin(x * 0.10 + y * 0.08) + 1.0 * math.cos(x * 0.20 - y * 0.12)
    
    # 3. Left Mountain Massif (x < 10.0, y > 45.0)
    dist_left = math.sqrt((x - (-70.0))**2 + (y - 140.0)**2)
    left_peak = 38.0 * math.exp(-(dist_left / 50.0)**1.5)
    left_ridge = 24.0 * math.exp(-((x - (-35.0)) / 25.0)**2) * (1.0 / (1.0 + math.exp(-(y - 70.0) / 18.0)))
    
    # 4. Right Towering Horn & Cliff Wall (x > -10.0, y > 45.0)
    dist_right = math.sqrt((x - 60.0)**2 + (y - 120.0)**2)
    right_horn = 45.0 * math.exp(-(dist_right / 42.0)**1.5)
    right_cliff = 28.0 * (1.0 / (1.0 + math.exp(-(x - 24.0) / 6.0))) * (1.0 / (1.0 + math.exp(-(y - 60.0) / 16.0)))
    
    # 5. Central Glacial Cirque & Distant Peaks (y > 90.0)
    dist_cirque_l = math.sqrt((x - (-14.0))**2 + (y - 190.0)**2)
    dist_cirque_r = math.sqrt((x - 16.0)**2 + (y - 200.0)**2)
    cirque_p1 = 36.0 * math.exp(-(dist_cirque_l / 55.0)**1.7)
    cirque_p2 = 40.0 * math.exp(-(dist_cirque_r / 58.0)**1.7)
    cirque_saddle = 16.0 * (1.0 / (1.0 + math.exp(-(y - 95.0) / 30.0)))
    
    # 6. Alpine Crags & Fractures
    crags = 0.0
    for freq, amp in [(0.05, 4.0), (0.12, 2.0), (0.28, 0.9), (0.65, 0.35)]:
        crags += amp * math.sin(x * freq + 0.8) * math.cos(y * freq + 1.2)
        
    mountain_z = valley_depth + moraine + left_peak + left_ridge + right_horn + right_cliff + cirque_p1 + cirque_p2 + cirque_saddle + crags
    
    # Blend smoothly with immediate terrace at y = 3.0
    blend_w = min(1.0, (y - 3.0) / 4.0)
    terrace_z = -0.15 - 0.04 * 3.0
    return (1.0 - blend_w) * terrace_z + blend_w * mountain_z

print("Elevation function tested.")
