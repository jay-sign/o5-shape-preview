with open(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\App.css", "r", encoding="utf-8") as f:
    lines = f.readlines()

for i in range(4260, 4750):
    if i < len(lines):
        line = lines[i]
        if any(c in line for c in ['#16171c', '#242732', '#0d0e11', '#cbd5e1', '#e2e8f0', '#f1f5f9', '#f8fafc', '#64748b', '#94a3b8']):
            print(f"Line {i+1}: {line.strip()}")
