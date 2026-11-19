import bpy

for obj in bpy.data.objects:
    if obj.type == 'LIGHT':
        print(f"Light: {obj.name}, Type: {obj.data.type}, Energy: {obj.data.energy}, Color: {obj.data.color[:]}")

for mat in bpy.data.materials:
    if mat.node_tree:
        for node in mat.node_tree.nodes:
            if node.type == 'EMISSION':
                print(f"Material {mat.name} has Emission node: Strength = {node.inputs['Strength'].default_value}")
            elif node.type == 'BSDF_PRINCIPLED':
                em_str = node.inputs.get('Emission Strength')
                if em_str and em_str.default_value > 0:
                    print(f"Material {mat.name} Principled BSDF Emission Strength = {em_str.default_value}")

world = bpy.context.scene.world
if world and world.node_tree:
    for node in world.node_tree.nodes:
        if node.type == 'BACKGROUND':
            print(f"World Background Strength: {node.inputs['Strength'].default_value}")
