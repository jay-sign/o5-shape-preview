import bpy
import os

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.filepath = os.path.abspath("final_scene_render.png")
bpy.ops.render.render(write_still=True)
print("Saved final_scene_render.png")
