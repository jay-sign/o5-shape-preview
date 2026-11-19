import sys, os
_p = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if _p not in sys.path:
    sys.path.insert(0, _p)

import shape_tools as st
import bpy

st.reset()
print("Available kinds:", st.KINDS)
print("Available surfaces:", list(st.surfaces.SURFACES.keys()))
print("Available lighting:", list(st.lighting.PRESETS.keys()))
