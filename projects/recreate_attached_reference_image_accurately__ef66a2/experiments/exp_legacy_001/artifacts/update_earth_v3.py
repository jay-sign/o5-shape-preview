import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

with open("build_final_orbital_concourse.py", "r") as f:
    code = f.read()

# Update Earth location & radius
code = code.replace("location=(-46.0, 11.0, -38.0)", "location=(-32.0, 20.0, -36.0)")

# Sun Key rotation to illuminate this orientation
code = code.replace("sun_obj.rotation_euler = (math.radians(-22.0), math.radians(45.0), math.radians(-65.0))",
                    "sun_obj.rotation_euler = (math.radians(-20.0), math.radians(35.0), math.radians(-60.0))")

with open("test_perfect_scene_v10.py", "w") as f:
    f.write(code)

print("test_perfect_scene_v10.py written.")
