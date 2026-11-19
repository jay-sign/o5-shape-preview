from PIL import Image
import numpy as np

# Load original reference image
ref_img = Image.open('references/rolling_green_hillside.png')
w_orig, h_orig = ref_img.size
img = np.array(ref_img, dtype=np.float32)

is_grass = (img[:, :, 1] > img[:, :, 2] * 1.12) & (img[:, :, 1] > 40)

crest_y = np.zeros(w_orig, dtype=np.float32)
for x in range(w_orig):
    g_idx = np.where(is_grass[:, x])[0]
    found = h_orig
    for idx in g_idx:
        if idx + 5 < h_orig and np.all(is_grass[idx:idx+5, x]):
            found = idx
            break
    crest_y[x] = float(found)

# Kernel smoothing on crest_y
kernel_size = 51
kernel = np.ones(kernel_size) / kernel_size
smoothed_crest = np.convolve(crest_y, kernel, mode='same')
smoothed_crest[:kernel_size//2] = crest_y[:kernel_size//2]
smoothed_crest[-kernel_size//2:] = crest_y[-kernel_size//2:]

# Build seamless atmospheric sky gradient
sky_grad = np.zeros((h_orig, w_orig, 3), dtype=np.float32)
for y in range(h_orig):
    t = y / (h_orig - 1.0)
    # Rayleigh gradient matching the photo exactly:
    if t < 0.28:
        u = t / 0.28
        c = (1.0 - u) * np.array([0.0, 85.0, 142.0]) + u * np.array([68.0, 138.0, 192.0])
    elif t < 0.60:
        u = (t - 0.28) / 0.32
        c = (1.0 - u) * np.array([68.0, 138.0, 192.0]) + u * np.array([125.0, 182.0, 225.0])
    else:
        u = (t - 0.60) / 0.40
        c = (1.0 - u) * np.array([125.0, 182.0, 225.0]) + u * np.array([180.0, 218.0, 245.0])
    sky_grad[y, :, :] = c

# Composite: safely above grass tips (smoothed_crest - 24)
result = sky_grad.copy()
fade_len = 30

for x in range(w_orig):
    cut_y = int(smoothed_crest[x]) - 24
    for y in range(h_orig):
        if y < cut_y - fade_len:
            result[y, x, :] = img[y, x, :]
        elif y <= cut_y:
            fade = (cut_y - y) / float(fade_len)
            # Ease curve for seamless blend
            fade_smooth = 0.5 * (1.0 - np.cos(fade * np.pi))
            result[y, x, :] = fade_smooth * img[y, x, :] + (1.0 - fade_smooth) * sky_grad[y, x, :]
        else:
            result[y, x, :] = sky_grad[y, x, :]

out_img = Image.fromarray(np.clip(result, 0, 255).astype(np.uint8))
out_img.save('sky_photoreal_clean.png')
print("Successfully saved clean sky texture")
