with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines):
    if 'highlightArtifactInPanel' in l:
        print(f'{i+1}: {l.strip()}')
        for j in range(i, min(len(lines), i+30)):
            print(f'  {j+1}: {lines[j]}', end='')
        break
