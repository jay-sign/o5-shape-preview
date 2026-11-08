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

    # Check panel HTML
    panel_info = page.evaluate('''() => {
        const p = document.querySelector("#panel");
        const listItems = Array.from(document.querySelectorAll("#panel [data-id]")).map(el => ({
            id: el.getAttribute("data-id"),
            tag: el.tagName,
            cls: el.className,
            text: el.innerText.slice(0, 50)
        }));
        const headerButtons = Array.from(document.querySelectorAll("header button")).map(b => ({
            id: b.id,
            cls: b.className,
            html: b.innerHTML
        }));
        return {
            panelFound: !!p,
            listItems,
            headerButtons
        };
    }''')
    print("PANEL INFO:", json.dumps(panel_info, indent=2))

    browser.close()
