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
scene.view_settings.exposure = 0.0

# 1. Remove any stray default lights
for obj in list(bpy.data.objects):
    if obj.name == "Light" or (obj.type == 'LIGHT' and obj.name not in ["Sun_Golden_Hour", "Sky_Blue_Fill"]):
        bpy.data.objects.remove(obj, do_unlink=True)
        print(f"Removed stray light {obj.name}")

# 2. Fix Sky Backdrop Plane material to ONLY be visible to camera rays (0 diffuse light emission)
mat_sky = bpy.data.materials.get("M_Sky_Backdrop")
if mat_sky and mat_sky.node_tree:
    nodes = mat_sky.node_tree.nodes
    links = mat_sky.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    lp = nodes.new("ShaderNodeLightPath")
    trans = nodes.new("ShaderNodeBsdfTransparent")
    emit = nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.5
    
    # Texture
    import classroom_materials
    tex = classroom_materials.load_image_texture(nodes, "exterior_sky.png")
    links.new(tex.outputs["Color"], emit.inputs["Color"])
    
    mix = nodes.new("ShaderNodeMixShader")
    links.new(lp.outputs["Is Camera Ray"], mix.inputs["Factor"])
    links.new(trans.outputs["BSDF"], mix.inputs[1])
    links.new(emit.outputs["Emission"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])
    print("Sky backdrop updated with camera-ray-only emission")

# 3. Soften fluorescent tube emission
mat_fl = bpy.data.materials.get("M_Fluorescent_Light")
if mat_fl and mat_fl.node_tree:
    for node in mat_fl.node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            node.inputs["Emission Strength"].default_value = 0.4

# 4. Sun Lamp Calibration (Rich Golden Amber 3150K)
sun = bpy.data.objects.get("Sun_Golden_Hour")
if sun:
    sun.data.energy = 26.0
    sun.data.color = (1.0, 0.65, 0.28) # Warm golden amber
    sun.data.angle = math.radians(0.85)
    sun_ray_dir = Vector((0.88, 0.35, -0.32)).normalized()
    sun_rot_quat = sun_ray_dir.to_track_quat('-Z', 'Y')
    sun.rotation_euler = sun_rot_quat.to_euler()

# 5. Sky Fill Calibration (Cool Sky Blue)
sky_fill = bpy.data.objects.get("Sky_Blue_Fill")
if sky_fill:
    sky_fill.data.energy = 35.0
    sky_fill.data.color = (0.50, 0.70, 0.95)

# 6. Volumetric Box Calibration (Subtle Godrays)
for obj in bpy.data.objects:
    if "Volumetric" in obj.name:
        for slot in obj.material_slots:
            if slot.material and slot.material.node_tree:
                for node in slot.material.node_tree.nodes:
                    if node.type == 'VOLUME_PRINCIPLED':
                        node.inputs["Density"].default_value = 0.0003
                        node.inputs["Anisotropy"].default_value = 0.75
                        node.inputs["Color"].default_value = (1.0, 0.85, 0.60, 1.0)

# 7. Exterior shadow visibility
for obj in bpy.data.objects:
    if any(k in obj.name for k in ["Sky_Backdrop", "Opposing"]):
        obj.visible_shadow = False

# Render test
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.filepath = os.path.abspath("preview_golden_render.png")
bpy.ops.render.render(write_still=True)
print("Rendered preview_golden_render.png")
