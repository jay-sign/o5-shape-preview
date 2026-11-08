with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

print("--- Header Section (lines 1930 - 2020) ---")
for i in range(1930, min(len(lines), 2025)):
    if 'header' in lines[i] or 'tools' in lines[i] or 'pw' in lines[i] or 'tp' in lines[i]:
        print(f'{i+1}: {lines[i]}', end='')

print("\n--- World Name Calculation (lines 1130 - 1160) ---")
for i in range(1130, min(len(lines), 1160)):
    print(f'{i+1}: {lines[i]}', end='')
