import bpy

mat = bpy.data.materials.new("TestGlass")
mat.use_nodes = True
nodes = mat.node_tree.nodes
links = mat.node_tree.links
nodes.clear()
lp = nodes.new("ShaderNodeLightPath")
glass = nodes.new("ShaderNodeBsdfGlass")
trans = nodes.new("ShaderNodeBsdfTransparent")
mix = nodes.new("ShaderNodeMixShader")
out = nodes.new("ShaderNodeOutputMaterial")

# Check input socket names
print("LightPath outputs:", [s.name for s in lp.outputs])
print("MixShader inputs:", [s.name for s in mix.inputs])
print("Output inputs:", [s.name for s in out.inputs])
