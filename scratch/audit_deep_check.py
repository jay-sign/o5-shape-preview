import os
import re

v3_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\o5 Shape v3.html'
react_page_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx'
react_av_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx'
react_css_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\experiment-page.css'

with open(v3_path, 'r', encoding='utf-8') as f:
    v3_html = f.read()

with open(react_page_path, 'r', encoding='utf-8') as f:
    react_page = f.read()

with open(react_av_path, 'r', encoding='utf-8') as f:
    react_av = f.read()

with open(react_css_path, 'r', encoding='utf-8') as f:
    react_css = f.read()

print("--- AUDIT REPORT CHECKS ---")

# 1. Header checks
print("1. Header Checks:")
print("  - v3 header tp button has lb?:", '<button class="gb" id="tp"' in v3_html and '<span class="lb">' in v3_html[v3_html.find('id="tp"'):v3_html.find('id="tp"')+100])
print("  - react header tp button has lb?:", 'id="tp"' in react_page and 'className="lb">Artifacts</span>' in react_page)

# 2. In-stream skeleton figures
print("2. In-stream skeleton figures:")
print("  - v3 phFig defined:", 'function phFig(' in v3_html)
print("  - react phFig / skeleton figure rendering in stream:", 'skel' in react_page)

# 3. Technical name mapping (TN)
print("3. Technical name mapping:")
print("  - v3 TN definition:", 'const TN={' in v3_html)
print("  - react TN applied to <code className=\"tn\">:", 'TN[' in react_page or 'STEP_TOOL_NAMES' in react_page)

# 4. Timer formatting in step vs dock
print("4. Timer formatting:")
print("  - v3 active step timer format: relative seconds (e.g. 14s, 2s)")
print("  - react active step timer format: digital format (formatDigitalTimer):", '<time>{formatDigitalTimer(elapsedSeconds)}</time>' in react_page)

# 5. hl() vs highlightArtifactInPanel()
print("5. Figure click highlight:")
print("  - v3 figcaption b click calls hl(fid) (scroll into view + flash .hl in list, doesn't force wide viewer):", 'f.querySelector(\'figcaption b\').onclick=()=>hl(fid)' in v3_html)
print("  - react figcaption b click opens full detail viewer:", 'onClick={() => highlightArtifactInPanel(art)}' in react_page)

# 6. World Viewer (VW.world)
print("6. World Viewer (VW.world):")
print("  - v3 VW.world defined with Preview/Source tabs and stats row:", 'VW.world=' in v3_html)
print("  - react ArtifactViewer has dedicated World viewer with tabs:", 'kind === \'world\'' in react_av)

# 7. Compare menu (.cm)
print("7. Compare menu (.cm):")
print("  - v3 .cm dropdown menu for candidate selection:", '.cm{' in v3_html and 'openCm(' in v3_html)
print("  - react ArtifactViewer compare candidate dropdown:", 'openCm' in react_av or 'Compare with' in react_av)

# 8. Synced chart-video cursor
print("8. Synced chart-video cursor:")
print("  - v3 synced cursor querySelectorAll('svg .cur'):", 'svg .cur' in v3_html)
print("  - react charts cursor synced with video scrub:", 'cur' in react_av)

# 9. Keyboard shortcuts
print("9. Keyboard shortcuts:")
print("  - v3 keyboard shortcuts: / for focus, Escape, 1-9 for ask, space for video, ,/. for steps, arrows for slides/files")
print("  - react keyboard shortcuts:", 'keydown' in react_page or 'handleKeyDown' in react_page)
