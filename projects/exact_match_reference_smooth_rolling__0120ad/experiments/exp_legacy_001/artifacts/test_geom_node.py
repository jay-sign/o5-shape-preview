import bpy

mat = bpy.data.materials.new("TestGeom")
geom_node = mat.node_tree.nodes.new("ShaderNodeNewGeometry")
print("Geometry node outputs:", [o.name for o in geom_node.outputs])
