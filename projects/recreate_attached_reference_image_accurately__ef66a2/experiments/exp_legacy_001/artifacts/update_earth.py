import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

# Import our test_perfect_scene_v6 code with the updated earth position and sun direction
with open("test_perfect_scene_v6.py", "r") as f:
    code = f.read()

# Update Earth location
code = code.replace("location=(-36.0, 6.0, -51.5)", "location=(-36.0, 6.0, -45.5)")

# Update Sun rotation and energy
code = code.replace("sun_obj.rotation_euler = (math.radians(-32.0), math.radians(45.0), math.radians(-65.0))",
                    "sun_obj.rotation_euler = (math.radians(-15.0), math.radians(65.0), math.radians(-45.0))")
code = code.replace("sun_data.energy = 7.0", "sun_data.energy = 10.0")

# Update Earthshine area light to illuminate interior
code = code.replace("fill_data.energy = 85.0", "fill_data.energy = 120.0")

with open("test_perfect_scene_v7.py", "w") as f:
    f.write(code)

print("test_perfect_scene_v7.py created.")
