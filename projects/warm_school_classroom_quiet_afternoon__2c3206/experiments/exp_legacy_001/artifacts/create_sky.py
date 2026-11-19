import os
import math
import random
from PIL import Image, ImageDraw, ImageFilter

TEXTURES_DIR = "textures"
os.makedirs(TEXTURES_DIR, exist_ok=True)

def create_sky_backdrop_texture():
    width, height = 2048, 1024
    # Japanese Autumn late afternoon sky gradient (Deep cerulean to warm golden cyan)
    img = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(img)

    # Sky gradient
    for y in range(height):
        t = y / float(height)
        # Top (t=0): Deep anime blue (100, 160, 235)
        # Horizon (t=1): Warm golden apricot/cyan (245, 220, 185)
        r = int(100 + (245 - 100) * (t ** 1.3))
        g = int(160 + (220 - 160) * (t ** 1.1))
        b = int(235 + (185 - 235) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    # Fluffy Anime Cumulus Clouds along horizon
    cloud_centers = [
        (300, 620, 180), (650, 580, 240), (1050, 640, 200), (1450, 600, 260), (1850, 650, 190),
        (450, 680, 140), (850, 710, 160), (1250, 690, 150), (1650, 720, 170)
    ]
    for cx, cy, sz in cloud_centers:
        # Cloud base shadow (soft lavender-peach)
        draw.ellipse([cx - sz, cy - int(sz*0.6) + 20, cx + sz, cy + int(sz*0.6) + 20], fill=(230, 205, 220, 180))
        # Cloud mid puff
        draw.ellipse([cx - int(sz*0.9), cy - int(sz*0.55), cx + int(sz*0.9), cy + int(sz*0.55)], fill=(255, 245, 235, 220))
        # Cloud top highlight (warm golden white)
        draw.ellipse([cx - int(sz*0.8), cy - int(sz*0.65), cx + int(sz*0.8), cy + int(sz*0.35)], fill=(255, 255, 250, 240))
        # Fluffy side bumps
        for off_x in [-int(sz*0.6), int(sz*0.6)]:
            draw.ellipse([cx + off_x - int(sz*0.4), cy - int(sz*0.4), cx + off_x + int(sz*0.4), cy + int(sz*0.4)], fill=(255, 250, 240, 230))

    img = img.filter(ImageFilter.GaussianBlur(radius=4.0))
    img.save(os.path.join(TEXTURES_DIR, "sky_afternoon.png"))
    print("Saved sky_afternoon.png")

if __name__ == "__main__":
    create_sky_backdrop_texture()
