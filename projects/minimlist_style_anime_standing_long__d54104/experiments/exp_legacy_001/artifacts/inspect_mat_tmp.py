import bpy

bpy.ops.wm.open_mainfile(filepath="scene.blend")
mat = bpy.data.materials.get("M_Anime_Sky_Dome")
print("Material:", mat.name)
for n in mat.node_tree.nodes:
    print("  Node:", n.name, n.type)
    for inp in n.inputs:
        if inp.is_linked:
            for l in inp.links:
                print(f"    <- {inp.name} from {l.from_node.name}.{l.from_socket.name}")
        elif hasattr(inp, 'default_value'):
            print(f"    inp {inp.name} = {inp.default_value}")

print("\n--- Testing Sky Dome Emission Value ---")
mr = mat.node_tree.nodes.get("Map Range")
print("Map Range From Min:", mr.inputs['From Min'].default_value)
print("Map Range From Max:", mr.inputs['From Max'].default_value)

cr = mat.node_tree.nodes.get("Color Ramp")
for el in cr.color_ramp.elements:
    print(f"  CR pos={el.position}, color={list(el.color)}")
