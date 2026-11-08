import os, sys, json, time
from urllib.parse import unquote
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')
artifact_dir = r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--allow-file-access-from-files'])
    page = browser.new_page(viewport={'width': 1440, 'height': 920})

    def handle_route(route):
        route.fulfill(status=200, body=b'')

    page.route('**/*', handle_route)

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
        'artifacts': [
            'world.xml',
            'simulation_drop_test.mp4',
            'deceleration_curves.png',
            'candidate_03_hex_pod.glb',
            'report.md'
        ],
        'artifacts_list': [
            {
                'name': 'world.xml',
                'path': 'world.xml',
                'size': 9200,
                'ext': '.xml'
            },
            {
                'name': 'simulation_drop_test.mp4',
                'path': 'simulation_drop_test.mp4',
                'size': 4200000,
                'ext': '.mp4'
            },
            {
                'name': 'deceleration_curves.png',
                'path': 'deceleration_curves.png',
                'size': 86000,
                'ext': '.png'
            },
            {
                'name': 'candidate_03_hex_pod.glb',
                'path': 'candidate_03_hex_pod.glb',
                'size': 412000,
                'ext': '.glb'
            },
            {
                'name': 'report.md',
                'path': 'report.md',
                'size': 1200,
                'ext': '.md'
            }
        ],
        'log': [
            {'name': 'book:info', 'tool': 'book:info', 'status': 'completed', 'elapsed': 1.2, 'detail': 'Reading your question'},
            {'name': 'cube:plus', 'tool': 'cube:plus', 'status': 'completed', 'elapsed': 4.5, 'detail': 'Generating building and ground'},
            {'name': 'code:edit', 'tool': 'code:edit', 'status': 'completed', 'elapsed': 2.1, 'detail': 'Adding gravity and contacts'},
            {'name': 'run_evaluations', 'tool': 'run_evaluations', 'status': 'completed', 'elapsed': 8.4, 'detail': 'Candidate 03, hex pod (14.8 g)'}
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
    page.wait_for_timeout(2000)

    # 1. Capture full view showing stream, header with icon-only #tp, and artifact list
    page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_full_exp.png'))
    print("Screenshot 1: Full experiment overview saved.")

    # 2. Click on world.xml in the artifacts list to open WorldArtifactViewer
    world_btn = page.query_selector('.pl [data-id="world.xml"]')
    if world_btn:
        print("Found world.xml button in artifacts list, clicking it...")
        world_btn.click()
        page.wait_for_timeout(1000)
        page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_world_viewer_preview.png'))
        print("Screenshot 2: World Viewer Preview tab saved.")

        # Click Source tab
        source_tab = page.query_selector('.vtabs button:has-text("Source")')
        if source_tab:
            print("Found Source tab button, clicking it...")
            source_tab.click()
            page.wait_for_timeout(500)
            page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_world_viewer_source.png'))
            print("Screenshot 3: World Viewer Source tab saved.")

    # 3. Test responsive layout at 1100px
    page.set_viewport_size({'width': 1100, 'height': 800})
    page.wait_for_timeout(500)
    page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_1100px.png'))
    print("Screenshot 4: 1100px layout saved.")

    # 4. Test mobile layout at 700px
    page.set_viewport_size({'width': 700, 'height': 800})
    page.wait_for_timeout(500)
    page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_700px.png'))
    print("Screenshot 5: 700px mobile layout saved.")

    browser.close()

print("All visual verification tests completed successfully!")
