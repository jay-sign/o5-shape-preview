import os, sys, json, time
from urllib.parse import unquote
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html')
artifact_dir = r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--allow-file-access-from-files'])

    # Test 1: Desktop 1440x920
    page = browser.new_page(viewport={'width': 1440, 'height': 920})

    def handle_route(route):
        url = route.request.url
        if url.startswith('media://'):
            route.fulfill(status=200, body=b'')
        else:
            route.continue_()

    page.route('**/*', handle_route)

    # Inject mock electron IPC before scripts load
    mock_script = """
    window.electron = {
      ipcRenderer: {
        send: (channel, data) => {},
        on: (channel, callback) => {},
        once: (channel, callback) => {},
        removeListener: (channel, callback) => {},
      }
    };
    """
    page.add_init_script(mock_script)

    page.goto(f'file:///{html_path}')
    page.wait_for_timeout(1000)

    # Take screenshot of home/initial screen
    page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_desktop.png'))
    print("Desktop screenshot saved.")

    # Test 2: Laptop 1100x800
    page.set_viewport_size({'width': 1100, 'height': 800})
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_1100.png'))
    print("1100px screenshot saved.")

    # Test 3: Mobile 500x800
    page.set_viewport_size({'width': 500, 'height': 800})
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(artifact_dir, 'v3_verified_500.png'))
    print("500px screenshot saved.")

    browser.close()

print("All tests completed successfully!")
