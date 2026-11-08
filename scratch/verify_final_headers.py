import os, json
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')
artifact_dir = r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--allow-file-access-from-files'])
    
    # Test 1: Project with world ("Train Agent To Navigate")
    for vp_w in [1440, 1100, 850, 700]:
        page = browser.new_page(viewport={'width': vp_w, 'height': 800})
        
        mock_chat = {
            'experiment_id': 'exp_terrain_01',
            'chat_id': 'exp_terrain_01',
            'project_slug': 'train_agent_to_navigate__xyz',
            'slug': 'train_agent_to_navigate__xyz',
            'prompt': "Train an agent to navigate this rugged terrain with these selection criteria. Optimize locomotion stability.",
            'status': 'complete',
            'has_world': True,
            'has_blend': True,
            'blend_path': 'terrain_stage.blend',
            'world_name': 'Train Agent To Navigate',
            'artifacts': ['world.xml', 'simulation_terrain.mp4'],
            'artifacts_list': [
                {'name': 'world.xml', 'path': 'world.xml', 'size': 12000, 'ext': '.xml'},
                {'name': 'simulation_terrain.mp4', 'path': 'simulation_terrain.mp4', 'size': 5000000, 'ext': '.mp4'}
            ],
            'log': [
                {'name': 'book:info', 'tool': 'book:info', 'status': 'completed', 'elapsed': 1.2, 'detail': 'Reading your question'},
            ]
        }

        mock_projects = [{
            'slug': 'train_agent_to_navigate__xyz',
            'name': 'Train Agent To Navigate',
            'has_world': True,
            'has_blend': True,
            'blend_path': 'terrain_stage.blend',
            'world_name': 'Train Agent To Navigate',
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
                readArtifact: () => Promise.resolve({{ content: '' }}),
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
        page.wait_for_selector('header', timeout=10000)
        page.wait_for_timeout(1000)
        
        info = page.evaluate('''() => {
            const pw = document.querySelector("#pw");
            const ph = document.querySelector("#ph");
            const explore = document.querySelector("#explore");
            const hdr = document.querySelector("header");
            const pwr = pw ? pw.getBoundingClientRect() : null;
            const phr = ph ? ph.getBoundingClientRect() : null;
            return {
                pwText: pw ? pw.innerText : null,
                pwHeight: pwr ? pwr.height : null,
                pwWidth: pwr ? pwr.width : null,
                phHeight: phr ? phr.height : null,
                hasExplore: !!explore,
                hdrHeight: hdr ? hdr.getBoundingClientRect().height : null
            };
        }''')
        print(f"Viewport {vp_w}px with world:", info)
        page.screenshot(path=os.path.join(artifact_dir, f'verified_header_world_{vp_w}px.png'))
        page.close()
        
    browser.close()
