import bpy
import os
import time

blend_path = os.path.abspath("scene.blend")
if os.path.exists(blend_path):
    bpy.ops.wm.open_mainfile(filepath=blend_path)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
cycles = scene.cycles
cycles.samples = 64
cycles.adaptive_threshold = 0.05
cycles.use_denoising = True
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.filepath = os.path.abspath("preview_main.png")

start = time.time()
bpy.ops.render.render(write_still=True)
print(f"Render finished in {time.time() - start:.2f}s")
