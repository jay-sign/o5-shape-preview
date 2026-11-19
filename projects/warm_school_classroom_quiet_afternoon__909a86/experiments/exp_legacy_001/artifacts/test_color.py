import bpy
import math
import os
from mathutils import Vector

blend_path = os.path.abspath("scene.blend")
if os.path.exists(blend_path):
    bpy.ops.wm.open_mainfile(filepath=blend_path)

scene = bpy.context.scene
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.0

# 1. Fix Volumetric Atmosphere Box - very low subtle density so it doesn't create milk fog
for obj in bpy.data.objects:
    if "Volumetric" in obj.name:
        for slot in obj.material_slots:
            if slot.material and slot.material.node_tree:
                for node in slot.material.node_tree.nodes:
                    if node.type == 'VOLUME_PRINCIPLED':
                        node.inputs["Density"].default_value = 0.0004
                        node.inputs["Anisotropy"].default_value = 0.75
                        node.inputs["Color"].default_value = (1.0, 0.85, 0.60, 1.0)
                        print("Adjusted volume density to 0.0004")

# 2. Rich Honey Parquet Floor Base Color
mat_floor = bpy.data.materials.get("M_Parquet_Floor")
if mat_floor and mat_floor.node_tree:
    for node in mat_floor.node_tree.nodes:
        if node.type == 'TEX_BRICK':
            node.inputs["Color1"].default_value = (0.78, 0.48, 0.18, 1.0) # Rich honey amber
            node.inputs["Color2"].default_value = (0.68, 0.38, 0.12, 1.0) # Deep warm wood
            node.inputs["Mortar"].default_value = (0.25, 0.12, 0.05, 1.0)

# 3. Rich Varnished Desk Wood
mat_desk = bpy.data.materials.get("M_Desk_Wood")
if mat_desk and mat_desk.node_tree:
    for node in mat_desk.node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            node.inputs["Base Color"].default_value = (0.82, 0.52, 0.22, 1.0)
            node.inputs["Roughness"].default_value = 0.22

# 4. Rich Chair Wood
mat_chair = bpy.data.materials.get("M_Chair_Wood")
if mat_chair and mat_chair.node_tree:
    for node in mat_chair.node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            node.inputs["Base Color"].default_value = (0.75, 0.42, 0.16, 1.0)

# 5. Sun Lamp Tuning (Rich warm golden sunlight)
sun = bpy.data.objects.get("Sun_Golden_Hour")
if sun:
    sun.data.energy = 24.0
    sun.data.color = (1.0, 0.65, 0.25) # Deep golden hour 3150K
    sun.data.angle = math.radians(0.85)
    sun_ray_dir = Vector((0.85, 0.42, -0.32)).normalized()
    sun_rot_quat = sun_ray_dir.to_track_quat('-Z', 'Y')
    sun.rotation_euler = sun_rot_quat.to_euler()

# 6. Sky Fill Tuning
sky_fill = bpy.data.objects.get("Sky_Blue_Fill")
if sky_fill:
    sky_fill.data.energy = 25.0
    sky_fill.data.color = (0.45, 0.65, 0.90)

# 7. Exterior shadows
for obj in bpy.data.objects:
    if any(k in obj.name for k in ["Sky_Backdrop", "Opposing"]):
        obj.visible_shadow = False

# Render test
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.filepath = os.path.abspath("preview_color_test.png")
bpy.ops.render.render(write_still=True)
print("Rendered preview_color_test.png")
