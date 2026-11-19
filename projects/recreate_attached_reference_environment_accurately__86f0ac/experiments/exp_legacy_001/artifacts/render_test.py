import bpy
import os
import sys

blend_path = os.path.abspath("scene.blend")
print(f"Loading {blend_path}")
bpy.ops.wm.open_mainfile(filepath=blend_path)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.render.resolution_x = 960
scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'

out_path = os.path.abspath("preview_perspective.png")
scene.render.filepath = out_path
print(f"Rendering to {out_path} ...")
sys.stdout.flush()
bpy.ops.render.render(write_still=True)
print(f"Done! Exists: {os.path.exists(out_path)}, Size: {os.path.getsize(out_path) if os.path.exists(out_path) else 0}")
