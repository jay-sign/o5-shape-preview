import os, sys, json
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--allow-file-access-from-files'])
    page = browser.new_page(viewport={'width': 1400, 'height': 900})
    
    mock_chat1 = {
        'experiment_id': 'exp1',
        'chat_id': 'exp1',
        'prompt': 'First Experiment',
        'status': 'completed',
        'artifacts': [{'name': 'world.xml', 'kind': 'file', 'size': '2 KB'}]
    }
    mock_chat2 = {
        'experiment_id': 'exp2',
        'chat_id': 'exp2',
        'prompt': 'Second Experiment',
        'status': 'completed',
        'artifacts': []
    }
    mock_projects = [{
        'slug': 'test_proj',
        'name': 'Test Project',
        'chats': [mock_chat1, mock_chat2]
    }]
    
    page.add_init_script(f'''
        window.__mockProjects = {json.dumps(mock_projects)};
        window.api = {{
            getBackendStatus: () => Promise.resolve({{ ready: true, projects: window.__mockProjects }}),
            getRecentProjects: () => Promise.resolve(window.__mockProjects),
            getChat: (slug, id) => {{
                const chat = id === 'exp2' ? window.__mockProjects[0].chats[1] : window.__mockProjects[0].chats[0];
                return Promise.resolve(chat);
            }},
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
            send: (ch, data) => {{
                if (ch === 'get_chat') {{
                    const chat = data.experiment_id === 'exp2' ? window.__mockProjects[0].chats[1] : window.__mockProjects[0].chats[0];
                    setTimeout(() => {{
                        window.__backendListener && window.__backendListener({{ result: {{ type: 'chat', data: chat }} }});
                    }}, 20);
                }}
            }}
        }};
    ''')
    
    page.goto(f'file:///{html_path}')
    page.wait_for_timeout(1000)
    
    # Expand sidebar rail
    expand_btn = page.query_selector('.sidebar.is-collapsed button')
    if expand_btn:
        expand_btn.click()
        page.wait_for_timeout(400)
    
    # Expand project in tree
    page.eval_on_selector('.project-group-header', 'e => e && e.click()')
    page.wait_for_timeout(400)
    
    chat_rows = page.eval_on_selector_all('.chat-row', 'els => els.map(e => e.innerText)')
    print('Chat rows found:', chat_rows)
    
    # Click second experiment
    page.eval_on_selector_all('.chat-row', 'els => { if (els[1]) els[1].click(); }')
    page.wait_for_timeout(600)
    
    res = page.evaluate('() => { const p = document.querySelector(".panel"); const a = document.querySelector("#app"); return { panelWidth: p ? p.getBoundingClientRect().width : null, panelVis: p ? getComputedStyle(p).visibility : null, appClass: a ? a.className : null }; }')
    print('RESULT AFTER SWITCHING EXPERIMENT:', res)
    browser.close()
