import bpy
import math
from mathutils import Vector, Euler
import os

bpy.ops.wm.open_mainfile(filepath="scene.blend")
scene = bpy.context.scene

# 1. Unhide ceiling and fluorescent fixtures
for obj in bpy.data.objects:
    if "Ceiling" in obj.name or "Fluorescent" in obj.name:
        obj.visible_camera = True
        print(f"Set visible_camera=True for {obj.name}")

# 2. Adjust Camera to perfectly frame the reference composition
cam = bpy.data.objects.get("Camera_Main_35mm")
if cam:
    cam.location = (1.65, -3.30, 1.20)
    target = Vector((-0.20, 1.50, 1.05))
    cam_dir = target - cam.location
    cam.rotation_euler = cam_dir.to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 32.0
    cam.data.dof.use_dof = False # Turn off DOF or set wide for crisp anime aesthetic
    print("Adjusted main camera")

# 3. Fix Annex Building position so it doesn't block the sun
annex = bpy.data.objects.get("EXT_School_Annex_Building")
if annex:
    annex.location = (-13.0, -1.0, -0.5)
    print("Moved annex building back")

# 4. Remove or tone down huge dust motes
dust = bpy.data.objects.get("FX_Dust_Motes_Field")
if dust:
    dust.hide_render = True # Disable snow flakes
    print("Hidden dust motes")

# 5. Fix Sun Angle and Lighting
sun_obj = bpy.data.objects.get("LIGHT_Sun_GoldenHour")
if sun_obj:
    sun_data = sun_obj.data
    sun_data.color = (1.0, 0.78, 0.48) # Warm golden hour sunlight
    sun_data.energy = 28.0
    sun_data.angle = math.radians(1.5)
    
    elev_rad = math.radians(22.0)
    azim_rad = math.radians(225.0)
    sun_dir = Vector((
        math.cos(elev_rad) * math.sin(azim_rad),
        math.cos(elev_rad) * math.cos(azim_rad),
        math.sin(elev_rad)
    ))
    rot_quat = (-sun_dir).to_track_quat('-Z', 'Y')
    sun_obj.rotation_euler = rot_quat.to_euler()
    print("Adjusted Sun light")

# 6. Add Window Portal / Warm Ambient Area Light outside left window
win_light_data = bpy.data.lights.new(name="LIGHT_Window_Fill", type='AREA')
win_light_data.shape = 'RECTANGLE'
win_light_data.size = 8.5
win_light_data.size_y = 2.6
win_light_data.color = (1.0, 0.88, 0.72)
win_light_data.energy = 800.0
win_light_obj = bpy.data.objects.new(name="LIGHT_Window_Fill", object_data=win_light_data)
scene.collection.objects.link(win_light_obj)
win_light_obj.location = (-3.8, 0.0, 1.6)
win_light_obj.rotation_euler = (0, math.radians(90), 0)

# 7. World Sky Dome
if scene.world and scene.world.node_tree:
    for node in scene.world.node_tree.nodes:
        if node.type == 'BACKGROUND':
            node.inputs["Color"].default_value = (0.55, 0.78, 1.0, 1.0)
            node.inputs["Strength"].default_value = 1.8

# 8. Floor bounce light
bounce_obj = bpy.data.objects.get("LIGHT_Parquet_Bounce_Fill")
if bounce_obj:
    bounce_obj.data.energy = 250.0
    bounce_obj.data.color = (1.0, 0.82, 0.55)

# Render test
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.render.resolution_x = 960
scene.render.resolution_y = 540

out_path = os.path.abspath("preview_test_lighting.png")
scene.render.filepath = out_path
bpy.ops.render.render(write_still=True)
print("Rendered to:", out_path)
