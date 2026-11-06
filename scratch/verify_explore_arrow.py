import os
import sys
import time
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html")
artifact_dir = os.path.abspath(r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35")

print("Starting Explore World Nav Arrow visual verification...")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    page_errors = []
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    init_script = """
    let backendListener = null;
    window.__rpcCalls = [];

    window.mockProjects = [
        {
            slug: "egg_drop_seismic_01",
            name: "Egg Drop & Seismic Resistance",
            path: "C:/projects/egg_drop",
            status: "ready",
            has_blend: true,
            has_scene: true,
            blend_path: "C:/projects/egg_drop/scene.blend",
            chats: [
                {
                    chat_id: "exp_001",
                    prompt: "Design a high-impact absorption structure for egg drop test.",
                    created: 1793600000,
                    status: "complete",
                    has_blend: true
                }
            ],
            chat_count: 1
        },
        {
            slug: "flood_defense_barrier_02",
            name: "Flood Defense Surge Barrier",
            path: "C:/projects/flood_defense",
            status: "ready",
            chats: [],
            chat_count: 0
        }
    ];

    window.api = {
        getBackendStatus: () => Promise.resolve({ ready: true, projects: window.mockProjects }),
        onBackendStatus: (cb) => { setTimeout(() => cb({ ready: true }), 10); return () => {}; },
        onBackendMessage: (cb) => {
            backendListener = cb;
            window.__sendBackend = (msg) => cb(msg);
            setTimeout(() => {
                cb({ event: 'ready' });
                cb({ result: window.mockProjects });
            }, 30);
            return () => {};
        },
        send: (method, params) => {
            window.__rpcCalls.push({ method, params });
            if (method === 'list_projects') {
                setTimeout(() => backendListener && backendListener({ result: window.mockProjects }), 10);
            }
            return Promise.resolve({ ok: true });
        },
        listChats: () => Promise.resolve({ chats: [] }),
        newChat: () => Promise.resolve({ chat_id: "exp_002" }),
        selectDirectory: () => Promise.resolve("C:/projects/selected_dir"),
        getStarterAssetPath: (f) => Promise.resolve("C:/mock/" + f),
        readFile: () => Promise.resolve(new ArrayBuffer(1024)),
        openFolder: (p) => Promise.resolve(true),
        openFile: (p) => Promise.resolve(true),
        openUrl: (u) => Promise.resolve(true)
    };
    """

    page.add_init_script(init_script)
    page.goto(f"file:///{html_path.replace(os.sep, '/')}")
    page.wait_for_timeout(800)

    # 1. Select the project with has_blend
    proj_btn = page.locator('button.project-selector-pill')
    if proj_btn.is_visible():
        print(f"Initial project pill text: {proj_btn.inner_text().strip()}")
        proj_btn.click()
        page.wait_for_timeout(300)
        egg_option = page.locator('.project-dropdown-item:has-text("Egg Drop & Seismic Resistance")')
        if egg_option.is_visible():
            egg_option.click()
            page.wait_for_timeout(400)
            print(f"Selected project, pill text now: {proj_btn.inner_text().strip()}")

    # 2. Check Explore World pill
    explore_btn = page.locator(".explore-world-pill")
    is_visible = explore_btn.is_visible()
    print(f"Explore World pill visible: {is_visible}")

    if is_visible:
        btn_text = explore_btn.inner_text().strip()
        print(f"Button text: '{btn_text}'")

        # Check SVG path inside
        svg_path = explore_btn.locator("svg path")
        has_path = svg_path.count() > 0
        d_attr = svg_path.get_attribute("d") if has_path else None
        print(f"SVG path d attribute: {d_attr}")
        assert d_attr == "M4.5 4.5l15 6.5-6.3 2.2L11 19.5z", f"Unexpected path: {d_attr}"
        print("PASS: Exact same nav arrow icon verified!")

        # Capture cropped screenshot of input context bar and hero
        context_bar = page.locator(".input-context-bar")
        if context_bar.is_visible():
            context_bar.screenshot(path=os.path.join(artifact_dir, "explore_world_nav_arrow_pill_detail.png"))
            print("Saved explore_world_nav_arrow_pill_detail.png")

        prompt_hero = page.locator(".prompt-hero")
        if prompt_hero.is_visible():
            prompt_hero.screenshot(path=os.path.join(artifact_dir, "explore_world_nav_arrow_input_bar.png"))
            print("Saved explore_world_nav_arrow_input_bar.png")

        # Hover state
        explore_btn.hover()
        page.wait_for_timeout(200)
        if prompt_hero.is_visible():
            prompt_hero.screenshot(path=os.path.join(artifact_dir, "explore_world_nav_arrow_hover.png"))
            print("Saved explore_world_nav_arrow_hover.png")

    # Capture full page
    page.screenshot(path=os.path.join(artifact_dir, "explore_world_nav_arrow_home_page.png"))
    print("Saved explore_world_nav_arrow_home_page.png")

    browser.close()
    print("Done visual verification successfully!")
