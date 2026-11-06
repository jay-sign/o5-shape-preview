import os

# 1. Update src/main/index.js
main_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\main\index.js"
with open(main_path, "r", encoding="utf-8") as f:
    main_js = f.read()
if "backgroundColor: '#0a0a0b'" in main_js:
    main_js = main_js.replace("backgroundColor: '#0a0a0b'", "backgroundColor: '#121212'")
    with open(main_path, "w", encoding="utf-8", newline="") as f:
        f.write(main_js)
    print("Updated src/main/index.js")

# 2. Update src/renderer/src/main.jsx
main_jsx_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\main.jsx"
with open(main_jsx_path, "r", encoding="utf-8") as f:
    main_jsx = f.read()
main_jsx = main_jsx.replace("backgroundColor: '#09090b'", "backgroundColor: '#121212'")
main_jsx = main_jsx.replace("color: '#f4f4f5'", "color: '#eceae6'")
main_jsx = main_jsx.replace("color: '#a1a1aa'", "color: '#b9b4aa'")
with open(main_jsx_path, "w", encoding="utf-8", newline="") as f:
    f.write(main_jsx)
print("Updated src/renderer/src/main.jsx")

# 3. Update ProjectView.jsx background run banner
pv_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\ProjectView.jsx"
with open(pv_path, "r", encoding="utf-8") as f:
    pv = f.read()
pv = pv.replace("color: '#e0e7ff'", "color: '#eceae6'")
pv = pv.replace("color: '#818cf8'", "color: '#b9b4aa'")
pv = pv.replace("background: 'rgba(99, 102, 241, 0.12)'", "background: 'rgba(255, 255, 255, 0.05)'")
pv = pv.replace("border: '1px solid rgba(99, 102, 241, 0.3)'", "border: '1px solid rgba(255, 255, 255, 0.1)'")
with open(pv_path, "w", encoding="utf-8", newline="") as f:
    f.write(pv)
print("Updated src/renderer/src/components/ProjectView.jsx")

# 4. Update ExplorerViewer.jsx error color
ev_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\ExplorerViewer.jsx"
with open(ev_path, "r", encoding="utf-8") as f:
    ev = f.read()
ev = ev.replace("color: '#ef4444'", "color: 'var(--red, #c4896a)'")
with open(ev_path, "w", encoding="utf-8", newline="") as f:
    f.write(ev)
print("Updated src/renderer/src/components/ExplorerViewer.jsx")
