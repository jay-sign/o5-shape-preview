"""
Camera and framing calibration test
"""
import bpy
import math

bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Hero_Anime_Camera')
if cam:
    # Camera position and rotation test
    cam.location = (-8.5, -20.0, 5.2)
    dx = 1.0 - (-8.5)
    dy = 2.0 - (-20.0)
    yaw = math.atan2(dx, dy)
    cam.rotation_euler = (math.radians(90.0), 0.0, -yaw)
    cam.data.lens = 45.0
    cam.data.shift_y = 0.26
    
    scene = bpy.context.scene
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.filepath = 'test_cam_frame.png'
    scene.render.engine = 'BLENDER_EEVEE'
    bpy.ops.render.render(write_still=True)
    print("Test frame rendered.")
