import bpy
import os
import math
from mathutils import Vector, Euler

# Open scene.blend
blend_path = os.path.abspath("scene.blend")
bpy.ops.wm.open_mainfile(filepath=blend_path)

# Ensure render engine settings
try:
    bpy.context.scene.render.engine = 'BLENDER_EEVEE_NEXT'
except:
    bpy.context.scene.render.engine = 'BLENDER_EEVEE'

bpy.context.scene.render.resolution_x = 1280
bpy.context.scene.render.resolution_y = 720
bpy.context.scene.render.resolution_percentage = 100

out_dir = os.path.abspath(".")

# View 1: Main Hero Camera
cam_main = bpy.data.objects.get("Camera_Main_Shot")
if cam_main:
    bpy.context.scene.camera = cam_main
    bpy.context.scene.render.filepath = os.path.join(out_dir, "preview_main.png")
    bpy.ops.render.render(write_still=True)
    print("Rendered preview_main.png")

# View 2: Perspective View (Overview from 3/4 angle)
cam_persp_data = bpy.data.cameras.new("Cam_Persp")
cam_persp_data.lens = 35
cam_persp_obj = bpy.data.objects.new("Cam_Persp_Obj", cam_persp_data)
bpy.context.scene.collection.objects.link(cam_persp_obj)
cam_persp_obj.location = Vector((-5.0, -8.0, 4.5))
cam_persp_obj.rotation_euler = Euler((math.radians(65), math.radians(0), math.radians(-35)))
bpy.context.scene.camera = cam_persp_obj
bpy.context.scene.render.filepath = os.path.join(out_dir, "preview_perspective.png")
bpy.ops.render.render(write_still=True)
print("Rendered preview_perspective.png")

# View 3: Ground / Close-up View (Station bench, cat, bike, flowers)
cam_ground_data = bpy.data.cameras.new("Cam_Ground")
cam_ground_data.lens = 45
cam_ground_obj = bpy.data.objects.new("Cam_Ground_Obj", cam_ground_data)
bpy.context.scene.collection.objects.link(cam_ground_obj)
cam_ground_obj.location = Vector((0.2, -2.5, 0.75))
cam_ground_obj.rotation_euler = Euler((math.radians(82), math.radians(0), math.radians(-15)))
bpy.context.scene.camera = cam_ground_obj
bpy.context.scene.render.filepath = os.path.join(out_dir, "preview_ground.png")
bpy.ops.render.render(write_still=True)
print("Rendered preview_ground.png")

# View 4: Topdown View
cam_top_data = bpy.data.cameras.new("Cam_Top")
cam_top_data.lens = 30
cam_top_obj = bpy.data.objects.new("Cam_Top_Obj", cam_top_data)
bpy.context.scene.collection.objects.link(cam_top_obj)
cam_top_obj.location = Vector((2.0, 10.0, 25.0))
cam_top_obj.rotation_euler = Euler((0, 0, 0))
bpy.context.scene.camera = cam_top_obj
bpy.context.scene.render.filepath = os.path.join(out_dir, "preview_topdown.png")
bpy.ops.render.render(write_still=True)
print("Rendered preview_topdown.png")
