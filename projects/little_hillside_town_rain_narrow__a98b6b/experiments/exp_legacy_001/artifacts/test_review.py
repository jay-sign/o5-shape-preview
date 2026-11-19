import bpy
import shape_tools as st

st.reset()
cube = bpy.ops.mesh.primitive_cube_add(size=2.0)
st.export_blend("scene.blend")
