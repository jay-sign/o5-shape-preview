import bpy
import sys
import os

print("Starting render script...")
filepath = os.path.abspath("scene.blend")
print(f"Loading {filepath}...")
bpy.ops.wm.open_mainfile(filepath=filepath)

scene = bpy.context.scene
print("Scene loaded:", scene.name)
print("Camera:", scene.camera.name if scene.camera else "None")
print("Render engine:", scene.render.engine)

scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'

out_file = os.path.abspath("preview_perspective.png")
scene.render.filepath = out_file
print("Rendering to:", out_file)

try:
    # Use CYCLES or BLENDER_EEVEE
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 64
    scene.cycles.device = 'CPU'
    bpy.ops.render.render(write_still=True)
    print("Cycles Render finished!")
except Exception as e:
    print("Cycles render failed:", e)
    try:
        scene.render.engine = 'BLENDER_EEVEE'
        bpy.ops.render.render(write_still=True)
        print("EEVEE Render finished!")
    except Exception as e2:
        print("EEVEE render failed:", e2)

print("File exists:", os.path.exists(out_file))
if os.path.exists(out_file):
    print("File size:", os.path.getsize(out_file))
