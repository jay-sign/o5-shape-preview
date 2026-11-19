import bpy
import os

# Inspect the textures directory and test cloud coordinates
from PIL import Image

clouds = Image.open("textures/sss_clouds_8k.jpg")
w, h = clouds.size
print(f"Cloud texture size: {w}x{h}", flush=True)

# Generate a 2048x1024 preview of the cloud texture with a grid overlay
preview = clouds.resize((2048, 1024), Image.Resampling.LANCZOS)
preview.save("cloud_texture_overview.jpg")
print("Saved cloud_texture_overview.jpg", flush=True)
