import bpy
import os
import time

blend_path = os.path.abspath("scene.blend")
bpy.ops.wm.open_mainfile(filepath=blend_path)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.render.threads_mode = 'AUTO'
scene.cycles.samples = 24
scene.cycles.preview_samples = 12
scene.cycles.use_denoising = True
scene.cycles.denoiser = 'OPENIMAGEDENOISE'

scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = os.path.abspath("render_test.png")

t0 = time.time()
print("Rendering preview from scene.blend...")
bpy.ops.render.render(write_still=True)
print(f"Render completed in {time.time() - t0:.2f}s -> {scene.render.filepath}")
