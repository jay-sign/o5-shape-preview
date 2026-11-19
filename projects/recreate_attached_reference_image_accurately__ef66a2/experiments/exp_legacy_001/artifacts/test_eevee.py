import bpy
import os
import time

blend_path = os.path.abspath("scene.blend")
bpy.ops.wm.open_mainfile(filepath=blend_path)

scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = os.path.abspath("render_eevee.png")

t0 = time.time()
print("Rendering EEVEE preview...")
bpy.ops.render.render(write_still=True)
print(f"EEVEE Render completed in {time.time() - t0:.2f}s")
