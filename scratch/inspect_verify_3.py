with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\scratch\verify_all_fixes.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i in range(120, min(200, len(lines))):
    print(f'{i+1}: {lines[i]}', end='')
