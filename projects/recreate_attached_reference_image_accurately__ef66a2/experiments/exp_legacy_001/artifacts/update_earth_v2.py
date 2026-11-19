import bpy
import bmesh
import math
import os

# Let's write a script that updates the Earth sphere location and radius and tests
with open("test_perfect_scene_v8.py", "r") as f:
    code = f.read()

# Update Earth sphere to R = 55.0m at location (-45.0, 8.0, -32.0)
code = code.replace("radius=50.0,\n        location=(-36.0, 16.0, -44.0)",
                    "radius=55.0,\n        location=(-46.0, 8.0, -32.0)")

# Adjust Sun Key angle to illuminate the cloud tops across the full concourse
code = code.replace("sun_obj.rotation_euler = (math.radians(-25.0), math.radians(50.0), math.radians(-50.0))",
                    "sun_obj.rotation_euler = (math.radians(-20.0), math.radians(45.0), math.radians(-65.0))")

with open("test_perfect_scene_v9.py", "w") as f:
    f.write(code)

print("test_perfect_scene_v9.py created.")
