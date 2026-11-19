"""
Test script to calibrate new mountain landscape topography and shader.
"""

import math
import random
import os
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import mathutils.noise as mn

def get_terrain_elevation(x, y):
    # 1. Immediate Terrace (y <= 3.5m)
    if y <= 3.5:
        base_z = -0.15 - 0.05 * max(0.0, y)
        sastrugi = 0.03 * math.sin(x * 1.5 + y * 1.0)
        drift = 0.08 * math.exp(-((x - (-3.8))**2 + y**2) / 4.0) + 0.06 * math.exp(-((x - 3.0)**2 + y**2) / 4.0)
        return base_z + sastrugi + drift
    
    # 2. Transition from terrace to midground
    t_edge = min(1.0, (y - 3.5) / 6.0)
    
    # 3. Left Mountain Flank (Dramatic rocky ridge & peak on left third)
    dist_left_main = math.sqrt((x - (-38.0))**2 + (y - 45.0)**2)
    left_main = 28.0 * math.exp(-(dist_left_main / 22.0)**1.4)
    # Left diagonal descending ridge towards center
    d_ridge_l = abs((x - (-5.0)) + 0.7 * (y - 20.0)) / math.sqrt(1 + 0.7**2)
    left_ridge = 14.0 * math.exp(-(d_ridge_l / 8.0)**2) * (1.0 / (1.0 + math.exp(-(y - 12.0) / 6.0))) * (1.0 / (1.0 + math.exp((x - 2.0) / 4.0)))
    
    # 4. Right Towering Mountain Horn & Cliff (Right third)
    dist_right_horn = math.sqrt((x - 32.0)**2 + (y - 42.0)**2)
    right_horn = 32.0 * math.exp(-(dist_right_horn / 20.0)**1.4)
    # Sheer vertical cliff wall facing the valley
    right_cliff = 16.0 * (1.0 / (1.0 + math.exp(-(x - 14.0) / 3.0))) * (1.0 / (1.0 + math.exp(-(y - 16.0) / 8.0)))
    
    # 5. Center Valley Basin (U-shaped glacial cirque)
    val_u = (x / 18.0)**2
    valley_base = -12.0 * (1.0 / (1.0 + math.exp(-(y - 10.0) / 5.0))) * math.exp(-val_u)
    
    # 6. Background Pyramidal Peaks (In the center/mid-distance)
    dist_bg1 = math.sqrt((x - (-8.0))**2 + (y - 85.0)**2)
    dist_bg2 = math.sqrt((x - 6.0)**2 + (y - 95.0)**2)
    dist_bg3 = math.sqrt((x - 22.0)**2 + (y - 105.0)**2)
    bg_peaks = (
        22.0 * math.exp(-(dist_bg1 / 24.0)**1.6) +
        25.0 * math.exp(-(dist_bg2 / 26.0)**1.6) +
        27.0 * math.exp(-(dist_bg3 / 28.0)**1.6) +
        8.0 * (1.0 / (1.0 + math.exp(-(y - 50.0) / 15.0)))
    )
    
    # 7. Natural Alpine Crags & Couloirs
    crags = 0.0
    for freq, amp in [(0.12, 3.8), (0.28, 2.0), (0.65, 0.9), (1.4, 0.4)]:
        crags += amp * (1.0 - abs(math.sin(x * freq + y * freq * 0.5))) * (1.0 / (1.0 + math.exp(-(y - 12.0) / 6.0)))
        
    total_z = valley_base + left_main + left_ridge + right_horn + right_cliff + bg_peaks + crags
    
    # Seamless blend with immediate terrace
    terrace_z = -0.15 - 0.05 * 3.5
    return (1.0 - t_edge) * terrace_z + t_edge * total_z

print("Testing mountain terrain elevation...")
for test_y in [2.0, 5.0, 15.0, 30.0, 50.0, 80.0]:
    print(f"y={test_y}: z(0)={get_terrain_elevation(0, test_y):.1f}, z(-25)={get_terrain_elevation(-25, test_y):.1f}, z(25)={get_terrain_elevation(25, test_y):.1f}")
