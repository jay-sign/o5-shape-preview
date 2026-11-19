import bpy
import os
import time
from mathutils import Vector, Euler

t0 = time.time()
bpy.ops.wm.open_mainfile(filepath="scene.blend")
scene = bpy.context.scene

# Configure Cycles
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.preview_samples = 16
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transparent_max_bounces = 4
scene.cycles.volume_bounces = 0

scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100

# 1. Main Hero Render
main_path = os.path.abspath("preview_main.png")
scene.render.filepath = main_path
print("Rendering preview_main.png...")
bpy.ops.render.render(write_still=True)
print(f"preview_main.png saved ({time.time() - t0:.1f}s)")

# 2. Perspective Overview Render
t1 = time.time()
cam_p_data = bpy.data.cameras.new("Cam_Perspective")
cam_p_data.lens = 28.0
cam_p_obj = bpy.data.objects.new("Cam_Perspective", cam_p_data)
scene.collection.objects.link(cam_p_obj)
cam_p_obj.location = (2.60, -3.80, 2.10)
p_dir = Vector((-0.40, 0.60, 0.90)) - cam_p_obj.location
cam_p_obj.rotation_euler = p_dir.to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam_p_obj

persp_path = os.path.abspath("preview_perspective.png")
scene.render.filepath = persp_path
print("Rendering preview_perspective.png...")
bpy.ops.render.render(write_still=True)
print(f"preview_perspective.png saved ({time.time() - t1:.1f}s)")

# 3. Hero Island Closeup
t2 = time.time()
cam_h_data = bpy.data.cameras.new("Cam_Hero")
cam_h_data.lens = 45.0
cam_h_obj = bpy.data.objects.new("Cam_Hero", cam_h_data)
scene.collection.objects.link(cam_h_obj)
cam_h_obj.location = (0.35, -0.40, 1.25)
h_dir = Vector((-0.20, 0.90, 0.72)) - cam_h_obj.location
cam_h_obj.rotation_euler = h_dir.to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam_h_obj

hero_path = os.path.abspath("preview_hero_island.png")
scene.render.filepath = hero_path
print("Rendering preview_hero_island.png...")
bpy.ops.render.render(write_still=True)
print(f"preview_hero_island.png saved ({time.time() - t2:.1f}s)")

print(f"All preview renders completed in {time.time() - t0:.1f}s")
