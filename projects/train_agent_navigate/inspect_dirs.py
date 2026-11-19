import os

base = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
for p in [os.path.join(base, "shape_tools"), os.path.join(base, "backend-bundle")]:
    if os.path.exists(p):
        print(p, ":", os.listdir(p))
