from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1200, 'height': 800})
    page.goto('http://localhost:5173')
    page.wait_for_timeout(2000)
    
    # Click the first project card if present
    project_card = page.query_selector('.project-card, [role="button"]')
    if project_card:
        project_card.click()
        page.wait_for_timeout(1500)
        
    # Check experiment card or header
    exp_card = page.query_selector('.experiment-card')
    if exp_card:
        exp_card.click()
        page.wait_for_timeout(1500)
        
    pw = page.query_selector('#pw')
    ph = page.query_selector('#ph')
    path = page.query_selector('.path')
    hdr = page.query_selector('header')
    
    print('Header exists:', hdr is not None)
    print('Path exists:', path is not None)
    print('#pw exists:', pw is not None)
    
    if pw:
        pw_info = page.evaluate('''(el) => {
            const cs = window.getComputedStyle(el);
            const parent = el.parentElement;
            const parentCs = window.getComputedStyle(parent);
            return {
                text: el.innerText,
                whiteSpace: cs.whiteSpace,
                overflowWrap: cs.overflowWrap,
                wordBreak: cs.wordBreak,
                display: cs.display,
                width: cs.width,
                maxWidth: cs.maxWidth,
                flex: cs.flex,
                height: cs.height,
                parentDisplay: parentCs.display,
                parentFlexWrap: parentCs.flexWrap,
                parentWidth: parentCs.width,
                parentChildren: Array.from(parent.children).map(c => ({
                    tag: c.tagName,
                    id: c.id,
                    className: c.className,
                    text: c.innerText.substring(0, 30),
                    width: window.getComputedStyle(c).width,
                    whiteSpace: window.getComputedStyle(c).whiteSpace
                }))
            };
        }''', pw)
        print('#pw info:', pw_info)
        
    page.screenshot(path=r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\header_debug_screenshot.png')
    browser.close()
