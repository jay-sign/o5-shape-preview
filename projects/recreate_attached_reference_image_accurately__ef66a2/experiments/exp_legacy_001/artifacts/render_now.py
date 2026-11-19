import bpy
import time
import os

print("Opening scene.blend...", flush=True)
bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = os.path.abspath("render_now.png")

t0 = time.time()
print("Starting render...", flush=True)
bpy.ops.render.render(write_still=True)
t1 = time.time()
print(f"Render completed in {t1 - t0:.2f}s, saved to {scene.render.filepath}", flush=True)
