from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1400, 'height': 900})
    page.goto('http://localhost:5173')
    page.wait_for_timeout(2000)
    
    # Check if there are projects in sidebar
    projects = page.eval_on_selector_all('.project-group-name', 'els => els.map(e => e.innerText)')
    print('Projects in sidebar:', projects)
    
    # If sidebar is collapsed, expand it
    sidebar_is_collapsed = page.eval_on_selector('.sidebar', 'e => e.classList.contains("is-collapsed")')
    print('Sidebar is collapsed initially:', sidebar_is_collapsed)
    if sidebar_is_collapsed:
        page.eval_on_selector('.sidebar-rail-btn', 'e => e.click()')
        page.wait_for_timeout(500)
        
    # Expand first project if needed
    page.eval_on_selector('.project-group-header', 'e => e && e.click()')
    page.wait_for_timeout(500)
    
    chat_rows = page.eval_on_selector_all('.chat-row', 'els => els.map(e => e.innerText)')
    print('Chat rows in sidebar:', chat_rows)
    
    if chat_rows:
        print('Clicking first chat row...')
        page.eval_on_selector('.chat-row', 'e => e.click()')
        page.wait_for_timeout(1000)
        
        # Check panel state
        panel_state = page.evaluate('''() => {
            const p = document.querySelector(".panel");
            const app = document.querySelector("#app");
            const tp = document.querySelector("#tp");
            return {
                panelFound: !!p,
                panelWidth: p ? p.getBoundingClientRect().width : null,
                panelVis: p ? getComputedStyle(p).visibility : null,
                appClasses: app ? app.className : null,
                tpClasses: tp ? tp.className : null
            };
        }''')
        print('Panel state after clicking experiment:', panel_state)
        
    browser.close()
