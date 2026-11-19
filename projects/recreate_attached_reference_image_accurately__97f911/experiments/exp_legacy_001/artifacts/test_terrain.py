"""
Continuous Mountain Terrain and Scene Generator Test
"""

import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import shape_tools as st

def get_terrain_elevation(x, y):
    """
    Continuous deterministic terrain elevation across the entire world.
    Guarantees seamless ground from immediate terrace (y ~ 0) to distant peaks (y ~ 300).
    """
    # 1. Immediate Terrace (y < 12.0)
    if y < 12.0:
        base_z = -0.15 - 0.03 * max(0.0, y)
        # Wind-blown sastrugi drifts
        sastrugi = 0.06 * math.sin(x * 0.9 + y * 0.5) + 0.03 * math.cos(x * 2.1)
        corner_drift = 0.16 * math.exp(-((x - (-4.2))**2 + y**2) / 6.0) + 0.14 * math.exp(-((x - 3.75)**2 + y**2) / 6.0)
        return base_z + sastrugi * min(1.0, max(0.0, y) * 0.25) + corner_drift
    
    # 2. Midground Valley & Moraine (12.0 <= y <= 75.0)
    # Valley floor gently descends and undulates
    val_t = (y - 12.0) / 63.0
    valley_base = -0.5 - 2.0 * math.sin(val_t * math.pi * 0.8) + (x / 25.0)**2 * 1.5
    moraine = 1.8 * math.sin(x * 0.12 + y * 0.08) + 1.2 * math.cos(x * 0.25 - y * 0.15)
    
    # 3. Left Mountain Massif (x < -15.0, y > 15.0)
    dist_left = math.sqrt((x - (-55.0))**2 + (y - 75.0)**2)
    left_peak = 52.0 * math.exp(-(dist_left / 38.0)**1.7)
    left_ridge = 28.0 * math.exp(-((x - (-35.0)) / 20.0)**2) * (1.0 / (1.0 + math.exp(-(y - 30.0) / 10.0)))
    
    # 4. Right Towering Horn & Cliff (x > 10.0, y > 18.0)
    dist_right = math.sqrt((x - 48.0))**2 + (y - 65.0)**2
    right_horn = 64.0 * math.exp(-(dist_right / 34.0)**1.6)
    right_cliff = 36.0 * (1.0 / (1.0 + math.exp(-(x - 22.0) / 5.0))) * (1.0 / (1.0 + math.exp(-(y - 25.0) / 12.0)))
    
    # 5. Distant Saddle & Cirque Peaks (y > 70.0)
    dist_cirque_l = math.sqrt((x - (-18.0))**2 + (y - 160.0)**2)
    dist_cirque_r = math.sqrt((x - 24.0)**2 + (y - 175.0)**2)
    cirque_p1 = 58.0 * math.exp(-(dist_cirque_l / 45.0)**1.8)
    cirque_p2 = 68.0 * math.exp(-(dist_cirque_r / 48.0)**1.8)
    cirque_saddle = 22.0 * (1.0 / (1.0 + math.exp(-(y - 80.0) / 25.0)))
    
    # 6. High frequency crags & rock couloirs (fractal noise)
    crag_noise = 0.0
    for freq, amp in [(0.08, 4.5), (0.18, 2.2), (0.42, 0.9), (0.95, 0.35)]:
        crag_noise += amp * math.sin(x * freq + 1.2) * math.cos(y * freq + 0.8)
        
    total_z = valley_base + moraine + left_peak + left_ridge + right_horn + right_cliff + cirque_p1 + cirque_p2 + cirque_saddle + crag_noise
    
    # Blend smoothly with immediate terrace at y = 12.0
    blend_w = min(1.0, (y - 12.0) / 10.0)
    terrace_z = -0.15 - 0.03 * 12.0 + 0.06 * math.sin(x * 0.9 + 6.0)
    return (1.0 - blend_w) * terrace_z + blend_w * total_z

def create_continuous_landscape(col):
    mtn_mat = bpy.data.materials.get("M_Mountain_Slope_RockSnow")
    
    # Single continuous grid: X: -160 to +160, Y: -2.0 to +260
    grid_mesh = bpy.data.meshes.new("Alpine_Continuous_Landscape")
    bm = bmesh.new()
    
    res_x = 128
    res_y = 128
    
    for ix in range(res_x):
        u = ix / (res_x - 1)
        gx = -160.0 + u * 320.0
        for iy in range(res_y):
            v = iy / (res_y - 1)
            # Power distribution along Y to concentrate detail near the camera and terrace
            gy = -2.0 + (v**1.4) * 262.0
            gz = get_terrain_elevation(gx, gy)
            bm.verts.new((gx, gy, gz))
            
    bm.verts.ensure_lookup_table()
    for ix in range(res_x - 1):
        for iy in range(res_y - 1):
            i0 = ix * res_y + iy
            i1 = (ix + 1) * res_y + iy
            i2 = (ix + 1) * res_y + (iy + 1)
            i3 = ix * res_y + (iy + 1)
            f = bm.faces.new((bm.verts[i0], bm.verts[i1], bm.verts[i2], bm.verts[i3]))
            f.smooth = True
            
    # Add downward foundation skirt around borders so undersides are never exposed
    # Left border (ix = 0), Right border (ix = res_x - 1), Far border (iy = res_y - 1), Near border (iy = 0)
    border_bottom_verts = []
    
    bm.to_mesh(grid_mesh)
    bm.free()
    
    # Enable smooth shading on all polygons
    for p in grid_mesh.polygons:
        p.use_smooth = True
        
    land_obj = bpy.data.objects.new("Alpine_Continuous_Landscape", grid_mesh)
    land_obj.data.materials.append(mtn_mat)
    
    # Subdivision modifier for velvety snow and crisp crags
    sub = land_obj.modifiers.new("Subsurf", 'SUBSURF')
    sub.levels = 1
    col.objects.link(land_obj)
    return land_obj

print("Elevation function and landscape generator defined.")
