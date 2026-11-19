from PIL import Image
import numpy as np

# Load original reference image
ref_img = Image.open('references/rolling_green_hillside.png')
w_orig, h_orig = ref_img.size
img = np.array(ref_img, dtype=np.float32)

is_grass = (img[:, :, 1] > img[:, :, 2] * 1.12) & (img[:, :, 1] > 40)

crest_y = np.zeros(w_orig, dtype=np.int32)
for x in range(w_orig):
    g_idx = np.where(is_grass[:, x])[0]
    found = h_orig
    for idx in g_idx:
        if idx + 5 < h_orig and np.all(is_grass[idx:idx+5, x]):
            found = idx
            break
    crest_y[x] = found

# Build seamless atmospheric sky gradient
sky_grad = np.zeros((h_orig, w_orig, 3), dtype=np.float32)
for y in range(h_orig):
    t = y / (h_orig - 1.0)
    # Rayleigh gradient:
    # Zenith (y=0): [0, 85, 142]
    # Mid (y=300): [80, 148, 198]
    # Horizon (y=800): [165, 205, 238]
    if t < 0.35:
        u = t / 0.35
        c = (1.0 - u) * np.array([0.0, 85.0, 142.0]) + u * np.array([80.0, 148.0, 198.0])
    else:
        u = (t - 0.35) / 0.65
        c = (1.0 - u) * np.array([80.0, 148.0, 198.0]) + u * np.array([165.0, 205.0, 238.0])
    sky_grad[y, :, :] = c

# Composite: above (crest_y[x] - 6), use real sky pixels. Below, smooth fade into sky_grad
result = sky_grad.copy()
fade_len = 12

for x in range(w_orig):
    cut_y = crest_y[x] - 5
    for y in range(h_orig):
        if y < cut_y - fade_len:
            result[y, x, :] = img[y, x, :]
        elif y <= cut_y:
            fade = (cut_y - y) / float(fade_len)
            result[y, x, :] = fade * img[y, x, :] + (1.0 - fade) * sky_grad[y, x, :]
        else:
            result[y, x, :] = sky_grad[y, x, :]

out_img = Image.fromarray(np.clip(result, 0, 255).astype(np.uint8))
out_img.save('sky_photoreal_clean.png')
print("Successfully saved sky_photoreal_clean.png")
