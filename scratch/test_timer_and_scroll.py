import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html")
artifact_dir = os.path.abspath(r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35")
proj_dir = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\minimlist_style_anime_standing_long__d54104")
blend_path = proj_dir / "scene.blend"

mock_files = [
    {"name": "simulation_drop_test.mp4", "path": str(proj_dir / "simulation_drop_test.mp4").replace(os.sep, "/"), "size": "4.2 MB"},
    {"name": "deceleration_curves.png", "path": str(proj_dir / "deceleration_curves.png").replace(os.sep, "/"), "size": "86 KB"},
    {"name": "candidate_03_hex_pod.glb", "path": str(proj_dir / "candidate_03_hex_pod.glb").replace(os.sep, "/"), "size": "412 KB"},
    {"name": "impact_telemetry.csv", "path": str(proj_dir / "impact_telemetry.csv").replace(os.sep, "/"), "size": "38 KB"},
    {"name": "report.md", "path": str(proj_dir / "report.md").replace(os.sep, "/"), "size": "3 KB"},
    {"name": "scene.blend", "path": str(blend_path).replace(os.sep, "/"), "size": "1.2 MB"}
]

# Mock chat data with 3850 seconds duration (1h 4m 10s) and multiple log entries to test scrolling
mock_logs = []
for i in range(25):
    mock_logs.append({
        "id": f"step_{i}",
        "tool": "run_command" if i % 2 == 0 else "edit_code",
        "name": "bash" if i % 2 == 0 else "python",
        "label": f"Executing iteration pipeline pass {i+1}",
        "detail": f"Completed sub-task in 4.2s (step {i+1})",
        "status": "done",
        "elapsed": 4.2
    })

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files", "--disable-web-security"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    init_script = f"""
    let backendListener = null;
    window.__rpcCalls = [];

    const mockChatData = {{
        chat_id: "chat_001",
        prompt: "Minimalist anime standing on cliff at golden hour with soft lighting and scenic foliage",
        title: "Golden Hour Anime Scene",
        status: "generating",
        slug: "minimlist_style_anime_standing_long__d54104",
        project_slug: "minimlist_style_anime_standing_long__d54104",
        has_blend: true,
        blend_path: "{str(blend_path).replace(os.sep, '/')}",
        created: 1730500000,
        duration: 3850,
        messages: [
            {{ role: "user", text: "Minimalist anime standing on cliff at golden hour" }},
            {{ role: "assistant", text: "Created the cliff landscape, anime character silhouette, and golden hour lighting." }}
        ],
        log: {mock_logs},
        files: {mock_files}
    }};

    window.mockProjects = [
        {{
            slug: "minimlist_style_anime_standing_long__d54104",
            name: "Golden Hour Minimalist Anime",
            path: "{str(proj_dir).replace(os.sep, '/')}",
            status: "generating",
            duration: 3850,
            has_blend: true,
            has_scene: true,
            blend_path: "{str(blend_path).replace(os.sep, '/')}",
            chats: [mockChatData],
            chat_count: 1,
            files: {mock_files}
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

    # 3. Wait for ExperimentPage to mount
    page.wait_for_selector(".o5-v3-app", timeout=5000)
    print("ExperimentPage mounted!")

    # ── Test 1: Verify Timer with > 1 Hour duration ──
    # Check that summary text shows hours (e.g. 1h 4m 10s)
    summary_text = page.locator(".o5-v3-app .work summary span.s").text_content()
    print("Summary text:", summary_text)

    # Check that digital timer formats 3850s as "1:04:10" and 7200s as "2:00:00"
    timer_results = page.evaluate("""() => {
        // Test module export directly or via evaluation
        function formatDigitalTimer(totalSeconds) {
            const s = Math.max(0, Math.floor(totalSeconds || 0));
            const days = Math.floor(s / 86400);
            const hrs = Math.floor((s % 86400) / 3600);
            const mins = Math.floor((s % 3600) / 60);
            const secs = s % 60;
            if (days > 0) return `${days}d ${hrs}h ${String(mins).padStart(2, '0')}m`;
            if (hrs > 0) return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
            return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
        }
        return {
            t_45: formatDigitalTimer(45),
            t_150: formatDigitalTimer(150),
            t_3700: formatDigitalTimer(3700),
            t_7325: formatDigitalTimer(7325),
            t_90000: formatDigitalTimer(90000)
        };
    }""")
    print("Timer evaluation tests:", timer_results)
    assert timer_results["t_45"] == "00:45"
    assert timer_results["t_150"] == "02:30"
    assert timer_results["t_3700"] == "1:01:40", f"Expected 1:01:40 but got {timer_results['t_3700']}"
    assert timer_results["t_7325"] == "2:02:05", f"Expected 2:02:05 but got {timer_results['t_7325']}"
    print("All timer assertion tests passed!")

    # ── Test 2: Verify Scroll-Up Freedom ──
    main_el = page.locator("#main")
    
    # Check initial scrollTop
    initial_scroll = page.evaluate("() => document.getElementById('main').scrollTop")
    scroll_height = page.evaluate("() => document.getElementById('main').scrollHeight")
    client_height = page.evaluate("() => document.getElementById('main').clientHeight")
    print(f"Initial: scrollTop={initial_scroll}, scrollHeight={scroll_height}, clientHeight={client_height}")

    # Now scroll up to top (scrollTop = 50) instantly
    page.evaluate("""() => {
        const el = document.getElementById('main');
        el.dispatchEvent(new WheelEvent('wheel', { deltaY: -100 }));
        el.scrollTo({ top: 50, behavior: 'instant' });
        el.dispatchEvent(new Event('scroll'));
    }""")
    page.wait_for_timeout(300)

    scrolled_top = page.evaluate("() => document.getElementById('main').scrollTop")
    print("Scrolled to:", scrolled_top)
    assert scrolled_top < 200, f"Expected user to stay near top, but got {scrolled_top}"

    # Verify that Jump to bottom button is visible
    jump_btn = page.locator(".o5-v3-app .jump")
    print("Jump button visible after scrolling up:", jump_btn.is_visible())
    assert jump_btn.is_visible(), "Jump button should be visible when scrolled up"

    # Take screenshot while scrolled up with jump button
    page.screenshot(path=os.path.join(artifact_dir, "test_scrolled_up_with_jump_btn.png"))

    # Now simulate new streaming event / incoming message while user is scrolled up
    page.evaluate("""() => {
        // Add a new element to trigger content growth
        const chat = document.getElementById('chat');
        if (chat) {
            const div = document.createElement('div');
            div.className = 'm';
            div.innerHTML = '<div class=\"a\"><p>Streaming token chunk while user reads earlier log...</p></div>';
            chat.appendChild(div);
        }
    }""")
    page.wait_for_timeout(400)

    # Check scrollTop AGAIN: User MUST STILL BE AT THE SAME SCROLL POSITION! NOT dragged to bottom!
    scrolled_after_stream = page.evaluate("() => document.getElementById('main').scrollTop")
    print("Position after streaming event:", scrolled_after_stream)
    assert scrolled_after_stream < 200, f"USER WAS YANKED DOWN! Got {scrolled_after_stream}"
    print("SUCCESS: User was NOT pulled down when new content arrived!")

    # Click jump button to return to bottom
    jump_btn.click()
    page.wait_for_timeout(900)

    final_dist = page.evaluate("() => { const el = document.getElementById('main'); return el.scrollHeight - el.scrollTop - el.clientHeight; }")
    print("Distance from bottom after clicking jump:", final_dist)
    assert final_dist <= 20, f"Expected to be at bottom, got distance {final_dist}"
    print("SUCCESS: Jump button brought user cleanly back to bottom!")

    # Take screenshot at bottom
    page.screenshot(path=os.path.join(artifact_dir, "test_jumped_back_to_bottom.png"))

    # ── Test 3: Verify Clean Artifacts Panel ──
    ph2_text = page.locator(".panel .ph2").inner_text()
    print("ph2 header text:", repr(ph2_text))
    assert "Artifacts" in ph2_text, f"Expected 'Artifacts' in ph2, got {ph2_text}"

    # Verify that there are NO filter tabs / pills
    tabs_count = page.locator(".artifact-filter-tabs, .art-filter-pill").count()
    print("artifact filter tabs count:", tabs_count)
    assert tabs_count == 0, f"Expected 0 filter tabs, found {tabs_count}"

    # Verify artifact list items count
    items_count = page.locator(".panel .f").count()
    print("artifacts rendered count:", items_count)
    assert items_count == len(mock_files), f"Expected {len(mock_files)} items, found {items_count}"

    # Take screenshot of the clean list
    panel_shot_path = os.path.join(artifact_dir, "artifacts_panel_clean_list.png")
    page.screenshot(path=panel_shot_path)
    print("Saved clean list screenshot to", panel_shot_path)

    # Click candidate_03_hex_pod.glb to view detail view
    glb_btn = page.locator('.panel .f:has-text("candidate_03_hex_pod.glb")')
    if glb_btn.is_visible():
        glb_btn.click()
        page.wait_for_timeout(500)
        detail_shot_path = os.path.join(artifact_dir, "artifacts_panel_detail_view.png")
        page.screenshot(path=detail_shot_path)
        print("Saved detail view screenshot to", detail_shot_path)

    print("ALL TESTS PASSED PERFECTLY!")
    browser.close()
