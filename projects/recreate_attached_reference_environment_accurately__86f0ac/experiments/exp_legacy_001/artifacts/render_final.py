import bpy
import os

bpy.ops.wm.open_mainfile(filepath="scene.blend")
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 28
scene.cycles.preview_samples = 14
scene.cycles.use_denoising = True
scene.render.resolution_x = 1920
scene.render.resolution_y = 1280

render_path = os.path.abspath("real_final_view.png")
scene.render.filepath = render_path
bpy.ops.render.render(write_still=True)
print(f"Real final render saved to {render_path}")
