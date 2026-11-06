path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\experiment-page.css'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

target = """.o5-v3-app .send.stop {
  background: var(--tx);
  color: #121212;
  opacity: 1;
  cursor: pointer;
}

.o5-v3-app .send.stop:hover {
  background: #fff;
}

.o5-v3-app .send.stop.is-stopping {
  opacity: 0.45;
  cursor: wait;
}

.o5-v3-app .send.stop .ic,
.o5-v3-app .send.stop svg {
  width: 12px;
  height: 12px;
}"""

replacement = """.o5-v3-app .send.stop,
.o5-v3-app .send.is-stop {
  background: var(--tx);
  color: #121212;
  opacity: 1;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
}

.o5-v3-app .send.stop:hover:not(:disabled),
.o5-v3-app .send.is-stop:hover:not(:disabled) {
  background: #fff;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.35);
}

.o5-v3-app .send.stop:active:not(:disabled),
.o5-v3-app .send.is-stop:active:not(:disabled) {
  transform: scale(0.94);
}

.o5-v3-app .send.stop.is-stopping,
.o5-v3-app .send.is-stop.is-stopping {
  opacity: 0.45;
  cursor: wait;
}

.o5-v3-app .send.stop svg,
.o5-v3-app .send.is-stop svg {
  width: 12px;
  height: 12px;
  display: block;
}

.o5-v3-app .send:not(.is-stop):not(.stop) svg {
  width: 16px;
  height: 16px;
  display: block;
}"""

assert target in content, "Target not found in experiment-page.css"
new_content = content.replace(target, replacement)
with open(path, 'w', encoding='utf-8', newline='') as f:
    f.write(new_content)
print("Successfully replaced in experiment-page.css")
