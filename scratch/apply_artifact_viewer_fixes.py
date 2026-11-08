file_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\ArtifactViewer.jsx'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Add drawWorld right after drawPod
target_drawpod_end = """  ctx.stroke()
}"""
# Let's find drawPod end
pos = content.find('function drawPod')
end_pos = content.find('\n}\n', pos) + 3

draw_world_func = """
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
"""

content = content[:end_pos] + draw_world_func + content[end_pos:]

# 2. Add WorldArtifactViewer component
world_viewer_component = """
const DEFAULT_WORLD_XML = `<mujoco model="two_story_tower">
  <option gravity="0 0 -9.81" timestep="0.002"/>
  <asset>
    <material name="concrete" rgba="0.62 0.6 0.57 1"/>
    <material name="ground" rgba="0.2 0.2 0.19 1"/>
  </asset>
  <worldbody>
    <geom name="ground" type="plane" size="20 20 0.1" material="ground"/>
    <body name="tower" pos="0 0 3.1">
      <geom name="walls" type="box" size="3 2.2 3.1" material="concrete"/>
      <geom name="roof_ledge" type="box" size="3.1 2.3 0.1" pos="0 0 3.1" material="concrete"/>
    </body>
  </worldbody>
</mujoco>`

export function WorldArtifactViewer({ artifact, xmlCode = '', activeTab = 0, onExplore }) {
  const canvasRef = useRef(null)
  const [autoRotate, setAutoRotate] = useState(true)
  const orientationRef = useRef({ a: 0.6, tl: 0.45, S: 150 })
  const dragRef = useRef({ dragging: false, dx: 0, dy: 0 })

  const rawXml = xmlCode || DEFAULT_WORLD_XML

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
  }

  const bodyCount = (rawXml.match(/<body\\b/g) || []).length || 14
  const matCount = (rawXml.match(/<material\\b/g) || []).length || 2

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
"""

pos_td = content.find('export function ThreeDArtifactViewer(')
content = content[:pos_td] + world_viewer_component + '\n' + content[pos_td:]

# 3. Add kind === 'world' to ArtifactDetailViewer kind logic
target_kind = "    if (['mp4', 'webm', 'mov', 'mkv', 'avi'].includes(ext)) return 'v'"
repl_kind = "    if (name === 'world.xml' || (ext === 'xml' && name.includes('world')) || artifact?.kind === 'world' || artifact?.type === 'world') return 'world'\n    if (['mp4', 'webm', 'mov', 'mkv', 'avi'].includes(ext)) return 'v'"
assert target_kind in content, "target_kind not found"
content = content.replace(target_kind, repl_kind, 1)

# 4. Add kind === 'world' to tabs
target_tabs = "    if (kind === 'html' || kind === 'md') return ['Preview', 'Source']"
repl_tabs = "    if (kind === 'world' || kind === 'html' || kind === 'md') return ['Preview', 'Source']"
assert target_tabs in content, "target_tabs not found"
content = content.replace(target_tabs, repl_tabs, 1)

# 5. Add world to typeLabel
target_ty = "    const TY = {\n      v: 'Video',"
repl_ty = "    const TY = {\n      world: 'World',\n      v: 'Video',"
assert target_ty in content, "target_ty not found"
content = content.replace(target_ty, repl_ty, 1)

# 6. Add WorldArtifactViewer in vbody
target_vbody = "      <div className=\"vbody\">\n        {kind === 'v' ? ("
repl_vbody = """      <div className="vbody">
        {kind === 'world' ? (
          <WorldArtifactViewer
            artifact={artifact}
            xmlCode={content}
            activeTab={activeTab}
            onExplore={onExplore ? () => onExplore(src) : null}
          />
        ) : kind === 'v' ? ("""
assert target_vbody in content, "target_vbody not found"
content = content.replace(target_vbody, repl_vbody, 1)

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Successfully applied ArtifactViewer.jsx fixes!")
