import os
from PIL import Image

for fname in os.listdir("textures"):
    fpath = os.path.join("textures", fname)
    if os.path.isfile(fpath):
        size = os.path.getsize(fpath) / (1024*1024)
        try:
            im = Image.open(fpath)
            print(f"{fname}: {size:.2f} MB, dimensions: {im.size}, mode: {im.mode}", flush=True)
        except Exception as e:
            print(f"{fname}: {size:.2f} MB, error: {e}", flush=True)
