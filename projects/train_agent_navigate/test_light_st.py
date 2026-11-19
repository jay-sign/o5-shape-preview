import sys, os
_p = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if _p not in sys.path:
    sys.path.insert(0, _p)

import shape_tools as st
import bpy

st.reset()
st.light("night")
world = bpy.context.scene.world
print("World name:", world.name)
if world.node_tree:
    for n in world.node_tree.nodes:
        print("World node:", n.name, n.type)
