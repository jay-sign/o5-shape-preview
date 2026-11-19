import bpy
import bmesh
import math
import os

bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))

# 1. Door panel material: give it clean definition & contrast
mat_door = bpy.data.materials.new(name="Mat_Front_Gate_Door_Panel")
mat_door.use_nodes = True
bsdf_d = mat_door.node_tree.nodes.get("Principled BSDF")
if bsdf_d:
    bsdf_d.inputs['Base Color'].default_value = (0.42, 0.48, 0.54, 1.0) # Slightly lighter to catch shape definition
    bsdf_d.inputs['Roughness'].default_value = 0.20
    bsdf_d.inputs['Metallic'].default_value = 0.05
    if 'Coat Weight' in bsdf_d.inputs:
        bsdf_d.inputs['Coat Weight'].default_value = 0.70
        bsdf_d.inputs['Coat Roughness'].default_value = 0.04

door_obj = bpy.data.objects.get("Front_Gate_Door")
if door_obj:
    door_obj.data.materials.clear()
    door_obj.data.materials.append(mat_door)

# 2. Viewport outer ring & bezel
vp_outer = bpy.data.objects.get("Gate_Viewport_Outer_Ring")
if vp_outer:
    vp_outer.data.materials.clear()
    mat_wall = bpy.data.materials.get("Mat_PVDF_Wall_Panels")
    if mat_wall:
        vp_outer.data.materials.append(mat_wall)

# Viewport titanium rim
vp_ti = bpy.data.objects.get("Gate_Viewport_Titanium_Bezel")
if vp_ti:
    vp_ti.scale = (1.05, 1.05, 1.0)
    mat_ti = bpy.data.materials.get("Mat_Brushed_Titanium")
    if mat_ti:
        bsdf_ti = mat_ti.node_tree.nodes.get("Principled BSDF")
        if bsdf_ti:
            bsdf_ti.inputs['Base Color'].default_value = (0.65, 0.70, 0.75, 1.0) # Brighter titanium kick
            bsdf_ti.inputs['Metallic'].default_value = 0.95
            bsdf_ti.inputs['Roughness'].default_value = 0.18

# 3. Arch trim rubber outline
arch_trim = bpy.data.objects.get("Gate_Arch_Trim")
if arch_trim:
    arch_trim.location.y = 10.42
    arch_trim.scale = (0.98, 1.0, 1.34)

# 4. Subtle accent light on bulkhead
bulk_accent = bpy.data.objects.get("Bulkhead_Accent_Obj")
if bulk_accent:
    bulk_accent.data.energy = 8.0

# Render test
scene = bpy.context.scene
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.cycles.samples = 48
scene.render.filepath = os.path.abspath("test_door_crisp.png")

bpy.ops.render.render(write_still=True)
print("Rendered test_door_crisp.png", flush=True)
