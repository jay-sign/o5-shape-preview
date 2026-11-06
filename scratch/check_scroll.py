from playwright.sync_api import sync_playwright
import os, json

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page(viewport={'width': 1400, 'height': 900})

    mock_chat = {
        'experiment_id': 'exp_20261104_093659_703e96',
        'chat_id': 'exp_20261104_093659_703e96',
        'project_slug': 'train_agent_navigate__ed3b76',
        'slug': 'train_agent_navigate__ed3b76',
        'prompt': 'Train Agent To Navigate',
        'status': 'complete',
        'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96',
        'files': ['hillside_town.jpg'],
        'artifacts': ['stability_comparison.png', 'terrain_navigation.mp4'],
        'artifacts_list': [],
        'log': [
            {'name': 'list_directory', 'tool': 'list_directory', 'status': 'completed', 'duration': 0.05, 'path': 'world.xml'},
            {'name': 'read_file_chunk', 'tool': 'read_file_chunk', 'status': 'completed', 'duration': 0.04, 'path': 'world.xml'},
            {'name': 'deliberate', 'tool': 'deliberate', 'status': 'completed', 'duration': 1.2, 'detail': 'Deep Deliberation'}
        ]
    }

    mock_projects = [{
        'slug': 'train_agent_navigate__ed3b76',
        'name': 'Train Agent Navigate',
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
    page.wait_for_timeout(2500)

    res = page.evaluate('''() => {
        const main = document.querySelector("#main");
        const chat = document.querySelector("#chat");
        const left = document.querySelector(".left");
        const app = document.querySelector("#app");
        const root = document.querySelector(".o5-v3-root");
        const mainEl = document.querySelector("main.main");
        return {
            mainEl: mainEl ? { h: mainEl.offsetHeight, overflow: getComputedStyle(mainEl).overflow } : null,
            root: root ? { h: root.offsetHeight, overflow: getComputedStyle(root).overflow } : null,
            app: app ? { h: app.offsetHeight, overflow: getComputedStyle(app).overflow } : null,
            left: left ? { h: left.offsetHeight, overflow: getComputedStyle(left).overflow } : null,
            main: main ? {
                h: main.offsetHeight,
                scrollH: main.scrollHeight,
                scrollTop: main.scrollTop,
                overflowY: getComputedStyle(main).overflowY,
                scrollbarWidth: getComputedStyle(main).scrollbarWidth
            } : null,
            chatH: chat ? chat.offsetHeight : null
        };
    }''')
    print("BODY:", page.evaluate('() => document.body.innerHTML.slice(0, 500)'))
    page.screenshot(path=os.path.join(os.path.dirname(html_path), '../../scratch/test.png'))
    b.close()
