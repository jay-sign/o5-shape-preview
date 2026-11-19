import bpy
tree = bpy.data.node_groups.new("T", "GeometryNodeTree")
node = tree.nodes.new("GeometryNodeDistributePointsOnFaces")
print("Distribute inputs:", [i.name for i in node.inputs])
