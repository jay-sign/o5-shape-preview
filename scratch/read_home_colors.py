with open(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\App.css", "r", encoding="utf-8") as f:
    lines = f.readlines()

for i in range(600, 1350):
    if i < len(lines):
        line = lines[i]
        if ("#" in line or "var(" in line) and any(w in line for w in ["background", "color", "border", "fill", "stroke", "box-shadow"]):
            print(f"Line {i+1}: {line.strip()}")
