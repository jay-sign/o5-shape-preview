import bpy

# Test storing attribute on instances
tree = bpy.data.node_groups.new("TestInstanceAttr", "GeometryNodeTree")
nodes = tree.nodes
links = tree.links

n_in = nodes.new("NodeGroupInput")
n_out = nodes.new("NodeGroupOutput")
n_dist = nodes.new("GeometryNodeDistributePointsOnFaces")
n_inst = nodes.new("GeometryNodeInstanceOnPoints")
n_store = nodes.new("GeometryNodeStoreNamedAttribute")
n_store.data_type = 'FLOAT'
n_store.domain = 'INSTANCE'
n_store.inputs["Name"].default_value = "grass_wave"

print("Created store node for instance domain:", n_store.domain)
