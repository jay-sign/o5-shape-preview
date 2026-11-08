import os
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\scratch\test_reproduce_wrap.html')

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1024, 'height': 500})
    page.goto(f'file:///{html_path}')
    
    style = page.evaluate('''() => {
        const el = document.querySelector("#pw");
        const cs = window.getComputedStyle(el);
        const r = el.getBoundingClientRect();
        return {
            whiteSpace: cs.whiteSpace,
            display: cs.display,
            width: cs.width,
            height: cs.height,
            lineHeight: cs.lineHeight,
            rect: { width: r.width, height: r.height },
            parentDisplay: window.getComputedStyle(el.parentElement).display,
            parentWidth: el.parentElement.getBoundingClientRect().width,
            h1Rect: document.querySelector('#ph').getBoundingClientRect()
        };
    }''')
    import pprint
    pprint.pprint(style)
    page.screenshot(path=r'C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\test_reproduced_fixed.png')
    browser.close()
