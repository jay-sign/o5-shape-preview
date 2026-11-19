import bpy

mat = bpy.data.materials.new("TestBackfacing")
mat.use_nodes = True
nodes = mat.node_tree.nodes
links = mat.node_tree.links
nodes.clear()

geom = nodes.new("ShaderNodeNewGeometry")
lp = nodes.new("ShaderNodeLightPath")
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
trans = nodes.new("ShaderNodeBsdfTransparent")
mix_cam = nodes.new("ShaderNodeMixShader")
mix_shadow = nodes.new("ShaderNodeMixShader")
out = nodes.new("ShaderNodeOutputMaterial")

# Logic:
# If Backfacing AND Is Camera Ray -> Transparent
# Else -> BSDF
math_mult = nodes.new("ShaderNodeMath")
math_mult.operation = 'MULTIPLY'
links.new(geom.outputs["Backfacing"], math_mult.inputs[0])
links.new(lp.outputs["Is Camera Ray"], math_mult.inputs[1])

links.new(math_mult.outputs["Value"], mix_cam.inputs["Factor"])
links.new(bsdf.outputs["BSDF"], mix_cam.inputs[1])
links.new(trans.outputs["BSDF"], mix_cam.inputs[2])

links.new(mix_cam.outputs["Shader"], out.inputs["Surface"])

print("Backfacing camera transparency shader built successfully!")
