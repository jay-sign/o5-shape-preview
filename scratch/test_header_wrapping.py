import os, json
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')
artifact_dir = r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--allow-file-access-from-files'])
    # Try different viewport widths (e.g. 1000px, 900px, 800px, 1200px)
    for width in [1200, 1000, 850, 700]:
        page = browser.new_page(viewport={'width': width, 'height': 800})

        mock_chat = {
            'experiment_id': 'exp_terrain_01',
            'chat_id': 'exp_terrain_01',
            'project_slug': 'train_agent_to_navigate__xyz',
            'slug': 'train_agent_to_navigate__xyz',
            'prompt': "Train an agent to navigate this rugged terrain with these selection criteria. Optimize locomotion stability.",
            'status': 'stopped',
            'has_world': False,
            'world_name': 'No world yet',
            'artifacts': [],
            'artifacts_list': [],
            'log': [
                {'name': 'book:info', 'tool': 'book:info', 'status': 'completed', 'elapsed': 1.2, 'detail': 'Reading your question'},
            ]
        }

        mock_projects = [{
            'slug': 'train_agent_to_navigate__xyz',
            'name': 'Train Agent To Navigate',
            'has_world': False,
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
        page.wait_for_timeout(1500)

        pw_info = page.evaluate('''() => {
            const pw = document.querySelector("#pw");
            const ph = document.querySelector("#ph");
            const path = document.querySelector(".path");
            if (!pw) return null;
            const cs = window.getComputedStyle(pw);
            const r = pw.getBoundingClientRect();
            return {
                text: pw.innerText,
                whiteSpace: cs.whiteSpace,
                rect: { width: r.width, height: r.height },
                display: cs.display,
                lineHeight: cs.lineHeight,
                pathHeight: path.getBoundingClientRect().height,
                pathHtml: path.outerHTML
            };
        }''')
        print(f"Viewport {width}px info:")
        import pprint
        pprint.pprint(pw_info)
        page.screenshot(path=os.path.join(artifact_dir, f'test_header_wrap_{width}px.png'))
        page.close()

    browser.close()
