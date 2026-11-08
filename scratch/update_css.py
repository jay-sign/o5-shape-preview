import re

css_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\experiment-page.css'
with open(css_path, 'r', encoding='utf-8') as f:
    css = f.read()

# 1. Add .f.hl animation and @keyframes flash
target = '.f:hover{background:var(--pan)}'
replacement = '.f:hover{background:var(--pan)}.f.hl{animation:flash 1.6s}@keyframes flash{0%{background:rgba(236,232,225,.15)}100%{background:transparent}}'

if target in css and '@keyframes flash' not in css:
    css = css.replace(target, replacement, 1)
    with open(css_path, 'w', encoding='utf-8') as f:
        f.write(css)
    print("Updated experiment-page.css with .f.hl and @keyframes flash")
else:
    print("experiment-page.css already updated or target not found")
