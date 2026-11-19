import bpy

# Test Store Named Attribute in Geometry Nodes
tree = bpy.data.node_groups.new("TestStore", "GeometryNodeTree")
node = tree.nodes.new("GeometryNodeStoreNamedAttribute")
print("Store Named Attribute inputs:", [i.name for i in node.inputs])
print("Store Named Attribute properties:", [p for p in dir(node) if not p.startswith('_')])

# Test ShaderNodeAttribute
mat = bpy.data.materials.new("TestAttrMat")
snode = mat.node_tree.nodes.new("ShaderNodeAttribute")
print("ShaderNodeAttribute inputs:", [i.name for i in snode.inputs])
print("ShaderNodeAttribute outputs:", [o.name for o in snode.outputs])
