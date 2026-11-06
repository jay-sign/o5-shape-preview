with open(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\App.css", "r", encoding="utf-8") as f:
    lines = f.readlines()

print(f"Total lines in App.css: {len(lines)}")
# Print major section headings (comments with '───' or '════')
for i, line in enumerate(lines):
    if "───" in line or "═══" in line or "/* ──" in line:
        print(f"Line {i+1}: {line.strip()[:80]}")
