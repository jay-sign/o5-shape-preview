import bpy
import bmesh
import math
import os
import random
from mathutils import Vector, Matrix, Euler
import shape_tools as st

random.seed(42)

# ==============================================================================
# 1. MATHEMATICAL TERRAIN ELEVATION & TRACK SPLINE
# ==============================================================================

def get_track_point(t):
    """
    S-curve track starting at bottom center-left, passing platform, curving northeast.
    """
    y = t
    x = 0.35 + 0.055 * y + 0.0058 * (y ** 2) - 0.000032 * (y ** 3)
    z = get_terrain_z(x, y)
    return Vector((x, y, z))

def get_track_tangent(t, delta=0.1):
    p1 = get_track_point(t - delta)
    p2 = get_track_point(t + delta)
    tangent = (p2 - p1).normalized()
    normal = Vector((-tangent.y, tangent.x, 0.0)).normalized()
    return tangent, normal

def get_terrain_z(x, y):
    """SINGLE SOURCE OF TRUTH FOR TERRAIN HEIGHT."""
    # 1. Station Platform Footing Area
    if -4.5 <= x <= -0.5 and -3.0 <= y <= 8.5:
        return 0.0

    track_x = 0.35 + 0.055 * y + 0.0058 * (y ** 2) - 0.000032 * (y ** 3)
    dist_track = abs(x - track_x)

    base_z = 0.0

    # Left grassy bank framing
    if x < -1.5 and y < 0.0:
        base_z += 0.32 * math.exp(-((x + 3.2)**2) / 5.0) * math.exp(-((y + 3.0)**2) / 6.0)

    # Right meadow
    if x > 1.2 and y < 8.0:
        base_z += 0.12 + 0.04 * math.sin(x * 0.7) + 0.02 * math.cos(y * 0.5)

    # Rolling Hills & Terraces
    if y >= 6.0:
        dy = y - 6.0
        hill_rise = 0.055 * dy + 0.0011 * (dy ** 2)
        step_wave = 0.35 * math.sin(dy * 0.35 + x * 0.12)
        undulation = 0.50 * math.sin(x * 0.10) * math.cos(dy * 0.14) + 0.25 * math.sin((x + dy) * 0.07)
        base_z += hill_rise + step_wave + undulation

    # Distant Mountains
    if y >= 50.0:
        my = y - 50.0
        r1 = 14.0 * math.exp(-((x - 20.0)**2) / 600.0) * (my / 35.0)
        r2 = 28.0 * math.exp(-((x + 28.0)**2) / 900.0) * ((my + 10.0) / 35.0)
        r3 = 48.0 * (1.0 + 0.3 * math.sin(x * 0.04)) * (my / 50.0)
        base_z += min(r1 + r2 + r3, 80.0)

    # Track cutting
    if dist_track < 2.0 and y < 45.0:
        factor = min(1.0, dist_track / 1.8)
        track_level = 0.0 + 0.028 * y + 0.00035 * (y ** 2)
        base_z = base_z * factor + track_level * (1.0 - factor)

    if not (-3.8 <= x <= -0.5 and -2.5 <= y <= 8.0):
        base_z += 0.02 * math.sin(x * 2.5 + y * 1.8)

    return float(base_z)

# Ensure texture images
import generate_textures
