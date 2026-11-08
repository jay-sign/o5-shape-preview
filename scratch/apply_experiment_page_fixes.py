import re

file_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. world.xml in getArtifactInfo
target_info = "export function getArtifactInfo(name = '') {\n  const ext = String(name || '').split('.').pop()?.toLowerCase() || ''\n\n  // Visual / Media"
repl_info = """export function getArtifactInfo(name = '') {
  const ext = String(name || '').split('.').pop()?.toLowerCase() || ''

  // MuJoCo World Stage Deliverable
  if (name === 'world.xml' || (ext === 'xml' && name.includes('world'))) {
    return {
      category: 'media',
      type: 'world',
      label: 'World Stage',
      extLabel: 'XML',
      color: '#9db89f',
      accentBg: 'rgba(157, 184, 159, 0.12)',
      borderAccent: 'rgba(157, 184, 159, 0.28)',
      isVisual: true,
    }
  }

  // Visual / Media"""

assert target_info in content, "target_info not found"
content = content.replace(target_info, repl_info, 1)

# 2. world.xml thumbnail in MediaThumb
target_thumb = "  if (info.type === '3d') {"
repl_thumb = """  if (info.type === 'world') {
    return (
      <div style={{ width: '100%', height: '100%', background: '#0e0e0e', display: 'grid', placeItems: 'center' }}>
        <svg viewBox="0 0 76 48" style={{ width: '100%', height: '100%', display: 'block' }} aria-hidden="true">
          <g stroke="#4b4943" strokeWidth="1.2" fill="none">
            <line x1="16" y1="36" x2="60" y2="36" />
            <line x1="26" y1="36" x2="26" y2="16" />
            <line x1="50" y1="36" x2="50" y2="16" />
            <line x1="26" y1="16" x2="50" y2="16" />
            <line x1="26" y1="26" x2="50" y2="26" />
          </g>
          <g stroke="#9db89f" strokeWidth="1.4" fill="none">
            <rect x="23" y="14" width="30" height="2" />
          </g>
        </svg>
      </div>
    )
  }

  if (info.type === '3d') {"""

assert target_thumb in content, "target_thumb not found"
content = content.replace(target_thumb, repl_thumb, 1)

# 3. worldName calculation: strictly 'No world yet' when !hasWorld
target_wn = """  const worldName =
    project?.world_name ||
    project?.name ||
    (projectName && projectName !== 'Project' ? projectName : null) ||
    (hasWorld
      ? (project?.blend_path || blendPath ? '3D Simulation World' : (projectName || 'Simulation World'))
      : 'No world yet')"""

repl_wn = """  const worldName = hasWorld
    ? (project?.world_name ||
       (project?.blend_path || blendPath ? '3D Simulation World' : (projectName && projectName !== 'Project' ? projectName : (project?.name || 'Simulation World'))))
    : 'No world yet'"""

assert target_wn in content, "target_wn not found"
content = content.replace(target_wn, repl_wn, 1)

# 4. highlightArtifactInPanel state and definition
target_hl = """  const isNarrowScreen = () => typeof window !== 'undefined' && window.innerWidth <= 700

  const highlightArtifactInPanel = (artifact) => {
    setArtifactsOpen(true)
    try {
      localStorage.setItem('o5_panel_open', 'true')
    } catch {}
    if (isNarrowScreen()) {
      setIsMobilePanelOpen(true)
    }
    setSelectedArtifact(artifact)
    setPanelMode('wide')
  }"""

repl_hl = """  const isNarrowScreen = () => typeof window !== 'undefined' && window.innerWidth <= 700

  const [highlightedArtifactName, setHighlightedArtifactName] = useState(null)

  const highlightArtifactInPanel = (artifact, mode = 'view') => {
    setArtifactsOpen(true)
    try {
      localStorage.setItem('o5_panel_open', 'true')
    } catch {}
    if (isNarrowScreen()) {
      setIsMobilePanelOpen(true)
    }

    const artName = typeof artifact === 'string' ? artifact : artifact?.name || ''

    if (mode === 'list') {
      setSelectedArtifact(null)
      setPanelMode('normal')
      setHighlightedArtifactName(artName)

      setTimeout(() => {
        try {
          const el = document.querySelector(`.pl [data-id="${CSS.escape(artName)}"]`)
          if (el) {
            el.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
          }
        } catch (_) {}
      }, 50)

      setTimeout(() => {
        setHighlightedArtifactName((curr) => (curr === artName ? null : curr))
      }, 1600)
    } else {
      setSelectedArtifact(artifact)
      setPanelMode('wide')
    }
  }"""

assert target_hl in content, "target_hl not found"
content = content.replace(target_hl, repl_hl, 1)

# 5. Header #tp button label removed
target_tp = """              <button
                type="button"
                className="gb"
                id="tp"
                onClick={() => {
                  if (isNarrowScreen()) {
                    setIsMobilePanelOpen((prev) => !prev)
                  } else {
                    setArtifactsOpen((prev) => {
                      const next = !prev
                      try {
                        localStorage.setItem('o5_panel_open', String(next))
                      } catch {}
                      if (!next) {
                        setSelectedArtifact(null)
                        setPanelMode('normal')
                      }
                      return next
                    })
                  }
                }}
                aria-label="Toggle artifacts panel"
                title={artifactsOpen ? 'Hide artifacts panel' : 'Show artifacts panel'}
              >
                <Icon name="panel" />
                <span className="lb">Artifacts</span>
              </button>"""

