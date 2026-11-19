import bpy
import bmesh
import math
import os

bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Hero_Anime_Camera')
if cam:
    # Set camera at scenic elevated vantage point
    cam.location = (-7.0, -28.0, 11.5)
    target = (0.5, 4.0, 12.0)
    
    # Calculate yaw and pitch towards target
    dx = target[0] - cam.location.x
    dy = target[1] - cam.location.y
    dz = target[2] - cam.location.z
    dist_xy = math.hypot(dx, dy)
    
    yaw = math.atan2(dx, dy)
    pitch = math.atan2(dz, dist_xy)
    
    cam.rotation_euler = (math.radians(90.0) - pitch, 0.0, -yaw)
    cam.data.lens = 28.0
    cam.data.shift_y = 0.05
    
    scene = bpy.context.scene
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.filepath = os.path.abspath('test_elevated_cam.png')
    scene.render.engine = 'BLENDER_EEVEE'
    bpy.ops.render.render(write_still=True)
    print("Rendered elevated view.")
