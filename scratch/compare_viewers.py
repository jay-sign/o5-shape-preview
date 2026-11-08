import re

v3_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\o5 Shape v3.html'
with open(v3_path, 'r', encoding='utf-8') as f:
    v3 = f.read()

react_av_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx'
with open(react_av_path, 'r', encoding='utf-8') as f:
    av = f.read()

# Extract VW.* handlers from v3
vw_handlers = re.findall(r'VW\.(\w+)\s*=', v3)
print("v3 Viewer Handlers (VW.*):", vw_handlers)

# Extract viewers in React ArtifactViewer
print("\nReact ArtifactViewer exports/components:")
for m in re.findall(r'export (?:function|const) (\w+)', av):
    print(" ", m)
