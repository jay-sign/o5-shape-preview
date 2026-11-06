import re

app_css_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\App.css"
with open(app_css_path, "r", encoding="utf-8") as f:
    css = f.read()

# 1. Update :root variables at lines 16-30
old_root = """:root {
  --bg:            #09090b;
  --bg-secondary:  #121215;
  --bg-tertiary:   #1b1b1f;
  --bg-hover:      #242429;
  --border:        #2b2b30;
  --text:          #f4f4f6;
  --text-secondary:#a1a1aa;
  --text-muted:    #71717a;
  --green:         #22c55e;
  --red:           #ef4444;
  --radius:        12px;
  --font:          'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --mono:          'SF Mono', 'Cascadia Code', 'Consolas', 'Liberation Mono', monospace;
}"""

new_root = """:root {
  --bg:            #121212;
  --bg-secondary:  #181817;
  --bg-tertiary:   #232220;
  --bg-hover:      #2a2926;
  --border:        #292826;
  --border-subtle: #1f1e1c;
  --text:          #eceae6;
  --text-secondary:#b9b4aa;
  --text-muted:    #848076;
  --green:         #9db89f;
  --red:           #c4896a;
  --radius:        12px;
  --font:          'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --mono:          'SF Mono', 'Cascadia Code', 'Consolas', 'Liberation Mono', monospace;
}"""

# Check CRLF vs LF
if old_root.replace("\n", "\r\n") in css:
    css = css.replace(old_root.replace("\n", "\r\n"), new_root.replace("\n", "\r\n"))
    print("Replaced :root with CRLF")
elif old_root in css:
    css = css.replace(old_root, new_root)
    print("Replaced :root with LF")
else:
    print("Warning: old_root not matched directly, checking normalized")

# 2. Update scrollbar thumb:
css = css.replace("background: #2b2b30;", "background: #292826;")

# 3. Update starter-popover and media
css = css.replace(".starter-hover-popover {\n  position: absolute;\n  bottom: calc(100% + 10px);\n  left: 50%;\n  transform: translateX(-50%) translateY(4px);\n  width: 290px;\n  background: #141416;",
                  ".starter-hover-popover {\n  position: absolute;\n  bottom: calc(100% + 10px);\n  left: 50%;\n  transform: translateX(-50%) translateY(4px);\n  width: 290px;\n  background: #1e1d1b;")
css = css.replace(".starter-hover-popover {\r\n  position: absolute;\r\n  bottom: calc(100% + 10px);\r\n  left: 50%;\r\n  transform: translateX(-50%) translateY(4px);\r\n  width: 290px;\r\n  background: #141416;",
                  ".starter-hover-popover {\r\n  position: absolute;\r\n  bottom: calc(100% + 10px);\r\n  left: 50%;\r\n  transform: translateX(-50%) translateY(4px);\r\n  width: 290px;\r\n  background: #1e1d1b;")

css = css.replace(".starter-popover-media {\n  width: 100%;\n  height: 135px;\n  overflow: hidden;\n  background: #09090b;\n}",
                  ".starter-popover-media {\n  width: 100%;\n  height: 135px;\n  overflow: hidden;\n  background: #121212;\n}")
css = css.replace(".starter-popover-media {\r\n  width: 100%;\r\n  height: 135px;\r\n  overflow: hidden;\r\n  background: #09090b;\r\n}",
                  ".starter-popover-media {\r\n  width: 100%;\r\n  height: 135px;\r\n  overflow: hidden;\r\n  background: #121212;\r\n}")

css = css.replace("color: #e4e4e7;", "color: #eceae6;")
css = css.replace("color: #9aa0a6;", "color: #b9b4aa;")
css = css.replace("color: #f4f4f5;", "color: #eceae6;")
css = css.replace("color: var(--text, #f4f4f5);", "color: var(--text, #eceae6);")
css = css.replace("color: var(--text, #f4f4f6);", "color: var(--text, #eceae6);")
css = css.replace("color: var(--text-secondary, #a1a1aa);", "color: var(--text-secondary, #b9b4aa);")
css = css.replace("color: var(--text-muted, #71717a);", "color: var(--text-muted, #848076);")

# 4. Update prompt input and action buttons
css = css.replace("scrollbar-color: #3f3f46 transparent;", "scrollbar-color: #292826 transparent;")
css = css.replace("background: #3f3f46;", "background: #292826;")
css = css.replace("background: #71717a;", "background: #3d3b36;")
css = css.replace("color: #71717a;", "color: #848076;")
css = css.replace("color: #e3e3e3;", "color: #eceae6;")

# Send button has-text:
css = css.replace("background: #e3e3e3;\n  color: #121214;", "background: #eceae6;\n  color: #121212;")
css = css.replace("background: #e3e3e3;\r\n  color: #121214;", "background: #eceae6;\r\n  color: #121212;")

# Attachment thumb wrap backgrounds
css = css.replace("background: var(--bg-secondary, #18181b);", "background: var(--bg-secondary, #181817);")
css = css.replace("background: #1e1e23;", "background: #232220;")
css = css.replace("background: #232328;", "background: #292826;")
css = css.replace("background: #35353d;", "background: #3a3834;")
css = css.replace("background: #0d0d10;", "background: #181817;")

