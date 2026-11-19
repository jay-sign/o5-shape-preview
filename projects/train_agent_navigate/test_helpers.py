import sys, os
_p = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if _p not in sys.path:
    sys.path.insert(0, _p)

import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler, Quaternion

print("Testing geometry generation helpers...")
