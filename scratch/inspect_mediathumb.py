with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    text = f.read()

import re
matches = [l for l in text.splitlines() if 'MediaThumb' in l]
for m in matches[:10]:
    print(m)

pos = text.find('function MediaThumb')
if pos != -1:
    print(text[pos:pos+600])
