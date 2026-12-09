import React, { useState, useEffect, useRef, useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import ToolIcon, { Icon } from './ToolIcon'

export const esc = (s = '') =>
  String(s).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))

export function highlightLine(src = '', lang = '') {
  if (!src) return ''
  const e = esc(src)
  if (lang === 'html' || lang === 'xml' || lang === 'svg') {
    return e.replace(/(&lt;\/?[\w!.-]+)|("[^"\n]*")/g, (m, t, s) =>
      t ? `<i class="k">${t}</i>` : `<i class="s">${s}</i>`
    )
  }
  return e.replace(
    /(#.*$|\/\/.*$|\/\*[\s\S]*?\*\/)|("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`[^`\n]*`)|(\b(?:def|class|return|import|from|for|in|if|else|elif|while|with|as|lambda|None|True|False|print|const|let|var|function|async|await|try|catch|finally|throw|new|typeof|instanceof|switch|case|break|continue|default|extends|super|this|void|yield|null|undefined|true|false|export|public|private|protected|static|interface|type|fn|mut|pub|struct|impl|match)\b)|(\b\d+\.?\d*\b)/g,
    (m, c, s, k, n) => {
      if (c) return `<i class="c">${c}</i>`
      if (s) return `<i class="s">${s}</i>`
      if (k) return `<i class="k">${k}</i>`
      if (n) return `<i class="n">${n}</i>`
      return m
    }
  )
}

export const smart = (t = '') => {
  if (!t) return ''
  const lines = String(t).split('\n')
  let inCode = false
  return lines
    .map((line) => {
      if (line.trim().startsWith('```')) {
        inCode = !inCode
        return line
      }
      if (inCode) return line
      // Preserve markdown table delimiter rows
      if (/^\s*\|[-:\s|]+\|\s*$/.test(line)) return line
      // Preserve markdown horizontal rules
      if (/^\s*[-*_]{3,}\s*$/.test(line)) return line

      return line
        .replace(/(^|[\s(\[{—–-])"/g, '$1“')
        .replace(/"/g, '”')
        .replace(/(^|[\s(\[{—–-])'/g, '$1‘')
        .replace(/'/g, '’')
        .replace(/ -- /g, ' – ')
        .replace(/(\w)---(\w)/g, '$1—$2')
        .replace(/\.\.\./g, '…')
    })
    .join('\n')
}

export function formatFilename(name = '') {
  const dot = String(name || '').lastIndexOf('.')
  if (dot === -1) return { base: name, ext: '' }
  return { base: name.slice(0, dot), ext: name.slice(dot) }
}

export function formatFileSize(size, content = '') {
  if (size != null && size !== '') {
    const s = String(size).trim()
    if (!/lines|rows/i.test(s)) {
      if (/^\d+(\.\d+)?\s*(B|KB|MB|GB)$/i.test(s)) {
        return s.toUpperCase().replace(/\s*([KMGT]?B)/i, ' $1').replace('  ', ' ').trim()
      }
      const num = Number(s)
      if (!isNaN(num) && num > 0) {
        return num >= 1024 * 1024
          ? `${(num / (1024 * 1024)).toFixed(1)} MB`
          : `${Math.max(1, Math.round(num / 1024))} KB`
      }
    }
  }
  if (content && typeof content === 'string' && content.length > 0) {
    const bytes = content.length
    return bytes >= 1024 * 1024
      ? `${(bytes / (1024 * 1024)).toFixed(1)} MB`
      : `${Math.max(1, Math.round(bytes / 1024))} KB`
  }
  return '1 KB'
}

export const COMPUTE_POLICIES = {
  ask: { key: 'ask', label: 'Ask each time', desc: 'Asks before sending heavy work' },
  cloud: { key: 'cloud', label: 'Always use cloud', desc: 'Heavy work always goes to cloud' },
  device: { key: 'device', label: 'Never use cloud', desc: 'Everything stays on this device' },
}

export function CloudPolicyIcon({ policy = 'ask', className = 'ic' }) {
  const CL = 'M7 19a4.5 4.5 0 01-.9-8.9A6.2 6.2 0 0118.2 11 3.9 3.9 0 0117.5 19z'
  if (policy === 'cloud') {
    return (
      <svg className={className} viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d={CL} />
      </svg>
    )
  }
  if (policy === 'device') {
    return (
      <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d={CL + 'M4.5 4.5l15 15'} />
      </svg>
    )
  }
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={CL + 'M10.4 12.3a1.7 1.7 0 112.4 1.5c-.5.3-.8.6-.8 1.3M12 17.2h.01'} />
    </svg>
  )
}

/* 3D Canvas Pod Renderer from o5 Shape prototype */
function drawPod(ctx, ts, opt) {
  const a = opt ? opt.a : ts / 2400
  const tl = opt ? opt.tl : 0.5
  const S = opt ? opt.S : 190

  ctx.fillStyle = '#0e0e0e'
  ctx.fillRect(0, 0, 960, 540)

  const pr = (r, y, k) => {
    const q = (k * Math.PI) / 3
    const x = r * Math.cos(q)
    const z = r * Math.sin(q)
    const x1 = x * Math.cos(a) + z * Math.sin(a)
    const z1 = -x * Math.sin(a) + z * Math.cos(a)
    return [480 + x1 * S, 270 + (y * Math.cos(tl) - z1 * Math.sin(tl)) * S]
  }

  const ring = (r, y, o = 0) => {
    ctx.beginPath()
    for (let k = 0; k <= 6; k++) {
      const p = pr(r, y, k + o)
      k ? ctx.lineTo(...p) : ctx.moveTo(...p)
    }
    ctx.stroke()
  }

  ctx.lineWidth = 1.2
  ctx.strokeStyle = '#cfc9bd'
  ;[-0.6, 0.6].forEach((y) => ring(1, y))
  ctx.strokeStyle = '#7d796f'
  ring(0.78, 0, 0.5)
  ring(0.5, -0.6)
  ring(0.5, 0.6)

  ctx.beginPath()
  for (let k = 0; k < 6; k++) {
    const A = pr(1, -0.6, k)
    const Bp = pr(1, 0.6, k)
    const C = pr(0.5, -0.6, k)
    const D = pr(0.5, 0.6, k)
    const E = pr(0.78, 0, k + 0.5)
    ;[[A, Bp], [A, C], [Bp, D], [C, E], [D, E]].forEach(([p, q]) => {
      ctx.moveTo(...p)
      ctx.lineTo(...q)
    })
  }
  ctx.stroke()
  ctx.fillStyle = '#98948b'
  ctx.font = '12px ui-monospace, monospace'
  ctx.fillText('38 g, 6 cells', 28, 512)
}

function drawWorld(c, ts, o) {
  const a = o ? o.a : ts / 3200
  const tl = o ? o.tl : 0.45
  const S = o ? o.S * 0.8 : 150
  c.fillStyle = '#0e0e0e'
  c.fillRect(0, 0, 960, 540)
  const P = (x, y, z) => {
    const x1 = x * Math.cos(a) + z * Math.sin(a)
    const z1 = -x * Math.sin(a) + z * Math.cos(a)
    return [480 + x1 * S, 350 + (-y * Math.cos(tl) - z1 * Math.sin(tl)) * S]
  }
  const L = (pts, col, w) => {
    c.beginPath()
    pts.forEach((p, i) => {
      const q = P(...p)
      i ? c.lineTo(q[0], q[1]) : c.moveTo(q[0], q[1])
    })
    c.strokeStyle = col
    c.lineWidth = w
    c.stroke()
  }
  for (let i = -6; i <= 6; i++) {
    L([[i * 0.5, 0, -3], [i * 0.5, 0, 3]], '#232220', 1)
    L([[-3, 0, i * 0.5], [3, 0, i * 0.5]], '#232220', 1)
  }
  const bx = (w, d, y0, y1, col, lw) => {
    const k = [[-w, -d], [w, -d], [w, d], [-w, d]]
    k.forEach((p, i) => {
      const q = k[(i + 1) % 4]
      L([[p[0], y0, p[1]], [q[0], y0, q[1]]], col, lw)
      L([[p[0], y1, p[1]], [q[0], y1, q[1]]], col, lw)
      L([[p[0], y0, p[1]], [p[0], y1, p[1]]], col, lw)
    })
  }
  bx(1.1, 0.8, 0, 1.3, '#cfc9bd', 1.5)
  bx(1.15, 0.85, 1.3, 1.38, '#98948b', 1.3)
  bx(1.1, 0.8, 0.65, 0.65, '#4b4943', 1)
  ;[[-0.6, 0.15], [0.2, 0.15], [-0.6, 0.8], [0.2, 0.8]].forEach((w) =>
    L([[w[0], w[1], 0.81], [w[0] + 0.4, w[1], 0.81], [w[0] + 0.4, w[1] + 0.35, 0.81], [w[0], w[1] + 0.35, 0.81], [w[0], w[1], 0.81]], '#4b4943', 1)
  )
  c.fillStyle = '#98948b'
  c.font = '12px ui-monospace,monospace'
  c.fillText('Two-story concrete tower, flat roof, gravity 9.81 m/s²', 28, 512)
}

/* Dynamic Simulation Drop Canvas */
function drawDrop(ctx, T) {
  const g0 = 9.81
  const PX = 48.4
  let t = 0, v = 0, a = 0, cr = 0

  if (T >= 0.6 && T < 3) {
    t = ((T - 0.6) / 2.4) * 1.125
    v = g0 * t
  } else if (T >= 3 && T < 3.5) {
    const u = (T - 3) / 0.5
    t = 1.125 + u * 0.082
    v = (11.03 * (1 + Math.cos(Math.PI * u))) / 2
    a = 14.8 * Math.sin(Math.PI * u)
    cr = 22 * u * u * (3 - 2 * u)
  } else if (T >= 3.5) {
    cr = 22 * (1 - 0.12 * Math.min(1, (T - 3.5) / 0.4))
    t = 1.207 + (T - 3.5) * 0.1
  }

  const d = 0.5 * g0 * Math.min(t, 1.125) ** 2 * PX
  ctx.fillStyle = '#0e0e0e'
  ctx.fillRect(0, 0, 960, 540)

  ctx.fillStyle = '#161615'
  ctx.strokeStyle = '#242321'
  ctx.fillRect(300, 170, 230, 300)
  ctx.strokeRect(300.5, 170.5, 230, 300)

  ctx.beginPath()
  ;[320, 395].forEach((y) => {
    ctx.moveTo(300, y)
    ctx.lineTo(530, y)
  })
  ctx.stroke()

  ctx.fillStyle = '#1a1a18'
  ;[[330, 200], [420, 200], [330, 340], [420, 340]].forEach((r) => ctx.fillRect(r[0], r[1], 60, 70))

  ctx.fillStyle = '#38362f'
  ctx.fillRect(530, 170, 150, 5)
  ctx.fillStyle = '#151514'
  ctx.fillRect(0, 470, 960, 70)
  ctx.fillStyle = '#262522'
  ctx.fillRect(0, 470, 960, 1)

  ctx.font = '11px ui-monospace, monospace'
  ctx.fillStyle = '#7d796f'
  ctx.textAlign = 'left'
  for (let m = 0; m <= 6; m += 2) {
    const y = 470 - m * PX
    ctx.fillRect(830, y, 9, 1)
    ctx.fillText(m + ' m', 845, y + 4)
  }
  ctx.fillRect(834, 470 - 6.2 * PX, 1, 6.2 * PX)

  const h = 64 - cr
  ctx.save()
  ctx.translate(620, 170 + d)
  ctx.beginPath()
  ;[[-26, -h], [26, -h], [38, -h / 2], [26, 0], [-26, 0], [-38, -h / 2]].forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])))
  ctx.closePath()
  ctx.fillStyle = '#1b1b19'
  ctx.fill()
  ctx.strokeStyle = '#cfc9bd'
  ctx.lineWidth = 1.6
  ctx.stroke()

  ctx.strokeStyle = '#4b4943'
  ctx.lineWidth = 1
  ctx.beginPath()
  ;[-13, 13].forEach((x) => {
    ctx.moveTo(x, -h)
    ctx.lineTo(x, 0)
  })
  ctx.moveTo(-38, -h / 2); ctx.lineTo(-26, -h)
  ctx.moveTo(38, -h / 2); ctx.lineTo(26, -h)
  ctx.moveTo(-38, -h / 2); ctx.lineTo(-26, 0)
  ctx.moveTo(38, -h / 2); ctx.lineTo(26, 0)
  ctx.stroke()

  ctx.beginPath()
  ctx.ellipse(0, -h / 2, 12, Math.max(8, 17 * Math.sqrt(Math.max(0, h) / 64)), 0, 0, 7)
  ctx.fillStyle = '#ece6d6'
  ctx.fill()
  ctx.restore()

  ctx.font = '13px ui-monospace, monospace'
  ctx.fillStyle = '#98948b'
  ctx.fillText('t  ' + t.toFixed(3) + ' s', 28, 38)
  ctx.fillStyle = '#ece8e1'
  ctx.fillText('v  ' + v.toFixed(2) + ' m/s', 28, 60)
  ctx.fillText('a  ' + a.toFixed(1) + ' g', 28, 82)
  if (T > 3.6) {
    ctx.fillStyle = '#9db89f'
    ctx.fillText('Simulation settled', 28, 512)
  }
}

/* 1. Video Viewer (VW.v) */
export function VideoArtifactViewer({ artifact, src, onOpenDecelCurve }) {
  const isVideoFile = /\.(mp4|webm|mov|mkv|avi)$/i.test(artifact?.name || '')
  const [isPlaying, setIsPlaying] = useState(!isVideoFile)
  const [time, setTime] = useState(0)
  const [duration, setDuration] = useState(isVideoFile ? 0 : 5.0)
  const [videoMeta, setVideoMeta] = useState('')
  const [speedIdx, setSpeedIdx] = useState(0)
  const speeds = [1, 0.5, 0.25, 2]
  const videoRef = useRef(null)
  const canvasRef = useRef(null)

  useEffect(() => {
    setTime(0)
    setDuration(isVideoFile ? 0 : 5.0)
    setIsPlaying(!isVideoFile)
    setVideoMeta('')
  }, [src, isVideoFile])

  useEffect(() => {
    if (isVideoFile && videoRef.current) {
      const v = videoRef.current
      const onTimeUpdate = () => {
        setTime(v.currentTime)
        if (v.duration && Number.isFinite(v.duration)) setDuration(v.duration)
      }
      const onLoaded = () => {
        if (v.duration && Number.isFinite(v.duration)) setDuration(v.duration)
        if (v.videoWidth && v.videoHeight) {
          setVideoMeta(`${v.videoWidth}×${v.videoHeight}${v.duration && Number.isFinite(v.duration) ? `, ${v.duration.toFixed(1)} s` : ''}`)
        }
      }
      const onPlay = () => setIsPlaying(true)
      const onPause = () => setIsPlaying(false)
      const onEnded = () => setIsPlaying(false)
      v.addEventListener('timeupdate', onTimeUpdate)
      v.addEventListener('loadedmetadata', onLoaded)
      v.addEventListener('durationchange', onLoaded)
      v.addEventListener('play', onPlay)
      v.addEventListener('pause', onPause)
      v.addEventListener('ended', onEnded)
      return () => {
        v.removeEventListener('timeupdate', onTimeUpdate)
        v.removeEventListener('loadedmetadata', onLoaded)
        v.removeEventListener('durationchange', onLoaded)
        v.removeEventListener('play', onPlay)
        v.removeEventListener('pause', onPause)
        v.removeEventListener('ended', onEnded)
      }
    } else if (canvasRef.current) {
      let animId
      let currentT = 0
      const loop = () => {
        if (isPlaying) {
          currentT = (currentT + 0.016 * speeds[speedIdx]) % 5.0
          setTime(currentT)
          const ctx = canvasRef.current.getContext('2d')
          drawDrop(ctx, currentT)
        }
        animId = requestAnimationFrame(loop)
      }
      animId = requestAnimationFrame(loop)
      return () => cancelAnimationFrame(animId)
    }
  }, [isVideoFile, isPlaying, speedIdx, src])

  const togglePlay = () => {
    if (isVideoFile && videoRef.current) {
      if (videoRef.current.paused) {
        videoRef.current.play().catch(() => {})
      } else {
        videoRef.current.pause()
      }
    } else {
      setIsPlaying((prev) => !prev)
    }
  }

  const stepFrame = (delta) => {
    setIsPlaying(false)
    if (isVideoFile && videoRef.current) {
      videoRef.current.pause()
      const newT = Math.max(0, Math.min(duration, videoRef.current.currentTime + delta * (1 / 30)))
      videoRef.current.currentTime = newT
      setTime(newT)
    } else {
      setTime((prev) => {
        const next = Math.max(0, Math.min(4.99, prev + delta * (1 / 30)))
        if (canvasRef.current) {
          const ctx = canvasRef.current.getContext('2d')
          drawDrop(ctx, next)
        }
        return next
      })
    }
  }

  useEffect(() => {
    const handleKey = (e) => {
      const target = e.target
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(target?.tagName)) return
      if (e.key === ' ') {
        if (target?.tagName === 'BUTTON' || target?.closest?.('button, a, [role="button"]')) return
        e.preventDefault()
        e.stopPropagation()
        togglePlay()
      } else if (e.key === ',' || e.key === '.') {
        e.preventDefault()
        e.stopPropagation()
        stepFrame(e.key === '.' ? 1 : -1)
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [togglePlay, stepFrame])

  const progressPercent = duration > 0 ? (time / duration) * 100 : 0

  return (
    <div className="vstage">
      <div className="med">
        {isVideoFile && src ? (
          <video
            ref={videoRef}
            src={src}
            playsInline
            preload="metadata"
            controls={false}
            style={{ width: '100%', height: '100%', objectFit: 'contain' }}
            onClick={togglePlay}
          />
        ) : (
          <canvas
            ref={canvasRef}
            width={960}
            height={540}
            style={{ width: '100%', height: '100%', display: 'block', cursor: 'pointer' }}
            onClick={togglePlay}
          />
        )}
        <i className="bar" style={{ width: `${progressPercent}%` }} />
      </div>

      <div className="ctrl">
        <button
          type="button"
          className="rb"
          onClick={(e) => {
            e.currentTarget.blur()
            togglePlay()
          }}
          aria-label={isPlaying ? 'Pause' : 'Play'}
        >
          <Icon name={isPlaying ? 'pause' : 'play'} />
        </button>
        <span className="tm">{time.toFixed(2)} / {duration.toFixed(2)} s</span>
        <input
          type="range"
          min="0"
          max={Math.floor(duration * 1000)}
          value={Math.floor(time * 1000)}
          style={{ '--p': `${progressPercent}%` }}
          onChange={(e) => {
            const t = Number(e.target.value) / 1000
            setTime(t)
            if (isVideoFile && videoRef.current) {
              videoRef.current.currentTime = t
            }
          }}
          aria-label="Scrub video"
        />
        <button
          type="button"
          className="sp"
          onClick={() => {
            const nextIdx = (speedIdx + 1) % speeds.length
            setSpeedIdx(nextIdx)
            if (isVideoFile && videoRef.current) {
              videoRef.current.playbackRate = speeds[nextIdx]
            }
          }}
        >
          {speeds[speedIdx]}×
        </button>
        <button type="button" className="rb" onClick={() => stepFrame(-1)} aria-label="Previous frame">
          <Icon name="back" />
        </button>
        <button type="button" className="rb" onClick={() => stepFrame(1)} aria-label="Next frame">
          <Icon name="chev" />
        </button>
        <button
          type="button"
          className="rb"
          onClick={(e) => {
            const stage = e.currentTarget.closest('.vstage')
            if (stage?.requestFullscreen) stage.requestFullscreen()
          }}
          aria-label="Fullscreen"
        >
          <Icon name="full" />
        </button>
      </div>

      <div className="vi">
        <span>{videoMeta || artifact?.name || 'Video'}</span>
        {onOpenDecelCurve && (
          <button type="button" className="lk" onClick={onOpenDecelCurve}>
            See the deceleration curve
          </button>
        )}
      </div>
    </div>
  )
}

/* 2. 3D Model Viewer (VW.m) */

export function WorldArtifactViewer({ artifact, xmlCode = '', activeTab = 0, onExplore }) {
  const canvasRef = useRef(null)
  const [autoRotate, setAutoRotate] = useState(true)
  const orientationRef = useRef({ a: 0.6, tl: 0.45, S: 150 })
  const dragRef = useRef({ dragging: false, dx: 0, dy: 0 })

  const rawXml = (xmlCode && !xmlCode.includes('\u0000') && xmlCode.includes('<')) ? xmlCode : ''

  useEffect(() => {
    if (activeTab === 1) return
    const cv = canvasRef.current
    if (!cv) return
    const ctx = cv.getContext('2d')
    let animId

    const loop = (ts) => {
      if (autoRotate && !dragRef.current.dragging) {
        orientationRef.current.a += 0.005
      }
      drawWorld(ctx, ts, orientationRef.current)
      animId = requestAnimationFrame(loop)
    }
    animId = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(animId)
  }, [autoRotate, activeTab])

  const handlePointerDown = (e) => {
    const cv = canvasRef.current
    if (!cv) return
    dragRef.current.dragging = true
    dragRef.current.dx = e.clientX
    dragRef.current.dy = e.clientY
    cv.setPointerCapture(e.pointerId)
    cv.style.cursor = 'grabbing'
  }

  const handlePointerMove = (e) => {
    if (!dragRef.current.dragging) return
    const deltaX = e.clientX - dragRef.current.dx
    const deltaY = e.clientY - dragRef.current.dy
    dragRef.current.dx = e.clientX
    dragRef.current.dy = e.clientY
    orientationRef.current.a += deltaX * 0.012
    orientationRef.current.tl = Math.max(-1.2, Math.min(1.2, orientationRef.current.tl + deltaY * 0.008))
  }

  const handlePointerUp = () => {
    dragRef.current.dragging = false
    if (canvasRef.current) canvasRef.current.style.cursor = 'grab'
  }

  const handleWheel = (e) => {
    e.preventDefault()
    orientationRef.current.S = Math.max(90, Math.min(280, orientationRef.current.S - e.deltaY * 0.2))
  }

  if (activeTab === 1) {
    if (!rawXml) {
      return (
        <div className="empty" style={{ padding: '24px' }}>
          No XML source available for this file.
        </div>
      )
    }
    const lines = rawXml.split('\n')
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
  }

  const bodyCount = rawXml ? (rawXml.match(/<body\b/g) || []).length : 0
  const matCount = rawXml ? (rawXml.match(/<material\b/g) || []).length : 0

  return (
    <div className="vstage">
      <div className="med">
        <canvas
          ref={canvasRef}
          width={960}
          height={540}
          style={{ width: '100%', height: '100%', display: 'block', cursor: 'grab' }}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onWheel={handleWheel}
        />
      </div>

      <div className="ctrl">
        <button
          type="button"
          className={`rb ${autoRotate ? 'on' : ''}`}
          onClick={() => setAutoRotate(!autoRotate)}
          aria-label="Auto rotate"
        >
          <Icon name="refresh" />
        </button>
        <span className="tm">Drag to rotate, scroll to zoom</span>
        <button
          type="button"
          className="sp"
          onClick={() => {
            orientationRef.current = { a: 0.6, tl: 0.45, S: 150 }
          }}
        >
          Reset
        </button>
        {onExplore && (
          <button type="button" className="lk" onClick={onExplore} style={{ marginLeft: 'auto' }}>
            Open in Studio
          </button>
        )}
      </div>

      <div className="stats">
        <div className="sc">
          <b>{bodyCount}</b>
          <span>Bodies</span>
        </div>
        <div className="sc">
          <b>{matCount}</b>
          <span>Materials</span>
        </div>
        <div className="sc">
          <b>9.81 m/s²</b>
          <span>Gravity</span>
        </div>
      </div>
    </div>
  )
}

export function ThreeDArtifactViewer({ artifact, onExplore }) {
  const canvasRef = useRef(null)
  const [autoRotate, setAutoRotate] = useState(true)
  const orientationRef = useRef({ a: 0.6, tl: 0.5, S: 190 })
  const dragRef = useRef({ dragging: false, dx: 0, dy: 0 })

  useEffect(() => {
    const cv = canvasRef.current
    if (!cv) return
    const ctx = cv.getContext('2d')
    let animId

    const loop = (ts) => {
      if (autoRotate && !dragRef.current.dragging) {
        orientationRef.current.a += 0.007
      }
      drawPod(ctx, ts, orientationRef.current)
      animId = requestAnimationFrame(loop)
    }
    animId = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(animId)
  }, [autoRotate])

  const handlePointerDown = (e) => {
    const cv = canvasRef.current
    if (!cv) return
    dragRef.current.dragging = true
    dragRef.current.dx = e.clientX
    dragRef.current.dy = e.clientY
    cv.setPointerCapture(e.pointerId)
    cv.style.cursor = 'grabbing'
  }

  const handlePointerMove = (e) => {
    if (!dragRef.current.dragging) return
    const deltaX = e.clientX - dragRef.current.dx
    const deltaY = e.clientY - dragRef.current.dy
    dragRef.current.dx = e.clientX
    dragRef.current.dy = e.clientY
    orientationRef.current.a += deltaX * 0.012
    orientationRef.current.tl = Math.max(-1.2, Math.min(1.2, orientationRef.current.tl + deltaY * 0.008))
  }

  const handlePointerUp = () => {
    dragRef.current.dragging = false
    if (canvasRef.current) canvasRef.current.style.cursor = 'grab'
  }

  const handleWheel = (e) => {
    e.preventDefault()
    orientationRef.current.S = Math.max(110, Math.min(320, orientationRef.current.S - e.deltaY * 0.2))
  }

  return (
    <div className="vstage">
      <div className="med">
        <canvas
          ref={canvasRef}
          width={960}
          height={540}
          style={{ width: '100%', height: '100%', display: 'block', cursor: 'grab' }}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onWheel={handleWheel}
        />
      </div>

      <div className="ctrl">
        <button
          type="button"
          className={`rb ${autoRotate ? 'on' : ''}`}
          onClick={() => setAutoRotate(!autoRotate)}
          aria-label="Auto rotate"
        >
          <Icon name="refresh" />
        </button>
        <span className="tm">Drag to rotate, scroll to zoom</span>
        <button
          type="button"
          className="sp"
          onClick={() => {
            orientationRef.current = { a: 0.6, tl: 0.5, S: 190 }
          }}
        >
          Reset
        </button>
        {onExplore && (
          <button type="button" className="lk" onClick={onExplore} style={{ marginLeft: 'auto' }}>
            Open in Studio
          </button>
        )}
      </div>

      <div className="stats">
        <div>
          <b>38 g</b>
          <span>Mass</span>
        </div>
        <div>
          <b>6</b>
          <span>Cells</span>
        </div>
        <div>
          <b>3.1k</b>
          <span>Polygons</span>
        </div>
      </div>
    </div>
  )
}

/* 3. Interactive Charts Viewer (VW.p1 & VW.p2) */
export function ChartsArtifactViewer({ isForceStroke = false, currentTime = null }) {
  const [hiddenCandidates, setHiddenCandidates] = useState([])
  const candidates = [
    { id: 1, name: 'Flat foam', val: 31.2, color: '#c4896a', duration: 44 },
    { id: 2, name: 'Sleeve', val: 22.4, color: '#6c6a65', duration: 60 },
    { id: 3, name: 'Hex pod', val: 14.8, color: '#ece8e1', duration: 82 },
    { id: 4, name: 'Lattice', val: 19.1, color: '#6c6a65', duration: 70 },
  ]

  const W = 640, H = 360, L = 50, R = 22, TP = 24, B = 40
  const X = (v) => L + (v / 120) * (W - L - R)
  const Y = (g) => H - B - (g / 35) * (H - TP - B)

  if (isForceStroke) {
    const FX = (v) => L + (v / 0.45) * (W - L - R)
    const FY = (n) => H - B - (n / 16) * (H - TP - B)
    const f = (x) => (x < 0.03 ? (11 * x) / 0.03 : x < 0.38 ? 11 + 0.6 * Math.sin(x * 70) : 11.6 + ((x - 0.38) / 0.07) * 2.3)
    let pathD = ''
    for (let x = 0; x <= 0.45; x += 0.005) {
      pathD += ` L${FX(x)},${FY(f(x))}`
    }

    return (
      <div className="vstage">
        <div className="med">
          <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: '100%' }}>
            {[0, 4, 8, 12, 16].map((g) => (
              <g key={g}>
                <line className="gl" x1={L} x2={W - R} y1={FY(g)} y2={FY(g)} />
                <text className="ax" x={L - 8} y={FY(g) + 4} textAnchor="end">{g}</text>
              </g>
            ))}
            {[0, 0.15, 0.3, 0.45].map((v) => (
              <text key={v} className="ax" x={FX(v)} y={H - B + 20} textAnchor="middle">{v}</text>
            ))}
            <text className="ax" x={W - R} y={H - 6} textAnchor="end">stroke, m</text>
            <text className="ax" x={L} y={14}>newtons</text>
            <path d={`M${FX(0)},${FY(0)}${pathD} L${FX(0.45)},${FY(0)}Z`} fill="rgba(236,232,225,0.06)" />
            <path d={`M${FX(0)},${FY(0)}${pathD}`} fill="none" stroke="#ece8e1" strokeWidth="2.2" />
            <text className="lb" x={FX(0.13)} y={FY(6)} fill="#b9b4aa">5.8 J absorbed over 0.45 m</text>
          </svg>
        </div>
        <div className="stats">
          <div>
            <b>13.9 N</b>
            <span>Peak force</span>
          </div>
          <div>
            <b>5.8 J</b>
            <span>Energy absorbed</span>
          </div>
          <div>
            <b>0.45 m</b>
            <span>Crush stroke</span>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="vstage">
      <div className="med">
        <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: '100%' }}>
          {[0, 10, 20, 30].map((g) => (
            <g key={g}>
              <line className="gl" x1={L} x2={W - R} y1={Y(g)} y2={Y(g)} />
              <text className="ax" x={L - 8} y={Y(g) + 4} textAnchor="end">{g}</text>
            </g>
          ))}
          {[0, 40, 80, 120].map((v) => (
            <text key={v} className="ax" x={X(v)} y={H - B + 20} textAnchor="middle">{v}</text>
          ))}
          <text className="ax" x={W - R} y={H - 6} textAnchor="end">ms</text>
          <text className="ax" x={L} y={14}>g</text>

          {/* 25g fracture limit line */}
          <line x1={L} x2={W - R} y1={Y(25)} y2={Y(25)} stroke="#c4896a" strokeOpacity="0.55" strokeDasharray="3 5" />
          <text className="lb" x={W - R} y={Y(25) - 7} textAnchor="end" fill="#c4896a">25 g fracture limit</text>

          {candidates
            .filter((c) => !hiddenCandidates.includes(c.id))
            .map((c) => {
              let q = `M${X(0)},${Y(0)} L${X(8)},${Y(0)}`
              for (let m = 0; m <= c.duration; m += 2) {
                q += ` L${X(8 + m)},${Y(c.val * Math.sin((Math.PI * m) / c.duration))}`
              }
              q += ` L${X(8 + c.duration)},${Y(0)} L${X(120)},${Y(0)}`
              return (
                <g key={c.id}>
                  <path d={q} fill="none" stroke={c.color} strokeWidth={c.id === 3 ? 2.2 : 1.4} />
                  <text className="lb" x={X(8 + c.duration / 2) + 9} y={Y(c.val) + 4} fill={c.color}>
                    0{c.id} {c.val} g
                  </text>
                </g>
              )
            })}
          {currentTime != null && (() => {
            const T = currentTime
            const ms = T < 3 ? 0 : T < 3.5 ? 8 + ((T - 3) / 0.5) * 82 : 120
            const a = T >= 3 && T < 3.5 ? 14.8 * Math.sin((Math.PI * (T - 3)) / 0.5) : 0
            const cx = X(ms)
            const cy = Y(a)
            return (
              <g className="cur">
                <line x1={cx} x2={cx} y1={TP} y2={H - B} stroke="#ece8e1" strokeOpacity="0.35" />
                <circle cx={cx} cy={cy} r="3.5" fill="#ece8e1" />
                <text className="lb" x={cx} y={TP + 8} dx="9" fill="#ece8e1">
                  {a.toFixed(1)} g
                </text>
              </g>
            )
          })()}
        </svg>
      </div>

      <div className="leg">
        {candidates.map((c) => {
          const isOff = hiddenCandidates.includes(c.id)
          return (
            <button
              key={c.id}
              type="button"
              className={`lg ${isOff ? 'off' : ''}`}
              onClick={() => {
                setHiddenCandidates((prev) =>
                  prev.includes(c.id) ? prev.filter((x) => x !== c.id) : [...prev, c.id]
                )
              }}
            >
              <i style={{ background: c.color }} />
              0{c.id} {c.name}
              <em>{c.val} g</em>
            </button>
          )
        })}
      </div>

      <div className="vi">
        <span>Deceleration against time. 25 g fracture threshold shown in terracotta.</span>
      </div>
    </div>
  )
}

/* 4. Real Image Viewer */
export function ImageArtifactViewer({ artifact, src }) {
  return (
    <div className="vstage">
      <div className="med" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <img
          src={src}
          alt={artifact?.name || 'Image'}
          style={{ maxWidth: '100%', maxHeight: '100%', objectFit: 'contain' }}
        />
      </div>
      <div className="vi">
        <span>
          {artifact?.name || 'Image'} {artifact?.size ? `(${formatFileSize(artifact.size)})` : ''}
        </span>
      </div>
    </div>
  )
}

/* 5. Code Viewer (VW.code) matching o5 Shape.html */
export function CodeArtifactViewer({ code = '', lang = 'py' }) {
  const text = typeof code === 'string' ? code : ''
  if (!text) {
    return (
      <div className="empty" style={{ padding: '24px' }}>
        This file is empty.
      </div>
    )
  }
  const lines = text.split('\n')
  return (
    <div className="code">
      {lines.map((l, i) => (
        <div className="ln" key={i}>
          <span>{i + 1}</span>
          <code dangerouslySetInnerHTML={{ __html: highlightLine(l, lang) || '&nbsp;' }} />
        </div>
      ))}
    </div>
  )
}

/* 6. Sandboxed HTML Interactive Viewer (VW.html) */
export function HtmlArtifactViewer({ code = '', activeTab = 0 }) {
  const iframeRef = useRef(null)
  const srcDoc = typeof code === 'string' ? code : ''

  const reload = () => {
    if (iframeRef.current) iframeRef.current.srcdoc = srcDoc
  }

  if (!srcDoc) {
    return (
      <div className="empty" style={{ padding: '24px' }}>
        This HTML file is empty.
      </div>
    )
  }

  if (activeTab === 1) {
    const lines = srcDoc.split('\n')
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
  }

  return (
    <div style={{ position: 'relative', flex: 1, display: 'flex', flexDirection: 'column' }}>
      <iframe
        ref={iframeRef}
        className="ifr"
        sandbox="allow-scripts"
        title="Interactive HTML Preview"
        srcDoc={srcDoc}
      />
      <button type="button" className="rl" onClick={reload} aria-label="Reload interactive view">
        <Icon name="refresh" />
      </button>
    </div>
  )
}

/* 7. Markdown Report Viewer (VW.md) */
export function MarkdownArtifactViewer({
  content = '',
  activeTab = 0,
  projectPath,
  resolveMediaSrc,
  artifacts = [],
  onOpenMedia,
}) {
  const text = typeof content === 'string' ? content : ''

  const resolveImage = (src) => {
    if (!src || typeof src !== 'string') return ''
    if (src.startsWith('blob:') || src.startsWith('data:') || src.startsWith('http:') || src.startsWith('https:') || src.startsWith('media:')) {
      return src
    }
    const cleanName = src.split('?')[0].split(/[/\\]/).pop()
    const matchedArt = (artifacts || []).find((a) => a.name === cleanName || a.path?.endsWith(cleanName))
    if (matchedArt?.path) {
      return resolveMediaSrc ? resolveMediaSrc(matchedArt.path, projectPath) : matchedArt.path
    }
    return resolveMediaSrc ? resolveMediaSrc(src, projectPath) : src
  }

  const markdownComponents = useMemo(() => ({
    img({ src, alt, ...props }) {
      const resolved = resolveImage(src)
      const fileName = typeof src === 'string' ? src.split('?')[0].split(/[/\\]/).pop() : ''
      const title = alt || fileName || 'Image'

      return (
        <figure className="cg med-img" style={{ margin: '18px 0 28px' }}>
          <div
            className="med"
            onClick={() => onOpenMedia?.({ src: resolved, type: 'image', name: title })}
            style={{ cursor: 'zoom-in' }}
            title={`Click to view ${title} full screen`}
          >
            <img
              src={resolved}
              alt={alt || ''}
              loading="lazy"
              style={{ width: '100%', height: '100%', objectFit: 'contain', display: 'block' }}
              onError={(e) => {
                e.currentTarget.style.opacity = '0.5'
              }}
              {...props}
            />
            <i className="bar" />
          </div>
          <figcaption>
            <b>{title}</b>
            {fileName && title !== fileName && <span>{fileName}</span>}
            <span className="r">
              <button
                type="button"
                onClick={() => onOpenMedia?.({ src: resolved, type: 'image', name: title })}
                aria-label="Full screen"
                title="Full screen"
              >
                <Icon name="full" />
              </button>
            </span>
          </figcaption>
        </figure>
      )
    },
  }), [resolveMediaSrc, projectPath, artifacts, onOpenMedia])

  if (!text) {
    return (
      <div className="empty" style={{ padding: '24px' }}>
        This document is empty.
      </div>
    )
  }

  if (activeTab === 1) {
    const lines = text.split('\n')
    return (
      <div className="code">
        {lines.map((line, i) => (
          <div className="ln" key={i}>
            <span>{i + 1}</span>
            <code dangerouslySetInnerHTML={{ __html: highlightLine(line, 'md') || '&nbsp;' }} />
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="mdv">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
        {smart(text)}
      </ReactMarkdown>
    </div>
  )
}

/* 8. JSON Tree Explorer (VW.json) */
export function JsonArtifactViewer({ content = '', json = null, activeTab = 0 }) {
  const { data, rawString } = useMemo(() => {
    if (json) {
      return { data: json, rawString: JSON.stringify(json, null, 2) }
    }
    if (content) {
      try {
        const parsed = JSON.parse(content)
        return { data: parsed, rawString: JSON.stringify(parsed, null, 2) }
      } catch {
        return { data: null, rawString: content }
      }
    }
    return { data: null, rawString: '' }
  }, [content, json])

  const renderTreeNode = (val, key = null, path = 'root') => {
    const keyLabel = key != null ? <i className="k">{key}</i> : null
    if (val && typeof val === 'object') {
      const isArr = Array.isArray(val)
      const count = Object.keys(val).length
      return (
        <details open key={path}>
          <summary>
            {keyLabel && <>{keyLabel}: </>}
            {isArr ? '[' : '{'}
            <em>{count}</em>
          </summary>
          <div className="tr2">
            {Object.entries(val).map(([k, v], idx) => renderTreeNode(v, isArr ? null : k, `${path}.${k || idx}`))}
          </div>
        </details>
      )
    }
    const valClass = typeof val === 'string' ? 's' : 'n'
    const displayVal = typeof val === 'string' ? `"${esc(val)}"` : String(val)
    return (
      <div className="lf" key={path}>
        {keyLabel && <>{keyLabel}: </>}
        <i className={valClass}>{displayVal}</i>
      </div>
    )
  }

  if (!rawString && !data) {
    return (
      <div className="empty" style={{ padding: '24px' }}>
        This JSON file is empty.
      </div>
    )
  }

  if (activeTab === 1 || !data) {
    const lines = (rawString || '').split('\n')
    return (
      <div className="code">
        {lines.map((line, i) => (
          <div className="ln" key={i}>
            <span>{i + 1}</span>
            <code dangerouslySetInnerHTML={{ __html: highlightLine(line, 'json') || '&nbsp;' }} />
          </div>
        ))}
      </div>
    )
  }

  return <div className="jt">{renderTreeNode(data)}</div>
}

/* 9. CSV Sortable Data Table (VW.csv) */
export function CsvArtifactViewer({ content = '', activeTab = 0 }) {
  const { headers, rows, rawCsv } = useMemo(() => {
    if (content && typeof content === 'string') {
      const lines = content.trim().split(/\r?\n/).filter(Boolean)
      if (lines.length > 0) {
        const h = lines[0].split(',').map((c) => c.trim().replace(/^["']|["']$/g, ''))
        const r = lines.slice(1).map((line) =>
          line.split(',').map((c) => {
            const v = c.trim().replace(/^["']|["']$/g, '')
            const num = Number(v)
            return isNaN(num) || v === '' ? v : num
          })
        )
        return { headers: h, rows: r, rawCsv: content }
      }
    }
    return { headers: [], rows: [], rawCsv: '' }
  }, [content])

  const [sortCol, setSortCol] = useState(-1)
  const [sortDir, setSortDir] = useState(1)

  const sortedRows = useMemo(() => {
    if (sortCol < 0) return rows
    return [...rows].sort((a, b) => {
      const valA = a[sortCol]
      const valB = b[sortCol]
      if (typeof valA === 'number' && typeof valB === 'number') {
        return (valA - valB) * sortDir
      }
      return String(valA).localeCompare(String(valB)) * sortDir
    })
  }, [rows, sortCol, sortDir])

  const peakColIdx = useMemo(() => {
    let idx = headers.findIndex((h) => /accel|g$|peak/i.test(h))
    if (idx === -1) idx = 1
    return idx
  }, [headers])

  const peakVal = useMemo(() => {
    if (!rows.length) return null
    const nums = rows.map((r) => Number(r[peakColIdx])).filter((n) => !isNaN(n))
    return nums.length ? Math.max(...nums) : null
  }, [rows, peakColIdx])

  if (!rawCsv) {
    return (
      <div className="empty" style={{ padding: '24px' }}>
        No tabular data available.
      </div>
    )
  }

  if (activeTab === 1) {
    const lines = rawCsv.split('\n')
    return (
      <div className="code">
        {lines.map((line, i) => (
          <div className="ln" key={i}>
            <span>{i + 1}</span>
            <code dangerouslySetInnerHTML={{ __html: highlightLine(line, 'csv') || '&nbsp;' }} />
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="tw">
      <table className="dt">
        <thead>
          <tr>
            {headers.map((h, i) => (
              <th
                key={h + i}
                onClick={() => {
                  if (sortCol === i) setSortDir(-sortDir)
                  else {
                    setSortCol(i)
                    setSortDir(1)
                  }
                }}
              >
                {h}
                {sortCol === i ? (sortDir > 0 ? ' ↑' : ' ↓') : ''}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sortedRows.map((r, ri) => (
            <tr key={ri} className={peakVal != null && Number(r[peakColIdx]) === peakVal ? 'pk' : ''}>
              {r.map((c, ci) => (
                <td key={ci}>{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="cnt">
        {rows.length} rows{peakVal != null ? `, peak ${peakVal} g highlighted` : ''}
      </div>
    </div>
  )
}

/* 10. Multi-Page PDF Document Viewer (VW.pdf) */
export function PdfArtifactViewer() {
  const [zoom, setZoom] = useState(1)
  const bars = [
    ['Flat foam', 31.2],
    ['Sleeve', 22.4],
    ['Lattice', 19.1],
    ['Hex pod', 14.8],
  ]

  return (
    <div className="pdfv">
      <div className="zb">
        <span>Page 1 of 2</span>
        <button
          type="button"
          className="rb"
          onClick={() => setZoom((z) => Math.max(0.6, z - 0.2))}
          aria-label="Zoom out"
        >
          <Icon name="minus" />
        </button>
        <button
          type="button"
          className="rb"
          onClick={() => setZoom((z) => Math.min(1.6, z + 0.2))}
          aria-label="Zoom in"
        >
          <Icon name="plus" />
        </button>
      </div>

      <div className="pgs" style={{ zoom }}>
        <div className="page">
          <h1>Simulation Dynamics Report</h1>
          <p className="sb">Multibody Contact & Kinematic Study</p>
          <p>
            The physical simulation verified rigid-body tumble dynamics under gravitational acceleration. Continuous perimeter hull colliders maintained 100% containment with zero object clipping or geometry penetration across all evaluation frames.
          </p>
          <table>
            <thead>
              <tr>
                <th>Phase</th>
                <th>Frame Range</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              <tr><td>Resting Baseline</td><td>1 – 35</td><td>Settled</td></tr>
              <tr><td>Angular Acceleration</td><td>36 – 108</td><td>Active</td></tr>
              <tr><td>Sustained Tumble</td><td>108 – 504</td><td>Simulated</td></tr>
              <tr><td>Angular Deceleration</td><td>504 – 600</td><td>Passed</td></tr>
            </tbody>
          </table>
          <i className="pn">1</i>
        </div>

        <div className="page">
          <h2>Telemetry & Contact Dynamics</h2>
          <svg viewBox="0 0 300 150">
            {bars.map((x, i) => (
              <g key={`bar-${x[0]}-${i}`}>
                <rect x={20 + i * 70} y={130 - x[1] * 3.4} width={44} height={x[1] * 3.4} fill={i === 3 ? '#1b1a18' : '#b9b3a6'} />
                <text x={42 + i * 70} y={144} textAnchor="middle" fontSize="8" fill="#555">{x[0]}</text>
              </g>
            ))}
            <line x1="10" x2="290" y1={130 - 85} y2={130 - 85} stroke="#a5532f" strokeDasharray="3 3" />
            <text x="290" y={130 - 88} textAnchor="end" fontSize="8" fill="#a5532f">Limit threshold</text>
          </svg>
          <p>Rigid body point cache baked without sub-step stability errors or numerical divergence.</p>
          <i className="pn">2</i>
        </div>
      </div>
    </div>
  )
}

/* 11. Spreadsheet / Excel Viewer with Formula Bar (VW.xls) */
export function XlsArtifactViewer() {
  const sheets = {
    Summary: [
      ['Metric', 'Target', 'Measured', 'Status'],
      ['Active Bodies', 773, 773, 'PASS'],
      ['Total Entities', 1544, 1544, 'PASS'],
      ['Boundary Containment', '100%', '100%', 'PASS'],
      ['Cache Duration', '25.0s', '25.0s', 'PASS'],
    ],
    Parameters: [
      ['Parameter', 'Value', 'Unit', 'Notes'],
      ['Gravity', -9.81, 'm/s²', 'Standard Earth'],
      ['Solver Substeps', 10, 'steps', 'Bullet rigid body'],
      ['Friction Coefficient', 0.55, 'coeff', 'PBR wood/metal'],
      ['Restitution', 0.15, 'coeff', 'Inelastic tumble'],
    ],
  }

  const [activeSheet, setActiveSheet] = useState('Summary')
  const [selectedCellFormula, setSelectedCellFormula] = useState('')
  const [selectedCoords, setSelectedCoords] = useState(null)

  const currentData = sheets[activeSheet] || []

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="fx">
        <span>fx</span>
        <code>{selectedCellFormula}</code>
      </div>

      <div className="xw">
        <table className="xt">
          <thead>
            <tr>
              <th></th>
              {'ABCD'.split('').map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {currentData.map((row, rIdx) => (
              <tr key={rIdx}>
                <th>{rIdx + 1}</th>
                {row.map((cell, cIdx) => {
                  const isFormula = Array.isArray(cell)
                  const displayVal = isFormula ? cell[0] : cell
                  const formulaVal = isFormula ? cell[1] : String(cell)
                  const isSel = selectedCoords && selectedCoords[0] === rIdx && selectedCoords[1] === cIdx
                  return (
                    <td
                      key={cIdx}
                      className={`${rIdx === 0 ? 'hd' : ''} ${isSel ? 'sel' : ''}`}
                      onClick={() => {
                        setSelectedCoords([rIdx, cIdx])
                        setSelectedCellFormula(formulaVal)
                      }}
                    >
                      {displayVal}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="sh">
        {Object.keys(sheets).map((s) => (
          <button
            key={s}
            type="button"
            className={activeSheet === s ? 'on' : ''}
            onClick={() => {
              setActiveSheet(s)
              setSelectedCoords(null)
              setSelectedCellFormula('')
            }}
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  )
}

/* 12. Slide Deck Viewer (VW.deck) */
export function DeckArtifactViewer() {
  const [currentSlide, setCurrentSlide] = useState(0)
  const slides = [
    <div className="sl c" key="slide-1">
      <h1>Classroom Roll Dynamics</h1>
      <p>360-degree physically driven tumble simulation</p>
    </div>,
    <div className="sl" key="slide-2">
      <h2>Simulation Highlights</h2>
      <div className="sm">
        <div>
          <b>773</b>
          <span>Rigid bodies</span>
        </div>
        <div>
          <b>600</b>
          <span>Frames</span>
        </div>
      </div>
    </div>,
    <div className="sl" key="slide-3">
      <h2>Kinematic Metrics</h2>
      <div className="sm">
        <div>
          <b>25.0 s</b>
          <span>Duration</span>
        </div>
        <div>
          <b>100%</b>
          <span>Containment</span>
        </div>
        <div>
          <b>0</b>
          <span>Hull leaks</span>
        </div>
      </div>
    </div>,
    <div className="sl" key="slide-4">
      <h2>Deliverables Summary</h2>
      <ul>
        <li>High-resolution Cycles animation (classroom_spin.mp4)</li>
        <li>Baked point cache Blender project (classroom_spin.blend)</li>
        <li>Interactive 3D viewport model (classroom_spin.glb)</li>
      </ul>
    </div>,
  ]

  const nextSlide = () => setCurrentSlide((s) => (s + 1) % slides.length)
  const prevSlide = () => setCurrentSlide((s) => (s - 1 + slides.length) % slides.length)

  useEffect(() => {
    const handleKey = (e) => {
      if (['INPUT', 'TEXTAREA'].includes(e.target?.tagName)) return
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault()
        e.stopPropagation()
        setCurrentSlide((s) => (s + (e.key === 'ArrowRight' ? 1 : -1) + slides.length) % slides.length)
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [slides.length])

  return (
    <div className="vstage">
      <div className="dm">{slides[currentSlide]}</div>

      <div className="ctrl">
        <button type="button" className="rb" onClick={prevSlide} aria-label="Previous slide">
          <Icon name="back" />
        </button>
        <span className="tm">{currentSlide + 1} / {slides.length}</span>
        <button type="button" className="rb" onClick={nextSlide} aria-label="Next slide">
          <Icon name="chev" />
        </button>
        <button
          type="button"
          className="rb"
          style={{ marginLeft: 'auto' }}
          onClick={(e) => {
            const stage = e.currentTarget.closest('.vstage')
            if (stage?.requestFullscreen) stage.requestFullscreen()
          }}
          aria-label="Fullscreen"
        >
          <Icon name="full" />
        </button>
      </div>

      <div className="strip">
        {slides.map((s, i) => (
          <button
            key={i}
            type="button"
            className={currentSlide === i ? 'on' : ''}
            onClick={() => setCurrentSlide(i)}
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  )
}

/* 13. Follow-up Run Settings Form (VW.form) */
export function FormArtifactViewer({ onSendToAgent }) {
  const [duration, setDuration] = useState(25.0)
  const [physicsMode, setPhysicsMode] = useState('Rigid Body')
  const [engine, setEngine] = useState('Cycles')
  const [compute, setCompute] = useState('Local')
  const [notes, setNotes] = useState('')

  const handleSend = () => {
    const prompt = `Run simulation with: ${duration.toFixed(1)}s duration, ${physicsMode.toLowerCase()}, ${engine} render, ${compute.toLowerCase()} compute.${notes ? ' ' + notes : ''}`
    onSendToAgent?.(prompt)
  }

  const handleReset = () => {
    setDuration(25.0)
    setPhysicsMode('Rigid Body')
    setEngine('Cycles')
    setCompute('Local')
    setNotes('')
  }

  return (
    <div className="formv">
      <h2>Simulation Parameters</h2>
      <p>Configure parameters for the next simulation run. Change anything, then send it to the agent.</p>

      <label>
        Simulation duration <output>{duration.toFixed(1)} s</output>
      </label>
      <input
        type="range"
        min="5"
        max="60"
        step="1"
        value={duration}
        onChange={(e) => setDuration(Number(e.target.value))}
      />

      <label>Physics engine mode</label>
      <div className="seg">
        {['Rigid Body', 'Soft Body', 'Coupled Multi-body'].map((opt, optIdx) => (
          <button
            key={`mode-${opt}-${optIdx}`}
            type="button"
            className={physicsMode === opt ? 'on' : ''}
            onClick={() => setPhysicsMode(opt)}
          >
            {opt}
          </button>
        ))}
      </div>

      <label>Render engine</label>
      <div className="seg">
        {['Cycles', 'Eevee'].map((opt, optIdx) => (
          <button
            key={`engine-${opt}-${optIdx}`}
            type="button"
            className={engine === opt ? 'on' : ''}
            onClick={() => setEngine(opt)}
          >
            {opt}
          </button>
        ))}
      </div>

      <label>Compute target</label>
      <div className="seg">
        {['Local', 'Cloud'].map((opt, optIdx) => (
          <button
            key={`comp-${opt}-${optIdx}`}
            type="button"
            className={compute === opt ? 'on' : ''}
            onClick={() => setCompute(opt)}
          >
            {opt}
          </button>
        ))}
      </div>

      <label>Notes</label>
      <textarea
        rows={3}
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        placeholder="e.g. increase floor friction, adjust lighting angle..."
      />

      <div className="acts">
        <button type="button" className="prim" onClick={handleSend}>
          Send to agent
        </button>
        <button type="button" onClick={handleReset}>
          Reset
        </button>
      </div>
    </div>
  )
}

/* Main Unified Artifact Detail Container (.pv) matching o5 Shape.html */
function buildReadableArtifactPaths(artifact, project, projectPath) {
  const name = artifact?.name || ''
  const rawPath = String(artifact?.path || name || '')
  const expBase = String(project?.experiment_path || projectPath || project?.project_path || project?.path || '').replace(/[/\\]+$/, '')
  const projBase = String(project?.project_path || projectPath || project?.path || '').replace(/[/\\]+$/, '')
  const isAbsolute = rawPath.includes(':') || rawPath.startsWith('/') || rawPath.startsWith('\\')

  const candidates = []
  const add = (p) => {
    if (!p || typeof p !== 'string') return
    const norm = p.replace(/\\/g, '/')
    if (!candidates.includes(norm)) candidates.push(norm)
  }

  if (rawPath) {
    if (isAbsolute) {
      add(rawPath)
    } else if (expBase) {
      const cleanRel = rawPath.replace(/^\.\//, '').replace(/^[/\\]+/, '')
      add(`${expBase}/${cleanRel}`)
    } else {
      add(rawPath)
    }
  }

  if (artifact?.relative_path && projBase) {
    add(`${projBase}/${String(artifact.relative_path).replace(/^[/\\]+/, '')}`)
  }

  if (expBase && name) {
    add(`${expBase}/${name}`)
    add(`${expBase}/artifacts/${name}`)
  }

  if (projBase && projBase !== expBase) {
    if (rawPath && !isAbsolute) {
      add(`${projBase}/${rawPath.replace(/^\.\//, '').replace(/^[/\\]+/, '')}`)
    }
    if (name) {
      add(`${projBase}/${name}`)
      add(`${projBase}/artifacts/${name}`)
    }
  }

  return candidates
}

export default function ArtifactDetailViewer({
  artifact,
  artifacts = [],
  project,
  projectPath,
  resolveMediaSrc,
  onBack,
  onExplore,
  onOpenMedia,
  onSendGuidance,
  panelMode,
  setPanelMode,
}) {
  const [activeTab, setActiveTab] = useState(0)
  const [copied, setCopied] = useState(false)
  const [fileText, setFileText] = useState(null)
  const [loadingFile, setLoadingFile] = useState(false)
  const [loadError, setLoadError] = useState(false)

  // Comparison State (v18)
  const [comparingWith, setComparingWith] = useState(null)
  const [isCompareMenuOpen, setIsCompareMenuOpen] = useState(false)
  const [isComparePlaying, setIsComparePlaying] = useState(true)
  const [compareTime, setCompareTime] = useState(0)
  const [compareDuration, setCompareDuration] = useState(5)
  const [compareSpeed, setCompareSpeed] = useState(1)
  const videoRef1 = useRef(null)
  const videoRef2 = useRef(null)

  const name = artifact?.name || ''
  const ext = name.split('.').pop()?.toLowerCase() || ''
  const effectiveBasePath = project?.experiment_path || projectPath || project?.project_path || project?.path
  const mediaVer = artifact?.mtime_ms || artifact?.mtime || undefined
  const src = resolveMediaSrc ? resolveMediaSrc(artifact?.path, effectiveBasePath, mediaVer) : artifact?.path

  const candidatePaths = useMemo(
    () => buildReadableArtifactPaths(artifact, project, projectPath),
    [artifact?.path, artifact?.name, artifact?.relative_path, project?.experiment_path, project?.project_path, project?.path, projectPath]
  )
  const fullPath = candidatePaths[0] || ''

  // Real disk file reader via Electron IPC
  useEffect(() => {
    let active = true
    setFileText(null)
    setLoadError(false)
    setActiveTab(0)
    setComparingWith(null)
    setIsCompareMenuOpen(false)

    const hasInline = typeof artifact?.content === 'string'

    if (candidatePaths.length === 0 || !window.api?.readFile) {
      setLoadingFile(false)
      if (hasInline) {
        setFileText(artifact.content)
      } else if (fullPath) {
        setLoadError(true)
      }
      return
    }

    setLoadingFile(true)
    const tryRead = async () => {
      try {
        for (const cand of candidatePaths) {
          if (!active) return
          try {
            const buf = await window.api.readFile(cand)
            if (!active) return
            if (buf) {
              setLoadingFile(false)
              setFileText(new TextDecoder('utf-8').decode(buf))
              return
            }
          } catch {}
        }
        if (!active) return
        setLoadingFile(false)
        if (hasInline) {
          setFileText(artifact.content)
        } else {
          setLoadError(true)
        }
      } catch (err) {
        if (!active) return
        setLoadingFile(false)
        console.error('Error reading file from disk:', err)
        if (hasInline) {
          setFileText(artifact.content)
        } else {
          setLoadError(true)
        }
      }
    }
    tryRead()

    return () => {
      active = false
    }
  }, [candidatePaths, fullPath, artifact?.content])

  const content = fileText !== null ? fileText : (typeof artifact?.content === 'string' ? artifact.content : '')

  // Determine kind matching o5 Shape.html
  const kind = useMemo(() => {
    if (!name) return 'file'
    if (name === 'world.xml' || (ext === 'xml' && name.includes('world')) || artifact?.kind === 'world' || artifact?.type === 'world') return 'world'
    if (['mp4', 'webm', 'mov', 'mkv', 'avi'].includes(ext)) return 'v'
    if (['glb', 'gltf', 'blend', 'obj', 'stl'].includes(ext)) return 'm'
    if (name === 'deceleration_curves.png' && !src) return 'p1'
    if (name === 'force_stroke.png' && !src) return 'p2'
    if (['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg', 'bmp', 'ico'].includes(ext)) return 'image'
    if (['html', 'htm'].includes(ext)) return 'html'
    if (['md', 'markdown', 'txt'].includes(ext)) return 'md'
    if (['json', 'jsonl', 'geojson'].includes(ext)) return 'json'
    if (['csv', 'tsv'].includes(ext)) return 'csv'
    if (ext === 'pdf') return 'pdf'
    if (['xlsx', 'xls'].includes(ext)) return 'xls'
    if (['pptx', 'ppt', 'deck'].includes(ext)) return 'deck'
    if (ext === 'form') return 'form'
    // All code and text files
    return 'code'
  }, [name, ext, src])

  const studioTarget = useMemo(() => {
    const toDiskPath = (value) => {
      if (typeof value !== 'string' || !value || /^media:\/\//i.test(value)) return null
      if (/^(?:[a-z]:[\\/]|\\\\|\/)/i.test(value)) return value
      if (!projectPath) return null
      return `${projectPath.replace(/[/\\]+$/, '')}/${value.replace(/^[/\\]+/, '')}`
    }
    const artifactPath = (extension) => {
      const match = artifacts.find((item) => {
        return [item?.name, item?.path].some(
          (candidate) => typeof candidate === 'string' && candidate.toLowerCase().endsWith(`.${extension}`)
        )
      })
      return match?.path || null
    }

    if (kind === 'world') {
      const blendPath = [project?.blend_path, project?.scene_path, artifactPath('blend')]
        .filter((candidate) => typeof candidate === 'string' && /\.blend$/i.test(candidate))
        .map(toDiskPath)
        .find(Boolean)
      if (blendPath) return blendPath

      const glbPath = [project?.glb_path, project?.scene_path, artifactPath('glb'), artifactPath('gltf')]
        .filter((candidate) => typeof candidate === 'string' && /\.(?:glb|gltf)$/i.test(candidate))
        .map(toDiskPath)
        .find(Boolean)
      return glbPath || null
    }

    if (kind === 'm' && ['blend', 'glb', 'gltf'].includes(ext)) {
      return toDiskPath(fullPath)
    }
    return null
  }, [kind, ext, fullPath, project, artifacts, projectPath])

  const tabs = useMemo(() => {
    if (kind === 'world' || kind === 'html' || kind === 'md') return ['Preview', 'Source']
    if (kind === 'json') return ['Tree', 'Raw']
    if (kind === 'csv') return ['Table', 'Raw']
    return []
  }, [kind])

  const typeLabel = useMemo(() => {
    const TY = {
      world: 'World',
      v: 'Video',
      p1: 'Chart',
      p2: 'Chart',
      m: '3D model',
      html: 'Interactive',
      csv: 'Data',
      md: 'Markdown',
      pdf: 'PDF',
      xls: 'Spreadsheet',
      deck: 'Slides',
      code: 'Code',
      json: 'JSON',
      form: 'Form',
      image: 'Image',
      file: 'File',
    }
    if (kind === 'code') {
      if (ext === 'py') return 'Python'
      if (ext === 'js' || ext === 'jsx') return 'JavaScript'
      if (ext === 'ts' || ext === 'tsx') return 'TypeScript'
      if (ext === 'sh' || ext === 'bash') return 'Shell'
      if (ext === 'css') return 'CSS'
      if (ext === 'json') return 'JSON'
      if (ext === 'yaml' || ext === 'yml') return 'YAML'
      if (ext === 'rs') return 'Rust'
      if (ext === 'go') return 'Go'
      if (ext === 'cpp' || ext === 'c') return 'C/C++'
      return 'Code'
    }
    return TY[kind] || 'File'
  }, [kind, ext])

  const metaText = useMemo(() => {
    return formatFileSize(artifact?.size, content)
  }, [artifact?.size, content])

  const handleCopy = () => {
    const textToCopy = content || artifact?.path || artifact?.name || ''
    try {
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(textToCopy).catch(() => {})
      }
    } catch (e) {
      console.error('Failed to copy to clipboard', e)
    }
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const handleDownload = () => {
    if (window.api?.openFile && fullPath) {
      window.api.openFile(fullPath)
    } else if (content) {
      const a = document.createElement('a')
      a.href = URL.createObjectURL(new Blob([content]))
      a.download = artifact.name
      a.click()
    }
  }

  // Determine if this item can be compared (v18)
  const cmpGroup = useMemo(() => {
    if (kind === 'v') return 'v'
    if (kind === 'p1' || kind === 'p2' || kind === 'image') return 'p'
    return null
  }, [kind])

  const compareCandidates = useMemo(() => {
    if (!cmpGroup || !Array.isArray(artifacts)) return []
    return artifacts.filter((a) => {
      if (a.name === artifact.name) return false
      const aExt = (a.name || '').split('.').pop()?.toLowerCase() || ''
      if (cmpGroup === 'v') {
        return ['mp4', 'webm', 'mov', 'mkv', 'avi'].includes(aExt)
      }
      if (cmpGroup === 'p') {
        return ['png', 'jpg', 'jpeg', 'webp', 'svg', 'gif'].includes(aExt) || a.name?.includes('curve') || a.name?.includes('stroke')
      }
      return false
    })
  }, [cmpGroup, artifacts, artifact.name])

  const canCompare = compareCandidates.length > 0

  const toggleComparePlay = () => {
    const v1 = videoRef1.current
    const v2 = videoRef2.current
    const shouldPlay = v1 ? v1.paused : !isComparePlaying
    setIsComparePlaying(shouldPlay)
    if (v1) shouldPlay ? v1.play().catch(() => {}) : v1.pause()
    if (v2) shouldPlay ? v2.play().catch(() => {}) : v2.pause()
  }

  const cycleCompareSpeed = () => {
    const speeds = [1, 0.5, 0.25, 2]
    const idx = speeds.indexOf(compareSpeed)
    const nextSpeed = speeds[(idx + 1) % speeds.length]
    setCompareSpeed(nextSpeed)
    if (videoRef1.current) videoRef1.current.playbackRate = nextSpeed
    if (videoRef2.current) videoRef2.current.playbackRate = nextSpeed
  }

  if (comparingWith) {
    const isVideoCompare = cmpGroup === 'v'
    const compSrc = resolveMediaSrc ? resolveMediaSrc(comparingWith.path, projectPath, comparingWith.mtime_ms || comparingWith.mtime) : comparingWith.path
    return (
      <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
        <div className="vh">
          <button
            type="button"
            className="vb"
            onClick={() => setComparingWith(null)}
            aria-label="Back to artifacts"
            title="Back to artifacts"
          >
            <Icon name="back" />
          </button>
          <div className="vt2">
            <b>Comparing</b>
            <span>{artifact.name} and {comparingWith.name}</span>
          </div>
          <div className="va">
            <button
              type="button"
              onClick={() => setPanelMode((m) => (m === 'max' ? 'wide' : 'max'))}
              aria-label="Expand"
              title={panelMode === 'max' ? 'Exit fullscreen' : 'Expand view'}
            >
              <Icon name="full" />
            </button>
            <button
              type="button"
              onClick={() => setComparingWith(null)}
              aria-label="Close"
              title="Close"
            >
              <Icon name="close" />
            </button>
          </div>
        </div>

        <div className="vbody">
          <div className="cmp">
            <div className="cp">
              <div className="med">
                {isVideoCompare ? (
                  <video
                    ref={videoRef1}
                    src={src}
                    autoPlay
                    loop
                    muted
                    playsInline
                    preload="metadata"
                    onPlay={() => setIsComparePlaying(true)}
                    onPause={() => setIsComparePlaying(false)}
                    onTimeUpdate={() => {
                      if (videoRef1.current) setCompareTime(videoRef1.current.currentTime)
                    }}
                    onLoadedMetadata={() => {
                      const d1 = videoRef1.current?.duration || 0
                      const d2 = videoRef2.current?.duration || 0
                      const m = Math.max(d1, d2)
                      if (m > 0 && Number.isFinite(m)) setCompareDuration(m)
                    }}
                  />
                ) : (
                  <img src={src} alt={artifact.name} />
                )}
              </div>
              <div className="cl">
                <b>{artifact.name}</b>
                <span>{typeLabel}</span>
              </div>
            </div>

            <div className="cp">
              <div className="med">
                {isVideoCompare ? (
                  <video
                    ref={videoRef2}
                    src={compSrc}
                    autoPlay
                    loop
                    muted
                    playsInline
                    preload="metadata"
                    onLoadedMetadata={() => {
                      const d1 = videoRef1.current?.duration || 0
                      const d2 = videoRef2.current?.duration || 0
                      const m = Math.max(d1, d2)
                      if (m > 0 && Number.isFinite(m)) setCompareDuration(m)
                    }}
                  />
                ) : (
                  <img src={compSrc} alt={comparingWith.name} />
                )}
              </div>
              <div className="cl">
                <b>{comparingWith.name}</b>
                <span>Comparison candidate</span>
              </div>
            </div>
          </div>

          {isVideoCompare && (
            <div className="ctrl cc3">
              <button
                type="button"
                className="rb"
                onClick={toggleComparePlay}
                aria-label={isComparePlaying ? 'Pause' : 'Play'}
              >
                <Icon name={isComparePlaying ? 'pause' : 'play'} />
              </button>
              <span className="tm">
                {compareTime.toFixed(2)} / {(compareDuration || 5).toFixed(2)} s
              </span>
              <input
                type="range"
                min={0}
                max={(compareDuration || 5) * 1000}
                value={compareTime * 1000}
                onChange={(e) => {
                  const val = Number(e.target.value) / 1000
                  setCompareTime(val)
                  if (videoRef1.current) videoRef1.current.currentTime = val
                  if (videoRef2.current) videoRef2.current.currentTime = val
                }}
                aria-label="Scrub video"
              />
              <button
                type="button"
                className="sp"
                onClick={cycleCompareSpeed}
                aria-label="Playback speed"
              >
                {compareSpeed}x
              </button>
            </div>
          )}
        </div>
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      {/* Unified Viewer Header (vh) matching o5 Shape.html */}
      <div className="vh">
        <button type="button" className="vb" onClick={onBack} aria-label="Back to artifacts" title="Back to artifacts">
          <Icon name="back" />
        </button>

        <div className="vt2">
          <b>{artifact.title || artifact.name}</b>
          <span>{artifact.title ? artifact.name : typeLabel}, {metaText}</span>
        </div>

        {tabs.length > 0 && (
          <div className="vtabs">
            {tabs.map((tab, idx) => (
              <button
                key={`vtab-${tab}-${idx}`}
                type="button"
                className={activeTab === idx ? 'on' : ''}
                onClick={() => setActiveTab(idx)}
              >
                {tab}
              </button>
            ))}
          </div>
        )}

        <div className="va">
          {canCompare && (
            <button
              type="button"
              data-a="cmp"
              onClick={(e) => {
                e.stopPropagation()
                setIsCompareMenuOpen((v) => !v)
              }}
              aria-label="Compare"
              title="Compare with another candidate"
            >
              <Icon name="split" />
            </button>
          )}
          {isCompareMenuOpen && (
            <div className="cm">
              <div className="ch2">Compare with</div>
              {compareCandidates.map((c, cIdx) => (
                <button
                  key={`cmp-${c.name || 'cand'}-${cIdx}`}
                  type="button"
                  onClick={() => {
                    setComparingWith(c)
                    setIsCompareMenuOpen(false)
                  }}
                >
                  <b>{c.title || c.name}</b>
                  <span>{c.title ? c.name : formatFileSize(c.size, c.content)}</span>
                </button>
              ))}
            </div>
          )}
          <button type="button" data-a="copy" onClick={handleCopy} aria-label="Copy" title="Copy">
            <Icon name={copied ? 'check' : 'copy'} />
          </button>
          <button type="button" data-a="dl" onClick={handleDownload} aria-label="Download" title="Download">
            <Icon name="dl" />
          </button>
          <button
            type="button"
            data-a="max"
            onClick={() => setPanelMode((m) => (m === 'max' ? 'wide' : 'max'))}
            aria-label="Expand"
            title={panelMode === 'max' ? 'Exit fullscreen' : 'Expand view'}
          >
            <Icon name="full" />
          </button>
          <button type="button" data-a="x" onClick={onBack} aria-label="Close" title="Close">
            <Icon name="close" />
          </button>
        </div>
      </div>

      {/* Dynamic Viewer Body based on type matching o5 Shape.html */}
      <div className="vbody">
        {loadingFile && fileText === null && !artifact?.content && !(kind === 'json' && artifact?.json) && !['v', 'm', 'image', 'p1', 'p2'].includes(kind) ? (
          <div className="empty" style={{ padding: '24px' }}>
            Loading {artifact.name}…
          </div>
        ) : loadError && fileText === null && !artifact?.content && !(kind === 'json' && artifact?.json) && ['code', 'html', 'md', 'json', 'csv', 'world', 'file'].includes(kind) ? (
          <div className="empty" style={{ padding: '24px' }}>
            Could not read <code>{artifact.name}</code> from disk. It may be a temporary scratch file or may have been moved.
          </div>
        ) : kind === 'world' ? (
          <WorldArtifactViewer
            artifact={artifact}
            xmlCode={content}
            activeTab={activeTab}
            onExplore={onExplore && studioTarget ? () => onExplore(studioTarget) : null}
          />
        ) : kind === 'v' ? (
          <VideoArtifactViewer
            artifact={artifact}
            src={src}
            onOpenDecelCurve={() => {}}
          />
        ) : kind === 'm' ? (
          <ThreeDArtifactViewer
            artifact={artifact}
            onExplore={onExplore && studioTarget ? () => onExplore(studioTarget) : null}
          />
        ) : kind === 'p2' ? (
          <ChartsArtifactViewer isForceStroke={true} />
        ) : kind === 'p1' ? (
          <ChartsArtifactViewer isForceStroke={false} />
        ) : kind === 'image' ? (
          <ImageArtifactViewer artifact={artifact} src={src} />
        ) : kind === 'code' ? (
          <CodeArtifactViewer code={content} lang={ext} />
        ) : kind === 'html' ? (
          <HtmlArtifactViewer code={content} activeTab={activeTab} />
        ) : kind === 'md' ? (
          <MarkdownArtifactViewer
            content={content}
            activeTab={activeTab}
            projectPath={effectiveBasePath}
            resolveMediaSrc={resolveMediaSrc}
            artifacts={artifacts}
            onOpenMedia={onOpenMedia}
          />
        ) : kind === 'json' ? (
          <JsonArtifactViewer content={content} json={artifact.json} activeTab={activeTab} />
        ) : kind === 'csv' ? (
          <CsvArtifactViewer content={content} activeTab={activeTab} />
        ) : kind === 'pdf' ? (
          <PdfArtifactViewer />
        ) : kind === 'xls' ? (
          <XlsArtifactViewer />
        ) : kind === 'deck' ? (
          <DeckArtifactViewer />
        ) : kind === 'form' ? (
          <FormArtifactViewer onSendToAgent={onSendGuidance} />
        ) : (
          <CodeArtifactViewer code={content} lang={ext} />
        )}
      </div>
    </div>
  )
}
