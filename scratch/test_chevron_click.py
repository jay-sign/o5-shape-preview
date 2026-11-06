from playwright.sync_api import sync_playwright
import json, os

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
        'artifacts': [{'name': 'telemetry.csv', 'kind': 'csv', 'size': '1 KB'}]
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
                console.log('getChat called with:', slug, id);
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
                console.log('send called with:', ch, data);
            }}
        }};
    ''')
    
    page.on('console', lambda msg: print('PAGE LOG:', msg.text))
    
    page.goto(f'file:///{html_path}')
    page.wait_for_timeout(1000)
    
    chevron = page.query_selector('.project-group-chevron')
    if chevron:
        chevron.click()
        page.wait_for_timeout(300)
        
    chat_rows = page.query_selector_all('.chat-row')
    if len(chat_rows) >= 2:
        print('Clicking second chat row...')
        chat_rows[1].click()
        page.wait_for_timeout(300)
        
        main_html = page.eval_on_selector('main', 'e => e.innerHTML')
        print('Main HTML after 300ms:\n', main_html[:500])
        
        page.wait_for_timeout(1000)
        main_html2 = page.eval_on_selector('main', 'e => e.innerHTML')
        print('Main HTML after 1300ms:\n', main_html2[:500])
        
    browser.close()
