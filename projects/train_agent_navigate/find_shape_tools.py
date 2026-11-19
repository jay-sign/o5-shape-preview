import os

root = "C:\\Users\\91907\\Desktop\\o5 Shape"
for dirpath, dirnames, filenames in os.walk(root):
    if "shape_tools" in dirpath or "shape_tools.py" in filenames:
        print("Found:", dirpath)
    if "terrain_generator" in dirpath or "terrain_generator.py" in filenames:
        print("Found terrain:", dirpath)
