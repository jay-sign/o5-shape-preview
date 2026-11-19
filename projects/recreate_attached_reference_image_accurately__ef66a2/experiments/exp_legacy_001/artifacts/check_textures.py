import os
from PIL import Image

for f in sorted(os.listdir('textures')):
    p = os.path.join('textures', f)
    try:
        with Image.open(p) as im:
            print(f"{f:25s} {im.size} {im.mode}")
    except Exception as e:
        print(f"{f:25s} Error: {e}")
