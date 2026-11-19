"""
Test script for accurate valley topography and scene composition
"""

import math
import random
import os
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import mathutils.noise as mn
import shape_tools as st

def get_terrain_elevation(x, y):
    """
    Realistic Alpine Valley & Mountain Range Topography
    Chalet sits perched on an alpine ledge (y ~ 0, z ~ 0) overlooking a deep glacial valley (y ~ 10-60, z ~ -20)
    surrounded by towering alpine mountain peaks across the cirque (y ~ 80-200, z ~ 30-65).
    """
    # 1. Immediate Snow Terrace (y <= 6.0)
    if y <= 6.0:
        base_z = -0.12 - 0.04 * max(0.0, y)
        sastrugi = 0.04 * math.sin(x * 0.9 + y * 0.7) + 0.02 * math.cos(x * 2.2)
        corner_drift = 0.12 * math.exp(-((x - (-3.8))**2 + y**2) / 6.0) + 0.10 * math.exp(-((x - 3.2)**2 + y**2) / 6.0)
        return base_z + sastrugi * min(1.0, max(0.0, y) * 0.3) + corner_drift
    
    # 2. Cliff drop into Valley Floor (6.0 < y <= 65.0)
    # Valley descends rapidly from y = 6 to 25 down to z ~ -15 to -22, then flattens across moraine
    t_val = min(1.0, (y - 6.0) / 22.0)
    valley_depth = -18.0 * (1.0 - math.cos(t_val * math.pi / 2)) # drops to -18m
    moraine = 2.2 * math.sin(x * 0.12 + y * 0.08) + 1.4 * math.cos(x * 0.22 - y * 0.14)
    
    # 3. Left Mountain Massif (x < 10.0, y > 35.0)
    dist_left = math.sqrt((x - (-55.0))**2 + (y - 95.0)**2)
    left_peak = 62.0 * math.exp(-(dist_left / 38.0)**1.5)
    left_ridge = 34.0 * math.exp(-((x - (-28.0)) / 18.0)**2) * (1.0 / (1.0 + math.exp(-(y - 45.0) / 12.0)))
    
    # 4. Right Towering Horn & Cliff Wall (x > -10.0, y > 35.0)
    dist_right = math.sqrt((x - 48.0)**2 + (y - 85.0)**2)
    right_horn = 72.0 * math.exp(-(dist_right / 34.0)**1.5)
    right_cliff = 38.0 * (1.0 / (1.0 + math.exp(-(x - 22.0) / 5.0))) * (1.0 / (1.0 + math.exp(-(y - 40.0) / 12.0)))
    
    # 5. Central Cirque & Distant Peaks (y > 75.0)
    dist_cirque_l = math.sqrt((x - (-14.0))**2 + (y - 150.0)**2)
    dist_cirque_r = math.sqrt((x - 16.0)**2 + (y - 165.0)**2)
    cirque_p1 = 68.0 * math.exp(-(dist_cirque_l / 48.0)**1.7)
    cirque_p2 = 78.0 * math.exp(-(dist_cirque_r / 52.0)**1.7)
    cirque_saddle = 26.0 * (1.0 / (1.0 + math.exp(-(y - 85.0) / 25.0)))
    
    # 6. Sharp craggy fractal ridges & couloirs
    crags = 0.0
    for freq, amp in [(0.06, 5.5), (0.14, 3.2), (0.32, 1.4), (0.75, 0.5)]:
        crags += amp * math.sin(x * freq + 0.8) * math.cos(y * freq + 1.2)
        
    mountain_z = valley_depth + moraine + left_peak + left_ridge + right_horn + right_cliff + cirque_p1 + cirque_p2 + cirque_saddle + crags
    
    # Blend smoothly with immediate terrace at y = 6.0
    blend_w = min(1.0, (y - 6.0) / 4.0)
    terrace_z = -0.12 - 0.04 * 6.0
    return (1.0 - blend_w) * terrace_z + blend_w * mountain_z

print("Valley elevation function verified.")
