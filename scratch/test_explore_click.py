import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html")
proj_dir = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\minimlist_style_anime_standing_long__d54104")
blend_path = proj_dir / "scene.blend"

sys.path.insert(0, r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview")
from server import ExplorerManager

print("1. Starting ExplorerManager...")
mgr = ExplorerManager()
info = mgr.start(proj_dir, blend_path, "minimlist_style_anime_standing_long__d54104", preferred_port=8765)
print("Explorer info:", info)
explorer_url = info["url"]

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files", "--disable-web-security"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})

        page_errors = []
        page.on("pageerror", lambda err: page_errors.append(f"PAGE ERROR: {err}"))
        page.on("console", lambda msg: print(f"[Browser Console] {msg.type}: {msg.text}"))

        print(f"2. Navigating directly to {explorer_url}...")
        resp = page.goto(explorer_url, wait_until="networkidle", timeout=15000)
        print("Response status:", resp.status if resp else "None")
        page.wait_for_timeout(3000)

        # Check canvas or errors
        canvas = page.locator("#frame")
        print("Canvas found:", canvas.is_visible())
        page.screenshot(path=r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\direct_explorer_test.png")

        browser.close()

except Exception as e:
    print("Exception in test:", e)

finally:
    print("Stopping explorer...")
    mgr.stop()
    print("Stopped.")
