with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines):
    if 'Comparing' in l or 'comparing' in l or 'compareArtifact' in l:
        print(f'{i+1}: {l.strip()}')
        for j in range(max(0, i-4), min(len(lines), i+25)):
            print(f'  {j+1}: {lines[j]}', end='')
