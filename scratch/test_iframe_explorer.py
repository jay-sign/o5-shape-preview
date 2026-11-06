import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

proj_dir = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\minimlist_style_anime_standing_long__d54104")
blend_path = proj_dir / "scene.blend"

sys.path.insert(0, r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview")
from server import ExplorerManager

print("Starting ExplorerManager on 8765...")
mgr = ExplorerManager()
info = mgr.start(proj_dir, blend_path, "minimlist_style_anime_standing_long__d54104", preferred_port=8765)
print("Explorer info:", info)
explorer_url = info["url"]

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files", "--disable-web-security"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})

        child_errors = []
        page.on("pageerror", lambda err: print(f"[Page Error] {err}"))
        page.on("console", lambda msg: print(f"[Console {msg.type}] {msg.text}"))

        # Create a page with an iframe pointing to explorer_url
        test_html = f"""
        <!DOCTYPE html>
        <html>
        <head><title>Iframe Test</title></head>
        <body style="margin:0;background:#111;">
            <h1>Testing Iframe</h1>
            <iframe id="test-frame" src="{explorer_url}" style="width:100vw;height:80vh;border:none;" allow="pointer-lock; fullscreen"></iframe>
        </body>
        </html>
        """
        temp_html_path = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\scratch\iframe_test.html")
        temp_html_path.write_text(test_html, encoding="utf-8")

        print(f"Loading {temp_html_path.as_uri()}...")
        page.goto(temp_html_path.as_uri())
        
        # Wait up to 10 seconds for frame
        frame_element = page.locator("#test-frame")
        print("Iframe locator present:", frame_element.count() > 0)
        
        frame = page.frame(name="test-frame") or page.main_frame.child_frames[0]
        print("Child frame found:", frame is not None)
        
        # Wait for frame ready
        time.sleep(5)
        page.screenshot(path=r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\iframe_explorer_test.png")
        print("Screenshot saved to iframe_explorer_test.png")

        browser.close()

except Exception as e:
    print("Exception in iframe test:", e)

finally:
    print("Stopping explorer...")
    mgr.stop()
    print("Stopped.")
