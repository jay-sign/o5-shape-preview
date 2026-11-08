from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1200, 'height': 800})
    page.goto('http://localhost:5173')
    page.wait_for_timeout(2000)
    page.click('text=Rugged terrain RL')
    page.wait_for_timeout(2000)
    
    print('Buttons after clicking project:', [el.inner_text().strip() for el in page.query_selector_all('button, a, h1, h2, h3, tr, td') if el.inner_text().strip()][:20])
    
    # Check if there is an experiment row or card to click
    for sel in ['tr', '.experiment-item', '.card', 'text=Train', 'text=train']:
        el = page.query_selector(sel)
        if el:
            print(f'Clicking selector {sel}: {el.inner_text()[:40]}')
            try:
                el.click()
                page.wait_for_timeout(2000)
                break
            except Exception as e:
                print('Error clicking:', e)

    pw = page.query_selector('#pw')
    print('#pw present:', pw is not None)
    if pw:
        info = page.evaluate('''(el) => {
            const cs = window.getComputedStyle(el);
            const r = el.getBoundingClientRect();
            const parent = el.parentElement;
            const pr = parent.getBoundingClientRect();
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
                parentChildren: Array.from(parent.children).map(c => {
                    const cr = c.getBoundingClientRect();
                    const ccs = window.getComputedStyle(c);
                    return {
                        tag: c.tagName,
                        id: c.id,
                        className: c.className,
                        text: c.innerText.substring(0, 30),
                        rect: { width: cr.width, height: cr.height, top: cr.top, left: cr.left },
                        whiteSpace: ccs.whiteSpace,
                        display: ccs.display,
                        flex: ccs.flex
                    };
                })
            };
        }''', pw)
        import pprint
        pprint.pprint(info)
    
    page.screenshot(path=r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\project_clicked.png')
    browser.close()
