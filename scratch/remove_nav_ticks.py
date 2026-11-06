path_jsx = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx'
with open(path_jsx, 'r', encoding='utf-8') as f:
    content_jsx = f.read()

# 1. Remove activeTickIndex state
target_state = "  const [activeTickIndex, setActiveTickIndex] = useState(0)\n"
if target_state not in content_jsx:
    target_state = "  const [activeTickIndex, setActiveTickIndex] = useState(0)\r\n"

assert target_state in content_jsx, "target_state not found"
content_jsx = content_jsx.replace(target_state, "")

# 2. Clean handleScroll
target_scroll = """  // Handle scroll for jump button & ticks
  const handleScroll = useCallback(() => {
    if (!mainRef.current) return
    const el = mainRef.current
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowJump(distFromBottom > 300)

    const messageNodes = el.querySelectorAll('.m')
    if (!messageNodes.length) return
    const mainRect = el.getBoundingClientRect()
    messageNodes.forEach((node, i) => {
      const r = node.getBoundingClientRect()
      if (r.top < mainRect.top + mainRect.height * 0.55 && r.bottom > mainRect.top + mainRect.height * 0.3) {
        setActiveTickIndex(i)
      }
    })
  }, [])"""

replacement_scroll = """  // Handle scroll for jump button
  const handleScroll = useCallback(() => {
    if (!mainRef.current) return
    const el = mainRef.current
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowJump(distFromBottom > 300)
  }, [])"""

target_scroll_crlf = target_scroll.replace("\n", "\r\n")
replacement_scroll_crlf = replacement_scroll.replace("\n", "\r\n")

if target_scroll_crlf in content_jsx:
    content_jsx = content_jsx.replace(target_scroll_crlf, replacement_scroll_crlf)
elif target_scroll in content_jsx:
    content_jsx = content_jsx.replace(target_scroll, replacement_scroll)
else:
    raise AssertionError("target_scroll not found")

# 3. Remove #tk JSX block
target_tk = """          {/* Timeline Jump Ticks */}
          <div id="tk" aria-hidden="true">
            {Array.from({ length: Math.min(8, Math.max(1, steps.length)) }).map((_, i) => (
              <i
                key={i}
                className={i === activeTickIndex ? 'on' : ''}
                onClick={() => {
                  const nodes = mainRef.current?.querySelectorAll('.m')
                  if (nodes && nodes[i]) nodes[i].scrollIntoView({ behavior: 'smooth', block: 'start' })
                }}
              />
            ))}
          </div>"""

target_tk_crlf = target_tk.replace("\n", "\r\n")

if target_tk_crlf in content_jsx:
    content_jsx = content_jsx.replace(target_tk_crlf, "")
elif target_tk in content_jsx:
    content_jsx = content_jsx.replace(target_tk, "")
else:
    raise AssertionError("target_tk not found")

with open(path_jsx, 'w', encoding='utf-8', newline='') as f:
    f.write(content_jsx)
print("Successfully removed timeline jump ticks from ExperimentPage.jsx")


# 4. Remove styles in experiment-page.css
path_css = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\experiment-page.css'
with open(path_css, 'r', encoding='utf-8') as f:
    content_css = f.read()

target_css = """/* Timeline Jump Ticks */
.o5-v3-app #tk {
  position: absolute;
  left: 14px;
  top: 50%;
  transform: translateY(-50%);
  display: flex;
  flex-direction: column;
  gap: 7px;
  z-index: 2;
}

.o5-v3-app #tk i {
  display: block;
  width: 8px;
  height: 2px;
  border-radius: 2px;
  background: #34322e;
  cursor: pointer;
  transition: width 0.2s, background 0.2s;
}

.o5-v3-app #tk i:hover {
  background: #6a665f;
}

.o5-v3-app #tk i.on {
  width: 16px;
  background: var(--soft);
}"""

target_css_crlf = target_css.replace("\n", "\r\n")

if target_css_crlf in content_css:
    content_css = content_css.replace(target_css_crlf, "")
elif target_css in content_css:
    content_css = content_css.replace(target_css, "")
else:
    print("Warning: target_css not matched exactly, checking substring")

with open(path_css, 'w', encoding='utf-8', newline='') as f:
    f.write(content_css)
print("Successfully updated experiment-page.css")
