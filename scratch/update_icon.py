import pathlib

path = pathlib.Path(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\ProjectView.jsx')
raw = path.read_text(encoding='utf-8')

crlf = '\r\n' in raw
sep = '\r\n' if crlf else '\n'

lines = raw.splitlines()

target_idx = None
for i, line in enumerate(lines):
    if 'className="input-project-pill input-context-pill explore-world-pill"' in line:
        target_idx = i
        break

print(f"Found explore-world-pill at line {target_idx + 1}")
assert target_idx is not None

svg_start = target_idx + 4
print(f"Targeting line {svg_start + 1}: {lines[svg_start]}")
assert '<svg' in lines[svg_start]
assert '<polygon' in lines[svg_start + 1]
assert '</svg>' in lines[svg_start + 2]

new_svg_lines = [
    '                <svg className="context-pill-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">',
    '                  <path d="M4.5 4.5l15 6.5-6.3 2.2L11 19.5z" />',
    '                </svg>'
]

lines[svg_start : svg_start + 3] = new_svg_lines

new_content = sep.join(lines) + (sep if raw.endswith(sep) else '')
path.write_text(new_content, encoding='utf-8')
print("Successfully replaced Explore World icon with nav arrow!")
