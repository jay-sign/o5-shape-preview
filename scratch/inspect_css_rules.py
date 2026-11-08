with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\experiment-page.css', 'r', encoding='utf-8') as f:
    lines = f.readlines()

print("--- Lines 275-290 ---")
for i in range(274, min(len(lines), 290)):
    print(f'{i+1}: {lines[i]}', end='')

print("\n--- Lines 515-535 ---")
for i in range(514, min(len(lines), 535)):
    print(f'{i+1}: {lines[i]}', end='')
