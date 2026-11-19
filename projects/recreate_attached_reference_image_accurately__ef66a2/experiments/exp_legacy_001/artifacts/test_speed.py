import bpy
import time
import os

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
cam_data = bpy.data.cameras.new("Cam")
cam_obj = bpy.data.objects.new("Cam", cam_data)
cam_obj.location = (0, -5, 0)
cam_obj.rotation_euler = (1.5708, 0, 0)
bpy.context.scene.collection.objects.link(cam_obj)
bpy.context.scene.camera = cam_obj

light_data = bpy.data.lights.new("Sun", 'SUN')
light_obj = bpy.data.objects.new("Sun", light_data)
bpy.context.scene.collection.objects.link(light_obj)

bpy.context.scene.render.engine = 'CYCLES'
bpy.context.scene.cycles.samples = 16
bpy.context.scene.render.threads_mode = 'FIXED'
bpy.context.scene.render.threads = 12
bpy.context.scene.render.resolution_x = 640
bpy.context.scene.render.resolution_y = 360
bpy.context.scene.render.filepath = os.path.abspath("test_fast.png")

t0 = time.time()
bpy.ops.render.render(write_still=True)
print("Rendered in:", time.time() - t0)
