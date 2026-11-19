import bpy
import os

bpy.ops.wm.open_mainfile(filepath='scene.blend')
scene = bpy.context.scene
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.filepath = os.path.abspath('render_hero.png')
scene.render.image_settings.file_format = 'PNG'
scene.render.engine = 'BLENDER_EEVEE'

print("Rendering scene from camera:", scene.camera.name)
bpy.ops.render.render(write_still=True)
print("Render finished, saved to:", scene.render.filepath)
