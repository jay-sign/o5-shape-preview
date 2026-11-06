import pathlib

path = pathlib.Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\App.jsx")
raw = path.read_text(encoding="utf-8")
crlf = "\r\n" in raw
sep = "\r\n" if crlf else "\n"

old_block = '''  const handleBackFromViewer = useCallback(() => {
    setViewMode('project')
    setExplorerProject(null)
    setViewerGlbPath(null)
  }, [])'''

new_block = '''  const handleBackFromViewer = useCallback(() => {
    setViewMode('project')
    setExplorerProject(null)
    setViewerGlbPath(null)
    window.api?.send('stop_explorer', {})
  }, [])'''

norm_old = sep.join(old_block.splitlines())
norm_new = sep.join(new_block.splitlines())

assert norm_old in raw, "Old block not found in App.jsx"
raw = raw.replace(norm_old, norm_new, 1)
path.write_text(raw, encoding="utf-8")
print("Successfully patched App.jsx!")
