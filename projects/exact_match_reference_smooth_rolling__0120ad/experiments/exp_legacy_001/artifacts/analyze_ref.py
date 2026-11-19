from PIL import Image
import numpy as np

img = np.array(Image.open('references/rolling_green_hillside.png'))
h, w, _ = img.shape

# Grass is clearly where green is dominant or hue is green
# In RGB: G > R and G > B * 0.95
is_grass = (img[:, :, 1] > img[:, :, 0] * 1.05) & (img[:, :, 1] > img[:, :, 2] * 1.05)

crest = []
for x in range(w):
    # Find the uppermost block of grass (at least 5 contiguous grass pixels)
    g_col = is_grass[:, x]
    found = h
    for y in range(h - 5):
        if np.all(g_col[y:y+5]):
            found = y
            break
    crest.append(found)

crest = np.array(crest)
# Smooth crest
kernel = np.ones(31)/31
smoothed = np.convolve(crest, kernel, mode='same')
smoothed[:15] = crest[:15]
smoothed[-15:] = crest[-15:]

apex_x = np.argmin(smoothed)
apex_y = smoothed[apex_x]

print(f"Apex at x={apex_x} ({apex_x/w:.3f}), y={apex_y:.1f} (height from bottom: {1.0 - apex_y/h:.3f})")
print(f"Left crest y={smoothed[0]:.1f} ({1.0 - smoothed[0]/h:.3f})")
print(f"Center crest y={smoothed[w//2]:.1f} ({1.0 - smoothed[w//2]/h:.3f})")
print(f"Right crest y={smoothed[-1]:.1f} ({1.0 - smoothed[-1]/h:.3f})")
