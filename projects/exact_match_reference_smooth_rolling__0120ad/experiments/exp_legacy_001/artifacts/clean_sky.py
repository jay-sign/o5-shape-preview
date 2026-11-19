from PIL import Image
import numpy as np

# Load original reference image
ref_img = Image.open('references/rolling_green_hillside.png')
w_orig, h_orig = ref_img.size
img = np.array(ref_img, dtype=np.float32)

# Detect grass vs sky precisely
# Green pixels have G > R + 5 and G > B - 10
is_grass = (img[:, :, 1] > img[:, :, 0] + 5) & (img[:, :, 1] > img[:, :, 2] - 10) & (img[:, :, 1] > 50)

# Find first grass pixel per column
crest_y = np.zeros(w_orig, dtype=np.float32)
for x in range(w_orig):
    found = h_orig
    col = is_grass[:, x]
    for y in range(50, h_orig - 3):
        if col[y] and col[y+1] and col[y+2]:
            found = y
            break
    crest_y[x] = float(found)

# Filter / smooth crest_y using numpy convolve
kernel_size = 45
kernel = np.ones(kernel_size) / kernel_size
smoothed_crest = np.convolve(crest_y, kernel, mode='same')
smoothed_crest[:kernel_size//2] = crest_y[:kernel_size//2]
smoothed_crest[-kernel_size//2:] = crest_y[-kernel_size//2:]

# Build seamless atmospheric sky gradient
sky_grad = np.zeros((h_orig, w_orig, 3), dtype=np.float32)
for y in range(h_orig):
    t = y / (h_orig - 1.0)
    # Natural Rayleigh gradient:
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

# Composite: use reference image where above (smoothed_crest - 8), smoothly fade into sky_grad
result = sky_grad.copy()
for x in range(w_orig):
    cut_y = int(smoothed_crest[x]) - 8
    fade_len = 16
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
print("Saved sky_photoreal_clean.png successfully")
