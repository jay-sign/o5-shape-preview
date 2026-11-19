import bpy
import os
import time

t0 = time.time()
bpy.ops.wm.open_mainfile(filepath="scene.blend")
scene = bpy.context.scene

scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transparent_max_bounces = 4
scene.cycles.volume_bounces = 0
scene.cycles.volume_step_rate = 3.0

scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100

out_path = os.path.abspath("preview_main.png")
scene.render.filepath = out_path
print("Rendering to:", out_path)
bpy.ops.render.render(write_still=True)
print(f"Rendered in {time.time() - t0:.2f}s")
