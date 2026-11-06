import os, sys, json
from urllib.parse import unquote
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')
artifact_dir = r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--allow-file-access-from-files'])
    page = browser.new_page(viewport={'width': 1440, 'height': 920})

    def handle_route(route):
        url = route.request.url
        if url.startswith('media://'):
            path_part = url[len('media://local/'):].split('?')[0]
            clean_path = unquote(path_part)
            if clean_path.startswith('/'):
                clean_path = clean_path[1:]
            
            if not os.path.exists(clean_path):
                cand = os.path.join(os.path.dirname(clean_path), 'artifacts', os.path.basename(clean_path))
                if os.path.exists(cand):
                    clean_path = cand
                else:
                    cand_ref = os.path.join(os.path.dirname(clean_path), 'references', os.path.basename(clean_path))
                    if os.path.exists(cand_ref):
                        clean_path = cand_ref

            if os.path.exists(clean_path):
                file_size = os.path.getsize(clean_path)
                content_type = 'image/png' if clean_path.endswith('.png') else 'video/mp4' if clean_path.endswith('.mp4') else 'image/jpeg' if clean_path.endswith('.jpg') else 'application/octet-stream'
                
                headers = route.request.headers
                range_header = headers.get('range')
                with open(clean_path, 'rb') as f:
                    if range_header and range_header.startswith('bytes='):
                        parts = range_header[6:].split('-')
                        start = int(parts[0]) if parts[0] else 0
                        end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
                        length = end - start + 1
                        f.seek(start)
                        body = f.read(length)
                        route.fulfill(
                            status=206,
                            headers={
                                'Content-Type': content_type,
                                'Content-Range': f'bytes {start}-{end}/{file_size}',
                                'Accept-Ranges': 'bytes',
                                'Content-Length': str(length),
                            },
                            body=body
                        )
                    else:
                        route.fulfill(
                            status=200,
                            headers={
                                'Content-Type': content_type,
                                'Accept-Ranges': 'bytes',
                                'Content-Length': str(file_size),
                            },
                            body=f.read()
                        )
                return
            else:
                route.fulfill(status=404)
                return
        route.continue_()

    page.route('**', handle_route)

    mock_chat = {
        'experiment_id': 'exp_20261104_093659_703e96',
        'chat_id': 'exp_20261104_093659_703e96',
        'project_slug': 'train_agent_navigate__ed3b76',
        'slug': 'train_agent_navigate__ed3b76',
        'prompt': 'Train Agent To Navigate',
        'status': 'complete',
        'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96',
        'files': ['hillside_town.jpg'],
        'artifacts': [
            'scene.blend',
            'replay.html',
            'rerun_rollout.mp4',
            'stability_comparison.png',
            'terrain_navigation.mp4',
            'terrain_navigation_frames.png',
            'telemetry.csv',
            'best_policy.pt'
        ],
        'artifacts_list': [
            {
                'name': 'scene.blend',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\scene.blend',
                'size': 124000,
                'ext': '.blend'
            },
            {
                'name': 'replay.html',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\replay.html',
                'size': 54000,
                'ext': '.html'
            },
            {
                'name': 'rerun_rollout.mp4',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\rerun_rollout.mp4',
                'size': 1073561,
                'ext': '.mp4'
            },
            {
                'name': 'stability_comparison.png',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\stability_comparison.png',
                'size': 82100,
                'ext': '.png'
            },
            {
                'name': 'terrain_navigation.mp4',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\terrain_navigation.mp4',
                'size': 1520000,
                'ext': '.mp4'
            },
            {
                'name': 'terrain_navigation_frames.png',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\terrain_navigation_frames.png',
                'size': 240000,
                'ext': '.png'
            },
            {
                'name': 'telemetry.csv',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\telemetry.csv',
                'size': 15000,
                'ext': '.csv'
            },
            {
                'name': 'best_policy.pt',
                'path': r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects\train_agent_navigate__ed3b76\experiments\exp_20261104_093659_703e96\artifacts\best_policy.pt',
                'size': 420000,
                'ext': '.pt'
            }
        ],
        'log': [
            {'name': 'list_directory', 'tool': 'list_directory', 'status': 'completed', 'duration': 0.05, 'path': 'world.xml'},
            {'name': 'read_file_chunk', 'tool': 'read_file_chunk', 'status': 'completed', 'duration': 0.04, 'path': 'world.xml'},
            {'name': 'deliberate', 'tool': 'deliberate', 'status': 'completed', 'duration': 1.2, 'detail': 'Deep Deliberation on terrain locomotion parameters'}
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

    page.on('console', lambda msg: print('BROWSER CONSOLE:', msg.text))
    page.on('pageerror', lambda err: print('BROWSER PAGEERROR:', err))
    page.on('requestfailed', lambda req: print('BROWSER REQUEST FAILED:', req.url, req.failure))
    page.goto(f'file:///{html_path}')
    page.wait_for_timeout(2500)

    # Inspect scroll properties
    scroll_info = page.evaluate('''() => {
        const main = document.querySelector("#main");
        const app = document.querySelector("#app");
        const chat = document.querySelector("#chat");
        return {
            mainHeight: main ? main.offsetHeight : null,
            mainScrollH: main ? main.scrollHeight : null,
            mainScrollTop: main ? main.scrollTop : null,
            mainOverflowY: main ? getComputedStyle(main).overflowY : null,
            mainScrollbarWidth: main ? getComputedStyle(main).scrollbarWidth : null,
            mainScrollbarColor: main ? getComputedStyle(main).scrollbarColor : null,
            chatHeight: chat ? chat.offsetHeight : null
        };
    }''')
    print("SCROLL INFO:", json.dumps(scroll_info, indent=2))

    # Take screenshot of the complete layout showing scrollbar
    screenshot_path = os.path.join(artifact_dir, 'v2_verified_scrollbar_overview.png')
    page.screenshot(path=screenshot_path)
    print(f"Scrollbar screenshot saved to: {screenshot_path}")

    panel_el = page.query_selector('.panel')
    if panel_el:
        panel_path = os.path.join(artifact_dir, 'v2_verified_panel_thumbnails_final.png')
        panel_el.screenshot(path=panel_path)
        print(f"Final panel screenshot saved to: {panel_path}")

    browser.close()
