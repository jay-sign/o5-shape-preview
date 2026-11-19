from PIL import Image
import numpy as np

img = Image.open("references/360_F_1919632973_UTlOfB0GQmEJr9sCU4yRZ0qlYarbKbd8.jpg")
arr = np.array(img).astype(np.float32) / 255.0
h, w, c = arr.shape
print(f"Reference dimensions: {w}x{h}", flush=True)

# Let's sample specific normalized coordinates (x_norm, y_norm)
samples = {
    "Deep Space (top of window 1)": (0.15, 0.15),
    "Atmosphere Rim (window 1)": (0.35, 0.45),
    "Cloud Highlights (window 1)": (0.15, 0.48),
    "Cloud Shadows/Ocean (window 1)": (0.08, 0.52),
    "Ceiling Apex/Mid": (0.55, 0.20),
    "Ceiling Crease": (0.65, 0.25),
    "LED Strip Glow": (0.78, 0.25),
    "Starboard Wall (Upper Highlight)": (0.85, 0.35),
    "Starboard Wall (Mid Body)": (0.85, 0.50),
    "Starboard Wall (Lower Kicker)": (0.85, 0.65),
    "Floor Deck (Center diffuse)": (0.65, 0.75),
    "Floor Deck (Specular streak)": (0.68, 0.70),
    "Floor Deck (Left blue bounce)": (0.45, 0.75),
    "Port Sill (Left)": (0.30, 0.70),
    "Copper Strip (Bottom left)": (0.48, 0.85),
    "Aft Door (Center)": (0.67, 0.52),
}

print("\n=== REFERENCE IMAGE COLOR SAMPLING (sRGB 0-255 & Linear float) ===", flush=True)
for name, (nx, ny) in samples.items():
    px = int(nx * w)
    py = int(ny * h)
    # average 5x5 patch
    patch = arr[max(0, py-2):min(h, py+3), max(0, px-2):min(w, px+3), :3]
    rgb_srgb = patch.mean(axis=(0, 1))
    # Convert sRGB to Linear
    rgb_linear = np.where(rgb_srgb <= 0.04045, rgb_srgb / 12.92, ((rgb_srgb + 0.055) / 1.055) ** 2.4)
    hex_code = f"#{int(rgb_srgb[0]*255):02x}{int(rgb_srgb[1]*255):02x}{int(rgb_srgb[2]*255):02x}"
    print(f"{name:35s}: sRGB {rgb_srgb*255.0} | Hex: {hex_code} | Linear RGB: ({rgb_linear[0]:.4f}, {rgb_linear[1]:.4f}, {rgb_linear[2]:.4f})", flush=True)
