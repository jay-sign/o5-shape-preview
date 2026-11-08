with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines):
    if 'ChartsArtifactViewer' in l:
        print(f'{i+1}: {l.strip()}')
        for j in range(i, min(len(lines), i+85)):
            if '25 g fracture' in lines[j] or 'svg' in lines[j] or 'cur' in lines[j]:
                print(f'  {j+1}: {lines[j]}', end='')
        break