repl_tp = """              <button
                type="button"
                className="gb"
                id="tp"
                onClick={() => {
                  if (isNarrowScreen()) {
                    setIsMobilePanelOpen((prev) => !prev)
                  } else {
                    setArtifactsOpen((prev) => {
                      const next = !prev
                      try {
                        localStorage.setItem('o5_panel_open', String(next))
                      } catch {}
                      if (!next) {
                        setSelectedArtifact(null)
                        setPanelMode('normal')
                      }
                      return next
                    })
                  }
                }}
                aria-label="Toggle artifacts"
                title={artifactsOpen ? 'Hide artifacts' : 'Show artifacts'}
              >
                <Icon name="panel" />
              </button>"""

assert target_tp in content, "target_tp not found"
content = content.replace(target_tp, repl_tp, 1)

# 6. Global keyboard shortcuts hook right after handleKeyDown
target_kb = """  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      if (hasInput) {
        handleSend()
      }
    }
  }"""

repl_kb = """  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      if (hasInput) {
        handleSend()
      }
    }
  }

  // Global keyboard shortcuts matching v3 lines 1019-1025
  useEffect(() => {
    const handleGlobalKeyDown = (e) => {
      const tag = e.target?.tagName
      if (e.key === 'Escape') {
        setIsComputeMenuOpen(false)
        if (selectedArtifact) {
          setSelectedArtifact(null)
          setPanelMode('normal')
          if (isNarrowScreen()) setIsMobilePanelOpen(false)
        }
        return
      }
      if (tag === 'TEXTAREA' || tag === 'INPUT') return

      if (e.key === '/') {
        e.preventDefault()
        inputRef.current?.focus()
        return
      }

      if (activeQuestion && !answeredQuestions[activeQuestion.id] && /^[1-9]$/.test(e.key)) {
        const idx = parseInt(e.key, 10) - 1
        const opts = activeQuestion.options || []
        if (opts[idx]) {
          e.preventDefault()
          const optText = typeof opts[idx] === 'string' ? opts[idx] : opts[idx].title || opts[idx].text || opts[idx].t
          handleAnswerQuestion(activeQuestion.id, activeQuestion.text, optText)
        }
        return
      }
    }
    window.addEventListener('keydown', handleGlobalKeyDown)
    return () => window.removeEventListener('keydown', handleGlobalKeyDown)
  }, [selectedArtifact, activeQuestion, answeredQuestions, handleAnswerQuestion])"""

assert target_kb in content, "target_kb not found"
content = content.replace(target_kb, repl_kb, 1)

# 7. Code tn translation in stream and in #now
target_tn1 = """<code className="tn">{s.tool}</code>"""
repl_tn1 = """<code className="tn">{STEP_TOOL_NAMES[s.tool] || (s.tool ? s.tool.replace(':', '_') : '')}</code>"""
assert target_tn1 in content, "target_tn1 not found"
content = content.replace(target_tn1, repl_tn1, 1)

target_tn2 = """<code className="tn">{activeStep.tool}</code>"""
repl_tn2 = """<code className="tn">{STEP_TOOL_NAMES[activeStep.tool] || (activeStep.tool ? activeStep.tool.replace(':', '_') : '')}</code>"""
assert target_tn2 in content, "target_tn2 not found"
content = content.replace(target_tn2, repl_tn2, 1)

# 8. Active step timer relative seconds
target_timer = """<time>{formatDigitalTimer(elapsedSeconds)}</time>"""
repl_timer = """<time>{Math.max(1, elapsedSeconds)}s</time>"""
assert target_timer in content, "target_timer not found"
content = content.replace(target_timer, repl_timer, 1)

# 9. Figcaption b title click calls highlightArtifactInPanel with 'list'
target_fig_b = """<b onClick={() => highlightArtifactInPanel(art)} title="View in artifacts panel">"""
repl_fig_b = """<b onClick={() => highlightArtifactInPanel(art, 'list')} title="Highlight in artifacts list">"""
assert target_fig_b in content, "target_fig_b not found"
content = content.replace(target_fig_b, repl_fig_b, 1)

# 10. Attachment chips click calls highlightArtifactInPanel with 'view'
content = content.replace(
    'className="ac"\n                                onClick={() => highlightArtifactInPanel(art)}',
    'className="ac"\n                                onClick={() => highlightArtifactInPanel(art, \'view\')}'
)

# 11. Dock .dk class adds .cpx
target_dk = """            <div className="dk">"""
repl_dk = """            <div className={`dk ${isComputeMenuOpen ? 'cpx' : ''}`}>"""
assert target_dk in content, "target_dk not found"
content = content.replace(target_dk, repl_dk, 1)

# 12. Artifact list buttons data-id and .hl
content = content.replace(
    'className={`f ${isFresh ? \'fresh\' : \'\'}`}',
    'data-id={art.name}\n                              className={`f ${isFresh ? \'fresh\' : \'\'} ${highlightedArtifactName === art.name ? \'hl\' : \'\'}`}'
)
content = content.replace(
    'className={`f fr ${isFresh ? \'fresh\' : \'\'}`}',
    'data-id={art.name}\n                              className={`f fr ${isFresh ? \'fresh\' : \'\'} ${highlightedArtifactName === art.name ? \'hl\' : \'\'}`}'
)

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Successfully applied ExperimentPage.jsx fixes!")
