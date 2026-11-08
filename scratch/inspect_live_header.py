from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1200, 'height': 800})
    page.goto('http://localhost:5173')
    page.wait_for_timeout(2000)
    
    # Check if rail expand button exists
    rail_btn = page.query_selector('.sidebar-rail-btn, [aria-label="Expand sidebar"]')
    if rail_btn:
        print('Expanding sidebar...')
        rail_btn.click()
        page.wait_for_timeout(1000)
        
    groups = page.query_selector_all('.project-group-header')
    print('Project group headers:', len(groups))
    for g in groups:
        text = g.inner_text().replace('\n', ' ')
        print('  Group:', text)
        if 'Rugged terrain' in text or 'terrain' in text.lower():
            print('  -> Clicking group', text)
            g.click()
            page.wait_for_timeout(1000)
            break
            
    chat_rows = page.query_selector_all('.chat-row')
    print('Chat rows count:', len(chat_rows))
    for cr in chat_rows:
        print('  Chat row:', cr.inner_text().replace('\n', ' '))
    if chat_rows:
        print('  -> Clicking first chat row')
        chat_rows[0].click()
        page.wait_for_timeout(2500)
        
    pw = page.query_selector('#pw')
    print('#pw present:', pw is not None)
    if pw:
        info = page.evaluate('''(el) => {
            const cs = window.getComputedStyle(el);
            const r = el.getBoundingClientRect();
            const p = el.parentElement;
            const pr = p.getBoundingClientRect();
            return {
                text: el.innerText,
                whiteSpace: cs.whiteSpace,
                display: cs.display,
                width: cs.width,
                maxWidth: cs.maxWidth,
                height: cs.height,
                lineHeight: cs.lineHeight,
                rectWidth: r.width,
                rectHeight: r.height,
                parentWidth: pr.width,
                parentHeight: pr.height,
                children: Array.from(p.children).map(c => ({
                    tag: c.tagName,
                    id: c.id,
                    className: c.className,
                    text: c.innerText.substring(0, 30),
                    rect: c.getBoundingClientRect(),
                    whiteSpace: window.getComputedStyle(c).whiteSpace,
                    display: window.getComputedStyle(c).display
                }))
            };
        }''', pw)
        import pprint
        pprint.pprint(info)
        
    page.screenshot(path=r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\live_header_check.png')
    browser.close()
