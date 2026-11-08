file_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

target = """  if (activeTab === 1) {
    const lines = rawXml.split('\\n')
    return (
      <div className="code">
        {lines.map((line, i) => (
          <div className="ln" key={i}>
            <span>{i + 1}</span>
            <code>{highlightLine(line, 'html')}</code>
          </div>
        ))}
      </div>
    )
  }"""

repl = """  if (activeTab === 1) {
    const lines = rawXml.split('\\n')
    return (
      <div className="code">
        {lines.map((line, i) => (
          <div className="ln" key={i}>
            <span>{i + 1}</span>
            <code dangerouslySetInnerHTML={{ __html: highlightLine(line, 'html') || '&nbsp;' }} />
          </div>
        ))}
      </div>
    )
  }"""

assert target in content, "target not found"
content = content.replace(target, repl, 1)

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Updated WorldArtifactViewer code highlighting to dangerouslySetInnerHTML!")
