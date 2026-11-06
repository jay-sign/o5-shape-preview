import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html")
artifact_dir = os.path.abspath(r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35")
proj_dir = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\minimlist_style_anime_standing_long__d54104")
blend_path = proj_dir / "scene.blend"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files", "--disable-web-security"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    page_errors = []
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    init_script = f"""
    let backendListener = null;
    window.__rpcCalls = [];

    const mockChatData = {{
        chat_id: "chat_001",
        prompt: "Minimalist anime standing on cliff at golden hour",
        title: "Golden Hour Anime Scene",
        status: "ready",
        slug: "minimlist_style_anime_standing_long__d54104",
        project_slug: "minimlist_style_anime_standing_long__d54104",
        has_blend: true,
        blend_path: "{str(blend_path).replace(os.sep, '/')}",
        created: 1730500000,
        messages: [
            {{ role: "user", text: "Minimalist anime standing on cliff at golden hour" }},
            {{ role: "assistant", text: "Created the cliff landscape, anime character silhouette, and golden hour lighting." }}
        ],
        files: [
            {{
                id: "art_blend",
                type: "3d",
                name: "scene.blend",
                filename: "scene.blend",
                path: "{str(blend_path).replace(os.sep, '/')}",
                size: 1540000,
                status: "delivered"
            }}
        ]
    }};

    window.mockProjects = [
        {{
            slug: "minimlist_style_anime_standing_long__d54104",
            name: "Golden Hour Minimalist Anime",
            path: "{str(proj_dir).replace(os.sep, '/')}",
            status: "ready",
            has_blend: true,
            has_scene: true,
            blend_path: "{str(blend_path).replace(os.sep, '/')}",
            chats: [mockChatData],
            chat_count: 1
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
            }} else if (method === 'get_chat') {{
                setTimeout(() => backendListener && backendListener({{
                    id: params?._reqId || 101,
                    result: {{
                        type: 'chat',
                        data: mockChatData
                    }}
                }}), 10);
            }}
            return Promise.resolve(99);
        }},
        listChats: () => Promise.resolve({{ chats: [mockChatData] }}),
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
    page.wait_for_timeout(500)

    # 2. Click the chat in the sidebar
    chat_row = page.wait_for_selector(".chat-row", timeout=5000)
    chat_row.click()
    page.wait_for_timeout(1000)

    # 3. Check if .o5-v3-app is mounted
    page.wait_for_selector(".o5-v3-app", timeout=5000)
    print("o5-v3-app mounted!")

    dock = page.query_selector(".o5-v3-app .dk")
    textarea = page.query_selector(".o5-v3-app textarea")

    # Screenshot 1: Idle state
    dock.screenshot(path=os.path.join(artifact_dir, "real_ui_dock_idle.png"))

    # Screenshot 2: Typing state (Send active)
    textarea.fill("Iterate on the lighting and make the sunlight softer")
    page.wait_for_timeout(300)
    dock.screenshot(path=os.path.join(artifact_dir, "real_ui_dock_typing_send.png"))

    # Screenshot 3: Stop state (Simulating active generation with no steer text)
    textarea.fill("")
    page.evaluate("""() => {
        const btn = document.querySelector('.o5-v3-app .send');
        if (btn) {
            btn.className = 'send stop is-stop';
            btn.innerHTML = '<svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><rect width="12" height="12" rx="2.6" /></svg>';
            btn.setAttribute('title', 'Stop execution');
            btn.removeAttribute('disabled');
        }
    }""")
    page.wait_for_timeout(300)
    dock.screenshot(path=os.path.join(artifact_dir, "real_ui_dock_stop_active.png"))

    # Screenshot 4: Full page with stop active
    page.screenshot(path=os.path.join(artifact_dir, "real_ui_full_page_with_stop.png"))

    print("Success! Screenshots captured.")
    browser.close()
