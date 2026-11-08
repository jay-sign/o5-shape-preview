import os
from playwright.sync_api import sync_playwright

html_path = os.path.abspath(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\scratch\test_reproduce_wrap.html')

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1024, 'height': 500})
    page.goto(f'file:///{html_path}')
    
    rules = page.evaluate('''() => {
        const el = document.querySelector("#pw");
        const matched = [];
        for (const sheet of document.styleSheets) {
            try {
                for (const rule of sheet.cssRules) {
                    if (rule.selectorText) {
                        try {
                            if (el.matches(rule.selectorText)) {
                                matched.push({
                                    selector: rule.selectorText,
                                    css: rule.cssText
                                });
                            }
                        } catch (err) {}
                    }
                }
            } catch (e) {}
        }
        return matched;
    }''')
    import pprint
    pprint.pprint(rules)
    print('Total sheets:', page.evaluate('document.styleSheets.length'))
    print('Sheet hrefs:', page.evaluate('Array.from(document.styleSheets).map(s => s.href)'))
    browser.close()
