# 1. Update src/renderer/src/components/o5/ExperimentPage.jsx
exp_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ExperimentPage.jsx"
with open(exp_path, "r", encoding="utf-8") as f:
    exp = f.read()

# Replace formatSeconds definition
old_fn = """function formatSeconds(totalSeconds) {
  const s = Math.max(0, Math.floor(totalSeconds || 0))
  const mins = String(Math.floor(s / 60)).padStart(2, '0')
  const secs = String(Math.floor(s % 60)).padStart(2, '0')
  return `${mins}:${secs}`
}"""

new_fn = """export function formatDigitalTimer(totalSeconds) {
  const s = Math.max(0, Math.floor(totalSeconds || 0))
  const days = Math.floor(s / 86400)
  const hrs = Math.floor((s % 86400) / 3600)
  const mins = Math.floor((s % 3600) / 60)
  const secs = s % 60

  if (days > 0) {
    return `${days}d ${hrs}h ${String(mins).padStart(2, '0')}m`
  }
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

export function formatDuration(totalSeconds) {
  if (totalSeconds == null || isNaN(totalSeconds) || totalSeconds <= 0) return '0s'
  const s = Math.max(0, Math.round(totalSeconds))
  const days = Math.floor(s / 86400)
  const hrs = Math.floor((s % 86400) / 3600)
  const mins = Math.floor((s % 3600) / 60)
  const secs = s % 60

  if (days > 0) {
    return `${days}d ${hrs}h ${String(mins).padStart(2, '0')}m`
  }
  if (hrs > 0) {
    return mins > 0
      ? `${hrs}h ${String(mins).padStart(2, '0')}m ${String(secs).padStart(2, '0')}s`
      : `${hrs}h ${String(secs).padStart(2, '0')}s`
  }
  if (mins > 0) {
    return `${mins}m ${String(secs).padStart(2, '0')}s`
  }
  return `${secs}s`
}

const formatSeconds = formatDigitalTimer"""

if old_fn.replace("\n", "\r\n") in exp:
    exp = exp.replace(old_fn.replace("\n", "\r\n"), new_fn.replace("\n", "\r\n"))
    print("Replaced formatSeconds in ExperimentPage.jsx (CRLF)")
elif old_fn in exp:
    exp = exp.replace(old_fn, new_fn)
    print("Replaced formatSeconds in ExperimentPage.jsx (LF)")
else:
    print("Warning: old_fn not found in ExperimentPage.jsx")

# Add isAtBottomRef
old_state = "  const [showJump, setShowJump] = useState(false)"
new_state = """  const [showJump, setShowJump] = useState(false)
  const isAtBottomRef = useRef(true)"""

if old_state.replace("\n", "\r\n") in exp:
    exp = exp.replace(old_state.replace("\n", "\r\n"), new_state.replace("\n", "\r\n"))
elif old_state in exp:
    exp = exp.replace(old_state, new_state)

# Replace scrolling behavior
old_scroll = """  // Handle scroll for jump button
  const handleScroll = useCallback(() => {
    if (!mainRef.current) return
    const el = mainRef.current
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowJump(distFromBottom > 300)
  }, [])

  const jumpToBottom = () => {
    if (mainRef.current) {
      setShowJump(false)
      mainRef.current.scrollTo({ top: mainRef.current.scrollHeight, behavior: 'smooth' })
    }
  }

  // Auto-scroll when new content arrives if near bottom
  useEffect(() => {
    if (!mainRef.current) return
    const el = mainRef.current
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    if (distFromBottom < 420 || isRunning) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
    }
  }, [logEntries.length, liveText, artifacts.length, isRunning])"""

new_scroll = """  // Handle scroll for jump button and user scroll-pinning
  const handleScroll = useCallback(() => {
    if (!mainRef.current) return
    const el = mainRef.current
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    // Only pin at bottom if user is within 80px
    const atBottom = distFromBottom <= 80
    isAtBottomRef.current = atBottom
    setShowJump(distFromBottom > 160)
  }, [])

  // Catch user wheel events immediately so scrolling UP disengages auto-scroll without lag
  useEffect(() => {
    const el = mainRef.current
    if (!el) return undefined

    const onWheel = (e) => {
      if (e.deltaY < 0) {
        // User scrolling up
        isAtBottomRef.current = false
      }
    }

    el.addEventListener('wheel', onWheel, { passive: true })
    return () => {
      el.removeEventListener('wheel', onWheel)
    }
  }, [])

  const jumpToBottom = () => {
    if (mainRef.current) {
      isAtBottomRef.current = true
      setShowJump(false)
      mainRef.current.scrollTo({ top: mainRef.current.scrollHeight, behavior: 'smooth' })
    }
  }

  // Initial scroll to bottom on project / chat switch
  useEffect(() => {
    if (mainRef.current) {
      mainRef.current.scrollTop = mainRef.current.scrollHeight
      isAtBottomRef.current = true
      setShowJump(false)
    }
  }, [project?.slug, project?.chat_id])

  // Auto-scroll when new content arrives ONLY if user is already at the bottom
  useEffect(() => {
    if (!mainRef.current) return
    if (isAtBottomRef.current) {
      mainRef.current.scrollTop = mainRef.current.scrollHeight
    }
  }, [logEntries.length, liveText, artifacts.length])"""

