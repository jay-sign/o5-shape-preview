from PIL import Image
import numpy as np

img = np.array(Image.open('references/rolling_green_hillside.png'))

# In grass:
# Green is high, Blue is low.
# In sky:
# Blue is high, Green is medium, Red is low.
# In white clouds:
# Red, Green, Blue are all high, but Blue >= Green.

# Let's define is_grass:
# G > 1.15 * B and G > 50
is_grass = (img[:, :, 1].astype(float) > img[:, :, 2].astype(float) * 1.12) & (img[:, :, 1] > 40)

# Check for each column the first row where is_grass is True
h, w, _ = img.shape
crest_y = np.zeros(w, dtype=np.int32)
for x in range(w):
    g_idx = np.where(is_grass[:, x])[0]
    # filter out any isolated noise by requiring at least 5 contiguous pixels
    found = h
    for idx in g_idx:
        if idx + 5 < h and np.all(is_grass[idx:idx+5, x]):
            found = idx
            break
    crest_y[x] = found

# Print out some values
print(f"Crest left: {crest_y[0]}, crest apex: {np.min(crest_y)} at x={np.argmin(crest_y)}, crest right: {crest_y[-1]}")
