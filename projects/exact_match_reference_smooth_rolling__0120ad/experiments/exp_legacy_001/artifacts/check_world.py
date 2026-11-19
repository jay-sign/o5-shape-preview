import bpy
bpy.ops.wm.read_homefile(use_empty=True)
w = bpy.data.worlds.new('Test')
w.use_nodes = True
print('World nodes:', [n.name for n in w.node_tree.nodes])
