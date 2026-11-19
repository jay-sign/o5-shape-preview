import bpy
import os

blend_path = os.path.abspath("scene.blend")
bpy.ops.wm.open_mainfile(filepath=blend_path)

for mname in ["M_Parquet_Floor", "M_Desk_Wood", "M_Chair_Wood", "M_Wainscot_Wood", "M_Wall_Plaster"]:
    mat = bpy.data.materials.get(mname)
    if mat and mat.node_tree:
        print(f"\n--- Material: {mname} ---")
        for node in mat.node_tree.nodes:
            if node.type == 'BSDF_PRINCIPLED':
                print(f"Base Color: {node.inputs['Base Color'].default_value[:] if not node.inputs['Base Color'].links else 'Linked to ' + node.inputs['Base Color'].links[0].from_node.name}")
                print(f"Roughness: {node.inputs['Roughness'].default_value}")
                print(f"Specular: {node.inputs['Specular IOR Level'].default_value}")
            elif node.type == 'TEX_BRICK':
                print(f"Brick Color1: {node.inputs['Color1'].default_value[:]}")
                print(f"Brick Color2: {node.inputs['Color2'].default_value[:]}")
