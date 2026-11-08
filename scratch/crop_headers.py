import os
from PIL import Image

artifact_dir = r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35'
for w in [1200, 1000, 850, 700]:
    path = os.path.join(artifact_dir, f'test_header_wrap_{w}px.png')
    if os.path.exists(path):
        im = Image.open(path)
        crop = im.crop((0, 0, min(im.width, 900), 80))
        crop.save(os.path.join(artifact_dir, f'header_crop_{w}px.png'))
        print(f'Saved header_crop_{w}px.png')
