with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for j in range(975, min(len(lines), 1010)):
    print(f'{j+1}: {lines[j]}', end='')
