with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines):
    if 'className="tn"' in l or "className='tn'" in l or ' tn' in l:
        print(f'ExperimentPage {i+1}: {l.strip()}')
        for j in range(max(0, i-4), min(len(lines), i+5)):
            print(f'  {j+1}: {lines[j]}', end='')

with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\CollapsibleWorkLog.jsx', 'r', encoding='utf-8') as f:
    cw_lines = f.readlines()
for i, l in enumerate(cw_lines):
    if 'className="tn"' in l or "className='tn'" in l or ' tn' in l:
        print(f'CollapsibleWorkLog {i+1}: {l.strip()}')
        for j in range(max(0, i-4), min(len(cw_lines), i+5)):
            print(f'  {j+1}: {cw_lines[j]}', end='')
