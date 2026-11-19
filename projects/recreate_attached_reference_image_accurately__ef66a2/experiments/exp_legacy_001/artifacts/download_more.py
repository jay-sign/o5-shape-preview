import urllib.request
import os

urls = [
    ("sss_night_8k", "https://www.solarsystemscope.com/textures/download/8k_earth_nightmap.jpg"),
    ("sss_specular_8k", "https://www.solarsystemscope.com/textures/download/8k_earth_specular_map.tif"),
    ("nasa_clouds_4k", "https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57747/cloud_combined_4096.jpg"),
    ("nasa_topo_bathy_8k", "https://eoimages.gsfc.nasa.gov/images/imagerecords/73000/73909/world.topo.bathy.200407.3x5400x2700.jpg"),
]

for name, url in urls:
    ext = os.path.splitext(url)[1]
    dest = os.path.join("textures", f"{name}{ext}")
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
