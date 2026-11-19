import bpy

mat = bpy.data.materials.new("TestMat")
mat.use_nodes = True
nodes = mat.node_tree.nodes
bsdf = nodes.get("Principled BSDF")

print("Principled BSDF inputs:")
for inp in bsdf.inputs:
    print(f" - '{inp.name}'")
