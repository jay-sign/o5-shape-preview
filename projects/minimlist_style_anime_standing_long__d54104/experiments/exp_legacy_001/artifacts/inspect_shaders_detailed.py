import bpy

bpy.ops.wm.open_mainfile(filepath="scene.blend")

for mat_name in ["M_Grass_Fescue_Silky", "M_Anime_Nyudogumo_Cloud", "M_Highway_Asphalt"]:
    mat = bpy.data.materials.get(mat_name)
    print(f"\n================ Material: {mat_name} ================")
    if mat and mat.node_tree:
        for node in mat.node_tree.nodes:
            print(f"Node: {node.name} ({node.type})")
            for inp in node.inputs:
                if inp.is_linked:
                    for l in inp.links:
                        print(f"  <- {inp.name} from {l.from_node.name}.{l.from_socket.name}")
                elif hasattr(inp, 'default_value'):
                    # print only if non-zero/interesting
                    pass
    else:
        print("  Material not found or has no nodes!")
