import bpy
import math
import os
from mathutils import Vector

blend_path = os.path.abspath("scene.blend")
if os.path.exists(blend_path):
    bpy.ops.wm.open_mainfile(filepath=blend_path)

scene = bpy.context.scene
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Punchy'
scene.view_settings.exposure = 0.25

# 1. Sun direction: Streaming across from Left (West) to Right (East)
sun = bpy.data.objects.get("Sun_Golden_Hour")
if sun:
    sun.data.energy = 45.0
    sun.data.color = (1.0, 0.72, 0.38) # 3150K Golden Hour
    sun.data.angle = math.radians(0.85)
    # Sun direction with strong +X and slight +Y
    sun_ray_dir = Vector((0.92, 0.14, -0.35)).normalized()
    sun_rot_quat = sun_ray_dir.to_track_quat('-Z', 'Y')
    sun.rotation_euler = sun_rot_quat.to_euler()

# 2. Sky fill area light
sky_fill = bpy.data.objects.get("Sky_Blue_Fill")
if sky_fill:
    sky_fill.data.energy = 60.0
    sky_fill.data.color = (0.55, 0.75, 0.95)

# 3. Poster material emission & fix front notices Z-fighting
mat_posters = bpy.data.materials.get("M_Posters")
if mat_posters and mat_posters.node_tree:
    nodes = mat_posters.node_tree.nodes
    for node in nodes:
        if node.type == 'BSDF_PRINCIPLED':
            node.inputs["Roughness"].default_value = 0.50
            if "Emission Strength" in node.inputs:
                node.inputs["Emission Strength"].default_value = 0.35
            tex_node = [n for n in nodes if n.type == 'TEX_IMAGE']
            if tex_node:
                mat_posters.node_tree.links.new(tex_node[0].outputs["Color"], node.inputs["Emission Color"])

# 4. Move front notices forward out of the wall surface (Y = 4.20m)
fn = bpy.data.objects.get("Front_Wall_Notices")
if fn:
    fn.location.y = -0.04 # Shift forward into room

# 5. Volumetric atmosphere box
for obj in bpy.data.objects:
    if "Volumetric" in obj.name:
        for slot in obj.material_slots:
            if slot.material and slot.material.node_tree:
                for node in slot.material.node_tree.nodes:
                    if node.type == 'VOLUME_PRINCIPLED':
                        node.inputs["Density"].default_value = 0.0004
                        node.inputs["Anisotropy"].default_value = 0.75
                        node.inputs["Color"].default_value = (1.0, 0.88, 0.65, 1.0)

# Render test
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.filepath = os.path.abspath("preview_sun_rake.png")
bpy.ops.render.render(write_still=True)
print("Rendered preview_sun_rake.png")
