"""
Framing & Composition Calibration
"""
import bpy
import bmesh
import math
import random
import os
from mathutils import Vector, Euler, Matrix
import shape_tools as st

# Test script to verify camera framing
bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Hero_Anime_Camera')
if cam:
    cam.location = (-5.5, -26.0, 5.2)
    dx = 0.5 - (-5.5)
    dy = 0.0 - (-26.0)
    yaw = math.atan2(dx, dy)
    cam.rotation_euler = (math.radians(90.0), 0.0, -yaw)
    cam.data.lens = 42.0
    cam.data.shift_y = 0.14
    
    scene = bpy.context.scene
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.filepath = os.path.abspath('test_frame_wide.png')
    scene.render.engine = 'BLENDER_EEVEE'
    bpy.ops.render.render(write_still=True)
    print("Rendered wide frame.")
