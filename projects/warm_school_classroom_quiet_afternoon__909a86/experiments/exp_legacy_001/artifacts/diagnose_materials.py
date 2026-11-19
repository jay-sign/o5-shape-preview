import bpy
import os

blend_path = os.path.abspath("scene.blend")
bpy.ops.wm.open_mainfile(filepath=blend_path)

print("=== INSPECTING ALL MATERIALS IN scene.blend ===")
for mat in bpy.data.materials:
    if not mat.node_tree:
        print(f"Material {mat.name} has NO node tree!")
        continue
    out_nodes = [n for n in mat.node_tree.nodes if n.type == 'OUTPUT_MATERIAL']
    if not out_nodes:
        print(f"Material {mat.name} has NO Output node!")
        continue
    for out in out_nodes:
        surf_link = out.inputs['Surface'].links
        vol_link = out.inputs['Volume'].links
        s_from = surf_link[0].from_node.name if surf_link else "None"
        v_from = vol_link[0].from_node.name if vol_link else "None"
        print(f"Material: {mat.name:<25} | Surface: {s_from:<25} | Volume: {v_from}")

print("\n=== CHECKING WHY SCENE WAS WHITE ===")
# Let's check Volumetric box object
vol_obj = bpy.data.objects.get("Volumetric_Atmosphere_Box")
if vol_obj:
    print(f"Volumetric box slots: {[s.material.name for s in vol_obj.material_slots]}")

# Let's check Floor
floor_obj = bpy.data.objects.get("Room_Floor")
if floor_obj:
    print(f"Floor slots: {[s.material.name for s in floor_obj.material_slots]}")

# Let's check Desks
desk = bpy.data.objects.get("Desk_1_4")
if desk:
    print(f"Desk 1_4 slots: {[s.material.name for s in desk.material_slots]}")