if old_scroll.replace("\n", "\r\n") in exp:
    exp = exp.replace(old_scroll.replace("\n", "\r\n"), new_scroll.replace("\n", "\r\n"))
    print("Replaced scrolling in ExperimentPage.jsx (CRLF)")
elif old_scroll in exp:
    exp = exp.replace(old_scroll, new_scroll)
    print("Replaced scrolling in ExperimentPage.jsx (LF)")
else:
    print("Warning: old_scroll not found in ExperimentPage.jsx")

# Update time format in JSX summary
old_summary = ": `Worked for ${duration || formatSeconds(elapsedSeconds)}, ${toolSteps.length} steps`}"
new_summary = ": `Worked for ${duration || formatDuration(elapsedSeconds)}, ${toolSteps.length} steps`}"
exp = exp.replace(old_summary, new_summary)

old_time = "<time>{isRunning ? formatSeconds(elapsedSeconds) : ''}</time>"
new_time = "<time>{isRunning ? formatDigitalTimer(elapsedSeconds) : ''}</time>"
exp = exp.replace(old_time, new_time)

with open(exp_path, "w", encoding="utf-8", newline="") as f:
    f.write(exp)
print("Saved ExperimentPage.jsx")


# 2. Update src/renderer/src/components/o5/CollapsibleWorkLog.jsx
cwl_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\CollapsibleWorkLog.jsx"
with open(cwl_path, "r", encoding="utf-8") as f:
    cwl = f.read()

old_cwl_fn = """function formatSeconds(sec = 0) {
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}"""

new_cwl_fn = """function formatSeconds(sec = 0) {
  const s = Math.max(0, Math.floor(sec || 0))
  const hrs = Math.floor(s / 3600)
  const mins = Math.floor((s % 3600) / 60)
  const secs = s % 60
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}"""

if old_cwl_fn.replace("\n", "\r\n") in cwl:
    cwl = cwl.replace(old_cwl_fn.replace("\n", "\r\n"), new_cwl_fn.replace("\n", "\r\n"))
elif old_cwl_fn in cwl:
    cwl = cwl.replace(old_cwl_fn, new_cwl_fn)

with open(cwl_path, "w", encoding="utf-8", newline="") as f:
    f.write(cwl)
print("Saved CollapsibleWorkLog.jsx")


# 3. Update ProjectView.jsx to pass duration to running mode as well
pv_path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\ProjectView.jsx"
with open(pv_path, "r", encoding="utf-8") as f:
    pv = f.read()

old_pv = """        <ExperimentPage
          mode="running"
          project={currentChat}
          projectName={currentProjectName}
          prompt={livePrompt || currentChat?.prompt || currentChat?.title || ''}
          files={liveFiles?.length ? liveFiles : attachments}
          projectPath={currentProjectPath}
          status="generating"
          isCancelling={isCancelling}"""

new_pv = """        <ExperimentPage
          mode="running"
          project={currentChat}
          projectName={currentProjectName}
          prompt={livePrompt || currentChat?.prompt || currentChat?.title || ''}
          files={liveFiles?.length ? liveFiles : attachments}
          projectPath={currentProjectPath}
          status="generating"
          duration={extractProjectDuration(currentChat) > 0 ? formatDuration(extractProjectDuration(currentChat)) : ''}
          isCancelling={isCancelling}"""

if old_pv.replace("\n", "\r\n") in pv:
    pv = pv.replace(old_pv.replace("\n", "\r\n"), new_pv.replace("\n", "\r\n"))
elif old_pv in pv:
    pv = pv.replace(old_pv, new_pv)

with open(pv_path, "w", encoding="utf-8", newline="") as f:
    f.write(pv)
print("Saved ProjectView.jsx")
