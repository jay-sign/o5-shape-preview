import bpy

tree = bpy.data.node_groups.new("TestGN", "GeometryNodeTree")
print("Tree interface:", dir(tree.interface))

# Check how to create inputs and outputs
inp = tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
out = tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
print("Created sockets:", inp.name, out.name)

# Create input and output nodes
input_node = tree.nodes.new("NodeGroupInput")
output_node = tree.nodes.new("NodeGroupOutput")
print("Nodes created:", input_node, output_node)

# Test linking
tree.links.new(input_node.outputs["Geometry"], output_node.inputs["Geometry"])
print("Link created successfully!")
