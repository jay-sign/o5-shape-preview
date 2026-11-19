import bpy
import os

blend_path = os.path.abspath("scene.blend")
out_path = os.path.abspath("render_preview.png")

bpy.ops.wm.open_mainfile(filepath=blend_path)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.filepath = out_path
bpy.ops.render.render(write_still=True)
print("Rendered preview with Cycles successfully to:", out_path)
