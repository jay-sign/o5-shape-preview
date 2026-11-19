"""
Calibrate camera shot and view
"""
import bpy
import bmesh
import math
import os

bpy.ops.wm.open_mainfile(filepath='scene.blend')
scene = bpy.context.scene
cam = scene.camera
cam.location = (-0.15, -5.40, 1.12)
cam.rotation_euler = (math.radians(90.0), 0.0, math.radians(0.0))
cam.data.lens = 19.0
cam.data.sensor_width = 36.0
cam.data.sensor_height = 20.25  # 16:9 aspect ratio sensor
cam.data.shift_y = 0.035
cam.data.shift_x = 0.0
cam.data.dof.use_dof = False

scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath('preview_perspective.png')

bpy.ops.render.render(write_still=True)
print("Render complete!")
