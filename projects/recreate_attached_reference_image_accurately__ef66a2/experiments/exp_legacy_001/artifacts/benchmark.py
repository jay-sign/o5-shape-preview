import bpy
import os
import time

blend_path = os.path.abspath("scene.blend")
bpy.ops.wm.open_mainfile(filepath=blend_path)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.render.threads_mode = 'AUTO'
scene.cycles.samples = 16
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 3
scene.cycles.transmission_bounces = 2
scene.cycles.transparent_max_bounces = 4
scene.cycles.use_denoising = False # No OIDN overhead for quick preview
scene.cycles.use_light_tree = False # Light tree is slow on CPU with few lights

scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.render.resolution_percentage = 100
scene.render.filepath = os.path.abspath("render_fast.png")

t0 = time.time()
print("Starting fast Cycles render...")
bpy.ops.render.render(write_still=True)
print(f"Render finished in {time.time() - t0:.2f}s")
