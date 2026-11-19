import bpy

mat = bpy.data.materials.new("TestAttr")
node = mat.node_tree.nodes.new("ShaderNodeAttribute")
for item in node.bl_rna.properties['attribute_type'].enum_items:
    print("attribute_type option:", item.identifier)
