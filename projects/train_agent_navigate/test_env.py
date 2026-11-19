import sys
import os

parent_dir = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

import shape_tools as st
import bpy

print("Blender version:", bpy.app.version_string)
print("shape_tools version/functions:", [attr for attr in dir(st) if not attr.startswith("_")])
