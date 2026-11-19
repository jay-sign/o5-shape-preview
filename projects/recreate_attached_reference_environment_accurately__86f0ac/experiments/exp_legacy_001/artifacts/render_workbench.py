import bpy
import bmesh
import math
import os
from mathutils import Vector, Euler

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Set up workbench render with cavity/shadow to see pure geometry clearly!
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'MATCAP'
scene.display.shading.studio_light = 'clay_warm.exr'
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = 'BOTH'
scene.display.shading.cavity_valley_factor = 2.0
scene.display.shading.cavity_ridge_factor = 2.0
scene.render.resolution_x = 1280
scene.render.resolution_y = 853

cam_data = bpy.data.cameras.new("CAM_Test")
cam_data.lens = 28.0
cam_obj = bpy.data.objects.new("CAM_Test", cam_data)
cam_obj.location = Vector((0.0, -2.6, 1.15))
cam_obj.rotation_euler = Euler((math.radians(87.0), math.radians(0.0), math.radians(2.0)), 'XYZ')
bpy.context.scene.collection.objects.link(cam_obj)
scene.camera = cam_obj

# Let's run the exact geometry creation from build_scene_test.py
# (which worked in test_render.png)
import build_scene_test
build_scene_test.build_scene()

scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.camera = bpy.data.objects["CAM_Main_Viewpoint"]

render_path = os.path.abspath("workbench_test.png")
scene.render.filepath = render_path
bpy.ops.render.render(write_still=True)
print(f"Workbench render saved to {render_path}")
