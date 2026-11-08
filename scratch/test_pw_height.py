import os, json
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1000, 'height': 800})
    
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
                setTimeout(() => {{
                    cb({{ result: window.__mockProjects }});
                }}, 50);
                setTimeout(() => {{
                    cb({{ result: {{ type: 'chat', data: window.__mockProjects[0].chats[0] }} }});
                }}, 200);
                return () => {{}};
            }},
            removeAllBackendListeners: () => {{}},
            send: (ch, data) => {{}}
        }};
    ''')

    page.goto(f'file:///{html_path}')
    page.wait_for_timeout(1000)
    
    pw_info = page.evaluate('''() => {
        const pw = document.querySelector("#pw");
        if (!pw) return 'no pw found';
        const cs = window.getComputedStyle(pw);
        const r = pw.getBoundingClientRect();
        return {
            innerText: pw.innerText,
            offsetHeight: pw.offsetHeight,
            scrollHeight: pw.scrollHeight,
            lineHeight: cs.lineHeight,
            fontSize: cs.fontSize,
            whiteSpace: cs.whiteSpace,
            overflowWrap: cs.overflowWrap,
            wordBreak: cs.wordBreak,
            rect: { width: r.width, height: r.height },
            parentRect: pw.parentElement.getBoundingClientRect(),
            parentHtml: pw.parentElement.outerHTML
        };
    }''')
    import pprint
    pprint.pprint(pw_info)
    page.screenshot(path=r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\test_pw_rendered.png')
    browser.close()
