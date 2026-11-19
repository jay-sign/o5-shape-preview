import bpy
import shape_tools as st

st.reset()
t1 = st.make('tree_stylized', preset='Birch', height=14.0)
print("Tree name:", t1.name, "location:", t1.location)
print("Materials:", [slot.material.name for slot in t1.material_slots if slot.material])
print("Children:", [c.name for c in t1.children])
