import urllib.request
import os

urls = [
    ("clouds_8k", "https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57747/cloud_combined_8192.jpg"),
    ("sss_clouds_8k", "https://www.solarsystemscope.com/textures/download/8k_earth_clouds.jpg"),
    ("sss_earth_8k", "https://www.solarsystemscope.com/textures/download/8k_earth_daymap.jpg"),
    ("sss_stars_8k", "https://www.solarsystemscope.com/textures/download/8k_stars.jpg"),
]

os.makedirs("textures", exist_ok=True)

for name, url in urls:
    dest = os.path.join("textures", f"{name}.jpg")
    if not os.path.exists(dest):
        print(f"Downloading {name} from {url}...")
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
            with urllib.request.urlopen(req, timeout=30) as resp:
                with open(dest, 'wb') as f:
                    f.write(resp.read())
            print(f"Saved {dest} ({os.path.getsize(dest):,} bytes)")
        except Exception as e:
            print(f"Failed {name}: {e}")
    else:
        print(f"Already exists: {dest}")
