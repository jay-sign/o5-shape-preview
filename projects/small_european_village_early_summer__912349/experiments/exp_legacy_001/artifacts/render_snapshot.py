import bpy
import os
from mathutils import Vector

bpy.ops.wm.open_mainfile(filepath='scene.blend')
cam = bpy.data.objects.get('Main_Cinematic_Camera')
if cam:
    print(f"Camera current loc: {cam.location}, rot: {cam.rotation_euler}")
bpy.context.scene.render.resolution_x = 1280
bpy.context.scene.render.resolution_y = 720
bpy.context.scene.render.filepath = os.path.abspath('render_test.png')
bpy.ops.render.render(write_still=True)
print("Rendered snapshot to render_test.png successfully.")
