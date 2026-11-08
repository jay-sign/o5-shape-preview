file_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

target = "  const rawXml = xmlCode || DEFAULT_WORLD_XML"
repl = "  const rawXml = (xmlCode && !xmlCode.includes('\\u0000') && xmlCode.includes('<')) ? xmlCode : DEFAULT_WORLD_XML"
assert target in content, "target not found"
content = content.replace(target, repl, 1)

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Updated rawXml fallback in WorldArtifactViewer!")
