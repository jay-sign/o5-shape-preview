import os
import sys
import time
from pathlib import Path
import urllib.request
import traceback

sys.path.insert(0, r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview")

from server import ExplorerManager

proj_dir = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\minimlist_style_anime_standing_long__d54104")
blend_file = proj_dir / "scene.blend"

print("Starting ExplorerManager test...")
mgr = ExplorerManager()

try:
    info = mgr.start(proj_dir, blend_file, "minimlist_style_anime_standing_long__d54104", preferred_port=8765)
    print("Start info:", info)
    url = info["url"]
    print(f"Connecting to {url}...")
    
    # Try fetching index.html
    req = urllib.request.urlopen(url, timeout=5)
    print(f"Status: {req.status}, headers: {req.headers.get_content_type()}")
    html = req.read()
    print(f"Read {len(html)} bytes from index.html")

    # Try fetching /scene
    scene_url = url + "scene"
    print(f"Connecting to {scene_url}...")
    sreq = urllib.request.urlopen(scene_url, timeout=30)
    print(f"Status: {sreq.status}")
    scene_data = sreq.read()
    print(f"Read {len(scene_data)} bytes from /scene: {scene_data[:200]}")

except Exception as e:
    print(f"Exception during test: {e}")
    traceback.print_exc()

finally:
    print("Stopping explorer...")
    mgr.stop()
    print("Stopped.")
