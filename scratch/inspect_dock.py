with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx', 'r', encoding='utf-8') as f:
    text = f.read()

import re
dock_match = re.search(r'<div className="dock">.*?</section>', text, re.DOTALL)
if dock_match:
    print(dock_match.group(0)[:2500])
else:
    print('dock not found')
