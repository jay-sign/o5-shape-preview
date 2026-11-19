"""
Full Amphitheater Framing Test
"""
import bpy
import bmesh
import math
import os

bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Hero_Anime_Camera')
if cam:
    cam.location = (-4.8, -30.0, 6.2)
    dx = 0.5 - (-4.8)
    dy = -1.0 - (-30.0)
    yaw = math.atan2(dx, dy)
    cam.rotation_euler = (math.radians(90.0), 0.0, -yaw)
    cam.data.lens = 38.0
    cam.data.shift_y = 0.10
    
    scene = bpy.context.scene
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.filepath = os.path.abspath('test_amphitheater.png')
    scene.render.engine = 'BLENDER_EEVEE'
    bpy.ops.render.render(write_still=True)
    print("Rendered amphitheater frame.")
