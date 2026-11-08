with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i in range(1840, 1890):
    print(f'{i+1}: {lines[i]}', end='')
