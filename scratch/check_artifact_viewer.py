with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx', 'r', encoding='utf-8') as f:
    av_code = f.read()

import re

# Find all viewer handlers / renderers in ArtifactViewer.jsx
print("=== ArtifactViewer render functions ===")
render_funcs = re.findall(r'const render\w+\s*=\s*\(|function render\w+\s*\(', av_code)
for rf in render_funcs:
    print(rf)

# Check tabs in ArtifactViewer
print("\n=== Tabs in ArtifactViewer ===")
tabs_matches = re.findall(r'(\b\w*tab\w*\b|\bvtabs\b)', av_code, re.IGNORECASE)
print(set(tabs_matches))

# Check compare mode in ArtifactViewer
print("\n=== Compare in ArtifactViewer ===")
cmp_matches = re.findall(r'(\bcmp\b|\bcompare\b|\bcomparing\b)', av_code, re.IGNORECASE)
print(set(cmp_matches))
