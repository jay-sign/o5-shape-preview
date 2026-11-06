import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview")
from server import ExplorerManager

html_path = os.path.abspath(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html")
artifact_dir = os.path.abspath(r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35")
proj_dir = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\minimlist_style_anime_standing_long__d54104")
blend_path = proj_dir / "scene.blend"

print("1. Starting mock Explorer test...")
mgr = ExplorerManager()

# Start actual explorer backend
info = mgr.start(proj_dir, blend_path, "minimlist_style_anime_standing_long__d54104")
print("Live explorer started:", info)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files", "--disable-web-security"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    page_errors = []
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    init_script = f"""
    let backendListener = null;
    window.__rpcCalls = [];

    window.mockProjects = [
        {{
            slug: "minimlist_style_anime_standing_long__d54104",
            name: "Golden Hour Minimalist Anime",
            path: "{str(proj_dir).replace(os.sep, '/')}",
            status: "ready",
            has_blend: true,
            has_scene: true,
            blend_path: "{str(blend_path).replace(os.sep, '/')}",
            chats: [],
            chat_count: 0
        }}
    ];

    window.api = {{
        getBackendStatus: () => Promise.resolve({{ ready: true, projects: window.mockProjects }}),
        onBackendStatus: (cb) => {{ setTimeout(() => cb({{ ready: true }}), 10); return () => {{}}; }},
        onBackendMessage: (cb) => {{
            backendListener = cb;
            window.__sendBackend = (msg) => cb(msg);
            setTimeout(() => {{
                cb({{ event: 'ready' }});
                cb({{ result: window.mockProjects }});
            }}, 30);
            return () => {{}};
        }},
        send: (method, params) => {{
            window.__rpcCalls.push({{ method, params }});
            if (method === 'list_projects') {{
                setTimeout(() => backendListener && backendListener({{ result: window.mockProjects }}), 10);
            }} else if (method === 'start_explorer') {{
                setTimeout(() => {{
                    backendListener && backendListener({{
                        id: 99,
                        slug: "minimlist_style_anime_standing_long__d54104",
                        result: {{
                            ok: true,
                            url: "{info['url']}",
                            port: {info['port']},
                            slug: "minimlist_style_anime_standing_long__d54104"
                        }}
                    }});
                }}, 50);
            }} else if (method === 'stop_explorer') {{
                setTimeout(() => backendListener && backendListener({{ id: 100, result: {{ ok: true }} }}), 10);
            }}
            return Promise.resolve(99);
        }},
        listChats: () => Promise.resolve({{ chats: [] }}),
        newChat: () => Promise.resolve({{ chat_id: "exp_002" }}),
        selectDirectory: () => Promise.resolve("C:/projects/selected_dir"),
        readFile: () => Promise.resolve(new ArrayBuffer(1024)),
        openFolder: (p) => Promise.resolve(true),
        openFile: (p) => Promise.resolve(true),
        openUrl: (u) => Promise.resolve(true)
    }};
    """

    page.add_init_script(init_script)
    page.goto(f"file:///{html_path.replace(os.sep, '/')}")
    page.wait_for_timeout(800)

    # 1. Select the project in dropdown
    proj_btn = page.locator('button.project-selector-pill')
    proj_btn.click()
    page.wait_for_timeout(300)
    item = page.locator('.project-dropdown-item:has-text("Golden Hour Minimalist Anime")')
    item.click()
    page.wait_for_timeout(400)

    # 2. Click Explore World pill
    explore_btn = page.locator(".explore-world-pill")
    print("Explore World pill visible:", explore_btn.is_visible())
    assert explore_btn.is_visible()
    explore_btn.click()

    # 3. Wait for ExplorerViewer to mount
    print("Waiting for ExplorerViewer...")
    page.wait_for_selector(".explorer-viewer-container", timeout=5000)
    print("ExplorerViewer mounted successfully!")

    # 4. Wait for iframe to load the live explorer URL
    page.wait_for_selector("iframe.explorer-iframe", timeout=8000)
    iframe = page.locator("iframe.explorer-iframe")
    src = iframe.get_attribute("src")
    print(f"Iframe mounted with src: {src}")
    assert src == info["url"]

    # Wait for iframe internal content
    page.wait_for_timeout(4000)
    page.screenshot(path=os.path.join(artifact_dir, "explorer_e2e_live_viewport.png"))
    print("Saved explorer_e2e_live_viewport.png")

    # 5. Click the back button to return to home
    back_btn = page.locator(".explorer-back-btn")
    assert back_btn.is_visible()
    back_btn.click()
    page.wait_for_timeout(500)

    # Verify returned to ProjectView
    home_view = page.locator(".project-view.empty-state")
    print("Returned to Home ProjectView:", home_view.is_visible())
    assert home_view.is_visible()
    page.screenshot(path=os.path.join(artifact_dir, "explorer_e2e_returned_home.png"))
    print("Saved explorer_e2e_returned_home.png")

    browser.close()

mgr.stop()
print("All E2E Explorer tests PASSED successfully!")