# 5. Project dropdown menu
css = css.replace(".project-dropdown-menu {\n  position: absolute;\n  top: calc(100% + 4px);\n  left: 0;\n  z-index: 120;\n  min-width: 220px;\n  max-width: 320px;\n  background: #151518;",
                  ".project-dropdown-menu {\n  position: absolute;\n  top: calc(100% + 4px);\n  left: 0;\n  z-index: 120;\n  min-width: 220px;\n  max-width: 320px;\n  background: #1e1d1b;")
css = css.replace(".project-dropdown-menu {\r\n  position: absolute;\r\n  top: calc(100% + 4px);\r\n  left: 0;\r\n  z-index: 120;\r\n  min-width: 220px;\r\n  max-width: 320px;\r\n  background: #151518;",
                  ".project-dropdown-menu {\r\n  position: absolute;\r\n  top: calc(100% + 4px);\r\n  left: 0;\r\n  z-index: 120;\r\n  min-width: 220px;\r\n  max-width: 320px;\r\n  background: #1e1d1b;")

# 6. Explorer viewer container
css = css.replace(".explorer-viewer-container {\n  position: relative;\n  width: 100vw;\n  height: 100vh;\n  background: #09090b;",
                  ".explorer-viewer-container {\n  position: relative;\n  width: 100vw;\n  height: 100vh;\n  background: #121212;")
css = css.replace(".explorer-viewer-container {\r\n  position: relative;\r\n  width: 100vw;\r\n  height: 100vh;\r\n  background: #09090b;",
                  ".explorer-viewer-container {\r\n  position: relative;\r\n  width: 100vw;\r\n  height: 100vh;\r\n  background: #121212;")

# 7. Chat bottom dock
css = css.replace("rgba(9, 9, 11, 0.75) 25%, #09090b 100%);", "rgba(18, 18, 18, 0.75) 25%, #121212 100%);")
css = css.replace(".chat-dock-send-btn {\n  width: 32px;\n  height: 32px;\n  border-radius: 50%;\n  background: #ffffff;\n  color: #09090b;",
                  ".chat-dock-send-btn {\n  width: 32px;\n  height: 32px;\n  border-radius: 50%;\n  background: #eceae6;\n  color: #121212;")
css = css.replace(".chat-dock-send-btn {\r\n  width: 32px;\r\n  height: 32px;\r\n  border-radius: 50%;\r\n  background: #eceae6;\r\n  color: #121212;",
                  ".chat-dock-send-btn {\r\n  width: 32px;\r\n  height: 32px;\r\n  border-radius: 50%;\r\n  background: #eceae6;\r\n  color: #121212;")
css = css.replace("color: #09090b;", "color: #121212;")

# Remaining #09090b occurrences
css = css.replace("background: #09090b;", "background: #121212;")

# 8. Editorial System --o5-
old_o5 = """  --o5-bg: #111215;
  --o5-pan: #16171c;
  --o5-pan2: #1b1d24;
  --o5-line: #242732;
  --o5-hair: #1c1e25;
  --o5-tx: #e2e8f0;
  --o5-mut: #7f8696;
  --o5-soft: #b4bac8;
  --o5-user-bg: #181920;
  --o5-user-border: #262934;
  --o5-user-border-hover: #353948;
  --o5-user-text: #f1f5f9;
  --o5-ok: #86b592;
  --o5-bad: #c4896a;
  --o5-run: #cfa66a;"""

new_o5 = """  --o5-bg: #121212;
  --o5-pan: #181817;
  --o5-pan2: #1e1d1b;
  --o5-line: #292826;
  --o5-hair: #1f1e1c;
  --o5-tx: #eceae6;
  --o5-mut: #98948b;
  --o5-soft: #b9b4aa;
  --o5-user-bg: #232220;
  --o5-user-border: #34322e;
  --o5-user-border-hover: #45433e;
  --o5-user-text: #eceae6;
  --o5-ok: #9db89f;
  --o5-bad: #c4896a;
  --o5-run: #cfa66a;"""

if old_o5.replace("\n", "\r\n") in css:
    css = css.replace(old_o5.replace("\n", "\r\n"), new_o5.replace("\n", "\r\n"))
    print("Replaced --o5- variables with CRLF")
elif old_o5 in css:
    css = css.replace(old_o5, new_o5)
    print("Replaced --o5- variables with LF")

# Media containers and figures in editorial system
css = css.replace("background: #0d0e11;", "background: #181817;")
css = css.replace("box-shadow: 0 0 0 1px #1d1f26;", "box-shadow: 0 0 0 1px #292826;")
css = css.replace("background: var(--pan, #16171c);", "background: var(--pan, #181817);")
css = css.replace("border: 1px solid var(--line, #242732);", "border: 1px solid var(--line, #292826);")
css = css.replace("background: #16171c;\n  color: #e2e8f0;", "background: #232220;\n  color: #eceae6;")
css = css.replace("background: #16171c;\r\n  color: #e2e8f0;", "background: #232220;\r\n  color: #eceae6;")
css = css.replace("background: #16171c;", "background: #181817;")

with open(app_css_path, "w", encoding="utf-8", newline="") as f:
    f.write(css)

print("Successfully written updated App.css")
