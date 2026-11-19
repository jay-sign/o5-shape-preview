import sys, os
_p = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if _p not in sys.path:
    sys.path.insert(0, _p)

import shape_tools as st
import bpy

st.reset()
cube = bpy.data.objects.new("TestCube", bpy.data.meshes.new("TestCubeMesh"))
bpy.context.scene.collection.objects.link(cube)
st.export_blend("test_export.blend")
print("Saved test_export.blend, size:", os.path.getsize("test_export.blend"))
