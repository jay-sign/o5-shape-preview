import bpy

mat = bpy.data.materials.new("TestM")
nodes = mat.node_tree.nodes
for name in ["ShaderNodeMix", "ShaderNodeMixRGB"]:
    try:
        n = nodes.new(name)
        print("Supported node:", name, "bl_idname:", n.bl_idname)
        if name == "ShaderNodeMix":
            print("  data_type options:", [item.identifier for item in n.bl_rna.properties['data_type'].enum_items])
    except Exception as e:
        print("Failed node:", name, e)
