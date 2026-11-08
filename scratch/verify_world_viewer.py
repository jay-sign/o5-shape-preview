import os, sys, json
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')
artifact_dir = r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--allow-file-access-from-files'])
    page = browser.new_page(viewport={'width': 1440, 'height': 920})

    mock_chat = {
        'experiment_id': 'exp_20261108_test_01',
        'chat_id': 'exp_20261108_test_01',
        'project_slug': 'egg_drop_test__a1b2c3',
        'slug': 'egg_drop_test__a1b2c3',
        'prompt': "What's the cheapest way to drop an egg from two stories without breaking it?",
        'status': 'complete',
        'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\egg_drop_test__a1b2c3\experiments\exp_20261108_test_01',
        'files': [],
        'has_world': True,
        'world_name': 'Two-story concrete drop tower',
        'artifacts': ['world.xml', 'simulation_drop_test.mp4'],
        'artifacts_list': [
            {'name': 'world.xml', 'path': 'world.xml', 'size': 9200, 'ext': '.xml'},
            {'name': 'simulation_drop_test.mp4', 'path': 'simulation_drop_test.mp4', 'size': 4200000, 'ext': '.mp4'}
        ],
        'log': [
            {'name': 'book:info', 'tool': 'book:info', 'status': 'completed', 'elapsed': 1.2, 'detail': 'Reading your question'},
            {'name': 'cube:plus', 'tool': 'cube:plus', 'status': 'completed', 'elapsed': 4.5, 'detail': 'Generating building and ground'}
        ]
    }

    mock_projects = [{
        'slug': 'egg_drop_test__a1b2c3',
        'name': 'Egg drop test',
        'has_world': True,
        'world_name': 'Two-story concrete drop tower',
        'chats': [mock_chat]
    }]

    page.add_init_script(f'''
        window.__mockProjects = {json.dumps(mock_projects)};
        window.api = {{
            getBackendStatus: () => Promise.resolve({{ ready: true, projects: window.__mockProjects }}),
            getRecentProjects: () => Promise.resolve(window.__mockProjects),
            getChat: (slug, id) => Promise.resolve(window.__mockProjects[0].chats[0]),
            listChats: () => Promise.resolve(window.__mockProjects[0].chats),
            readFile: () => Promise.resolve(new ArrayBuffer(8)),
            readArtifact: () => Promise.resolve({{ content: '<mujoco model="two_story_tower"><worldbody><geom name="ground" type="plane" size="20 20 0.1"/><body name="tower" pos="0 0 3.1"><geom name="walls" type="box" size="3 2.2 3.1"/></body></worldbody></mujoco>' }}),
            getPathForFile: (f) => f.name || '',
            onBackendMessage: (cb) => {{
                window.__backendListener = cb;
                setTimeout(() => {{
                    cb({{ result: {{ type: 'projects', data: window.__mockProjects }} }});
                    cb({{ result: {{ type: 'chat', data: window.__mockProjects[0].chats[0] }} }});
                }}, 50);
                return () => {{}};
            }},
            removeAllBackendListeners: () => {{}},
            send: (ch, data) => {{}}
        }};
    ''')

    page.goto(f'file:///{html_path}')
    page.wait_for_timeout(2500)

    # Click world.xml button
    page.click('#panel button[data-id="world.xml"]')
    page.wait_for_timeout(1000)

    # Inspect viewer state
    viewer_info = page.evaluate('''() => {
        const vtabs = Array.from(document.querySelectorAll(".vtabs button")).map(b => ({
            text: b.innerText,
            cls: b.className
        }));
        const stats = Array.from(document.querySelectorAll(".stats div")).map(s => s.innerText.replace(/\\n/g, ' '));
        const canvas = !!document.querySelector(".vstage canvas");
        const code = !!document.querySelector(".vbody .code");
        return { vtabs, stats, canvas, code };
    }''')
    print("WORLD VIEWER PREVIEW INFO:", json.dumps(viewer_info, indent=2))

    # Take screenshot of Preview tab
    preview_shot = os.path.join(artifact_dir, 'v3_verified_world_stage_preview.png')
    page.screenshot(path=preview_shot)
    print("Screenshot saved to", preview_shot)

    # Click Source tab
    page.click('.vtabs button:has-text("Source")')
    page.wait_for_timeout(500)

    source_info = page.evaluate('''() => {
        const lines = document.querySelectorAll(".code .ln").length;
        const codeSample = document.querySelector(".code") ? document.querySelector(".code").innerText.slice(0, 150) : "";
        return { lines, codeSample };
    }''')
    print("WORLD VIEWER SOURCE INFO:", json.dumps(source_info, indent=2))

    # Take screenshot of Source tab
    source_shot = os.path.join(artifact_dir, 'v3_verified_world_stage_source.png')
    page.screenshot(path=source_shot)
    print("Screenshot saved to", source_shot)

    browser.close()
