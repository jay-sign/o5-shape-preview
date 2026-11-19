import bpy
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

earth = bpy.data.objects.get("Planet_Earth")
# Testing Z = -355 for 50/50 split
earth.location = (-450.0, 100.0, -355.0)
earth.scale = (3.333, 3.333, 3.333) # 500m radius
earth.rotation_euler = (math.radians(10.0), math.radians(-10.0), math.radians(140.0))

# Also adjust materials to make interior darker, cool slate grey
mat_wall = bpy.data.materials.get("Mat_PVDF_Wall_Panels")
if mat_wall:
    bsdf = mat_wall.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.28, 0.35, 0.42, 1.0) # Sleek cool dark aerospace slate
        bsdf.inputs['Roughness'].default_value = 0.16

mat_ceiling = bpy.data.materials.get("Mat_Ceiling_Composite")
if mat_ceiling:
    bsdf = mat_ceiling.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.12, 0.16, 0.20, 1.0) # Darker slate ceiling

mat_floor = bpy.data.materials.get("Mat_Epoxy_Floor_Deck")
if mat_floor:
    bsdf = mat_floor.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.18, 0.23, 0.28, 1.0) # Darker epoxy deck

# Exposure & fill lights
fill = bpy.data.objects.get("Earthshine_Fill_Obj")
if fill:
    fill.data.energy = 18.0
    fill.data.color = (0.05, 0.45, 0.75) # Dark blue/cyan fill

scene = bpy.context.scene
scene.view_settings.exposure = -0.3
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.cycles.samples = 16
scene.render.filepath = os.path.abspath("test_moody_5050.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_moody_5050.png", flush=True)
