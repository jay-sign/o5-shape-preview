from PIL import Image, ImageFilter
import numpy as np

# Load reference image
ref_img = Image.open('references/rolling_green_hillside.png')
w_orig, h_orig = ref_img.size
img_np = np.array(ref_img, dtype=np.float32)

# Find crest line accurately
is_grass = (img_np[:, :, 1] > img_np[:, :, 0] * 1.02) & (img_np[:, :, 1] > img_np[:, :, 2] * 0.98)
crest_y = []
for x in range(w_orig):
    g_col = is_grass[:, x]
    found = h_orig
    for y in range(h_orig - 4):
        if np.all(g_col[y:y+4]):
            found = y
            break
    crest_y.append(found)

crest_y = np.array(crest_y, dtype=np.int32)
# Smooth crest
kernel = np.ones(35) / 35.0
smoothed_crest = np.convolve(crest_y, kernel, mode='same').astype(np.int32)

# Build a clean sky image with seamless downward extension
# Create a 4096 x 2048 sky texture
target_w = 4096
target_h = 2048

# First, create a clean inpaint of the sky from reference
sky_ref = img_np.copy()

# Sample the sky color near the crest to extend downwards
for x in range(w_orig):
    c_y = max(5, smoothed_crest[x] - 12) # 12 pixels above grass to avoid blade bleed
    col = img_np[c_y, x, :]
    # Extend down with a smooth atmospheric gradient
    for y in range(c_y, h_orig):
        # subtle lightening towards horizon
        t = (y - c_y) / float(h_orig - c_y)
        extended_col = col * (1.0 - t * 0.15) + np.array([120, 180, 235], dtype=np.float32) * (t * 0.15)
        sky_ref[y, x, :] = extended_col

sky_clean = Image.fromarray(np.clip(sky_ref, 0, 255).astype(np.uint8))
sky_clean.save('sky_reference_extracted.png')
print("Saved sky_reference_extracted.png")
