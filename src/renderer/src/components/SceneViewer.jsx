import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'

export default function SceneViewer({ glbPath, onBack }) {
  const containerRef = useRef(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [moveSpeed, setMoveSpeed] = useState(5)
  const [wireframe, setWireframe] = useState(false)
  const [showSettings, setShowSettings] = useState(false)

  const speedRef = useRef(moveSpeed)
  speedRef.current = moveSpeed
  const wireframeRef = useRef(wireframe)
  const prevWireframeRef = useRef(wireframe)
  const sceneRef = useRef(null)

  useEffect(() => {
    wireframeRef.current = wireframe
  }, [wireframe])

  useEffect(() => {
    const container = containerRef.current
    if (!container || !glbPath) return

    let raf
    let mounted = true
    let envTexture = null

    const disposeMaterial = (mat) => {
      if (!mat) return
      const texKeys = ['map', 'emissiveMap', 'roughnessMap', 'metalnessMap', 'normalMap', 'aoMap', 'bumpMap', 'alphaMap', 'lightMap', 'envMap']
      for (const key of texKeys) {
        if (mat[key] && typeof mat[key].dispose === 'function') {
          mat[key].dispose()
        }
      }
      if (typeof mat.dispose === 'function') mat.dispose()
    }

    const disposeObjectTree = (root) => {
      if (!root) return
      root.traverse((obj) => {
        if (obj.geometry && typeof obj.geometry.dispose === 'function') {
          obj.geometry.dispose()
        }
        if (obj.material) {
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
          mats.forEach(disposeMaterial)
        }
      })
    }

    const W = container.clientWidth
    const H = container.clientHeight

    // --- Renderer ---
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' })
    renderer.setSize(W, H)
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = THREE.PCFSoftShadowMap
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 0.85
    renderer.outputColorSpace = THREE.SRGBColorSpace
    container.appendChild(renderer.domElement)

    // --- Scene ---
    const scene = new THREE.Scene()
    sceneRef.current = scene
    scene.background = new THREE.Color(0x1e2024)

    // --- High-Quality PBR Environment Reflection ---
    try {
      const pmrem = new THREE.PMREMGenerator(renderer)
      pmrem.compileEquirectangularShader()
      const roomEnv = new RoomEnvironment()
      envTexture = pmrem.fromScene(roomEnv, 0.04).texture
      scene.environment = envTexture
      roomEnv.dispose()
      pmrem.dispose()
    } catch (e) {
      console.warn('Could not generate RoomEnvironment:', e)
    }

    // --- Camera ---
    const camera = new THREE.PerspectiveCamera(65, W / H, 0.05, 5000)
    camera.position.set(0, 2, 8)

    // --- Balanced Studio & Sun Lighting (Clean contrast, no overexposure) ---
    scene.add(new THREE.AmbientLight(0xffffff, 0.20))

    const hemi = new THREE.HemisphereLight(0xdce7f5, 0x222428, 0.40)
    scene.add(hemi)

    const sun = new THREE.DirectionalLight(0xfff6ea, 1.2)
    sun.position.set(20, 35, 25)
    sun.castShadow = true
    sun.shadow.mapSize.set(2048, 2048)
    sun.shadow.bias = -0.0002
    sun.shadow.normalBias = 0.02
    scene.add(sun)

    const fill = new THREE.DirectionalLight(0x8fa8cf, 0.25)
    fill.position.set(-20, 15, -20)
    scene.add(fill)

    // --- Controls state ---
    const keys = {}
    let dragging = false
    let yaw = 0, pitch = 0

    function onMouseDown(e) {
      if (e.button === 0) { dragging = true; e.preventDefault() }
    }
    function onMouseUp(e) {
      if (e.button === 0) dragging = false
    }
    function onMouseMove(e) {
      if (!dragging) return
      yaw   -= (e.movementX || 0) * 0.003
      pitch -= (e.movementY || 0) * 0.003
      pitch = Math.max(-1.5, Math.min(1.5, pitch))
      camera.quaternion.setFromEuler(new THREE.Euler(pitch, yaw, 0, 'YXZ'))
    }
    function onCtx(e) { e.preventDefault() }
    function onKeyDown(e) {
      keys[e.code] = true
      if (e.code === 'Space') e.preventDefault()
    }
    function onKeyUp(e) { keys[e.code] = false }
    function onWheel(e) {
      const d = e.deltaY > 0 ? -1 : 1
      speedRef.current = Math.max(1, Math.min(30, speedRef.current + d))
      setMoveSpeed(speedRef.current)
    }

    renderer.domElement.addEventListener('mousedown', onMouseDown)
    renderer.domElement.addEventListener('contextmenu', onCtx)
    document.addEventListener('mouseup', onMouseUp)
    document.addEventListener('mousemove', onMouseMove)
    window.addEventListener('keydown', onKeyDown)
    window.addEventListener('keyup', onKeyUp)
    window.addEventListener('wheel', onWheel, { passive: true })

    function onResize() {
      if (!container) return
      const w = container.clientWidth, h = container.clientHeight
      if (w <= 0 || h <= 0) return
      camera.aspect = w / h
      camera.updateProjectionMatrix()
      renderer.setSize(w, h)
    }
    window.addEventListener('resize', onResize)

    // --- Load model ---
    ;(async () => {
      try {
        setLoading(true)
        setError(null)

        const buffer = await window.api.readFile(glbPath)
        if (!buffer || !mounted) {
          if (mounted) setError('Failed to read GLB file')
          setLoading(false)
          return
        }

        const maxAniso = renderer.capabilities.getMaxAnisotropy?.() || 4
        const loader = new GLTFLoader()
        loader.parse(
          buffer.buffer || buffer,
          '',
          (gltf) => {
            if (!mounted) {
              disposeObjectTree(gltf?.scene)
              return
            }
            const model = gltf.scene
            scene.add(model)

            model.traverse((child) => {
              // Strip imported photometric lights from glTF to prevent 2000+ lux overexposure
              if (child.isLight) {
                child.visible = false
                child.intensity = 0
              }
              if (child.isMesh) {
                child.castShadow = true
                child.receiveShadow = true
                if (child.material) {
                  const mats = Array.isArray(child.material) ? child.material : [child.material]
                  for (const m of mats) {
                    if (m.map) {
                      m.map.colorSpace = THREE.SRGBColorSpace
                      m.map.anisotropy = maxAniso
                    }
                    if (m.emissiveMap) m.emissiveMap.colorSpace = THREE.SRGBColorSpace
                    if (m.roughnessMap) m.roughnessMap.colorSpace = THREE.NoColorSpace
                    if (m.metalnessMap) m.metalnessMap.colorSpace = THREE.NoColorSpace
                    if (m.normalMap) m.normalMap.colorSpace = THREE.NoColorSpace
                    m.side = THREE.DoubleSide
                    m.needsUpdate = true
                  }
                }
              }
            })

            // Auto-fit camera and dynamic shadow bounds
            const box = new THREE.Box3().setFromObject(model)
            const size = box.getSize(new THREE.Vector3())
            const center = box.getCenter(new THREE.Vector3())
            const maxDim = Math.max(size.x, size.y, size.z) || 5
            const dist = maxDim * 1.6

            camera.position.set(center.x + dist * 0.35, center.y + size.y * 0.4 + 1.2, center.z + dist)
            camera.lookAt(center)
            const e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ')
            yaw = e.y
            pitch = e.x

            // Fit shadow camera frustum precisely to model scale
            const d = Math.max(maxDim * 0.8, 5)
            sun.shadow.camera.left = -d
            sun.shadow.camera.right = d
            sun.shadow.camera.top = d
            sun.shadow.camera.bottom = -d
            sun.shadow.camera.near = 0.1
            sun.shadow.camera.far = maxDim * 5 + 50
            sun.shadow.camera.updateProjectionMatrix()

            sun.position.set(center.x + maxDim * 0.8, center.y + maxDim * 1.5, center.z + maxDim * 0.9)
            sun.target.position.copy(center)
            scene.add(sun.target)

            setLoading(false)
          },
          (parseErr) => {
            console.error('GLB parse error:', parseErr)
            if (mounted) { setError('Failed to parse GLB file'); setLoading(false) }
          }
        )
      } catch (err) {
        console.error('Load error:', err)
        if (mounted) { setError(err.message || 'Error loading model'); setLoading(false) }
      }
    })()

    // --- Render loop ---
    const fwd = new THREE.Vector3()
    const rt = new THREE.Vector3()
    let prev = performance.now()

    function tick(now) {
      raf = requestAnimationFrame(tick)
      const dt = Math.min((now - prev) / 1000, 0.1)
      prev = now

      const spd = speedRef.current * dt

      // Forward/back: fly in the direction you're looking (including up/down)
      camera.getWorldDirection(fwd)
      // Strafe: horizontal only
      rt.set(-fwd.z, 0, fwd.x).normalize()

      if (keys.KeyW) camera.position.addScaledVector(fwd, spd)
      if (keys.KeyS) camera.position.addScaledVector(fwd, -spd)
      if (keys.KeyD) camera.position.addScaledVector(rt, spd)
      if (keys.KeyA) camera.position.addScaledVector(rt, -spd)
      if (keys.Space) camera.position.y += spd
      if (keys.ShiftLeft || keys.ShiftRight) camera.position.y -= spd

      // Wireframe toggle (only on change)
      if (wireframeRef.current !== prevWireframeRef.current) {
        prevWireframeRef.current = wireframeRef.current
        scene.traverse((c) => {
          if (c.isMesh && c.material) {
            const mats = Array.isArray(c.material) ? c.material : [c.material]
            for (const m of mats) m.wireframe = wireframeRef.current
          }
        })
      }

      renderer.render(scene, camera)
    }
    raf = requestAnimationFrame(tick)

    // --- Cleanup ---
    return () => {
      mounted = false
      cancelAnimationFrame(raf)
      renderer.domElement.removeEventListener('mousedown', onMouseDown)
      renderer.domElement.removeEventListener('contextmenu', onCtx)
      document.removeEventListener('mouseup', onMouseUp)
      document.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('keydown', onKeyDown)
      window.removeEventListener('keyup', onKeyUp)
      window.removeEventListener('resize', onResize)
      window.removeEventListener('wheel', onWheel)
      disposeObjectTree(scene)
      if (envTexture && typeof envTexture.dispose === 'function') {
        envTexture.dispose()
      }
      scene.environment = null
      renderer.renderLists?.dispose?.()
      renderer.dispose()
      if (container.contains(renderer.domElement)) container.removeChild(renderer.domElement)
    }
  }, [glbPath])

  return (
    <div className="scene-viewer-container">
      <div ref={containerRef} className="scene-canvas-wrapper" />

      {loading && (
        <div className="viewer-overlay-message">
          <div className="viewer-spinner" />
          <span>Loading Environment...</span>
        </div>
      )}

      {error && (
        <div className="viewer-overlay-message error">
          <span>{error}</span>
          <button className="viewer-btn" onClick={onBack}>Back to Project</button>
        </div>
      )}

      {!loading && !error && (
        <div className="viewer-top-bar">
          <button className="viewer-btn-sm" onClick={onBack} aria-label="Back to Project">← Back</button>
          <div className="viewer-top-spacer" />
          <button className="viewer-btn-sm" onClick={() => setShowSettings(!showSettings)}>
            ⚙ Settings
          </button>
        </div>
      )}

      {!loading && !error && (
        <div className="viewer-hud-bar">
          <span>WASD Move</span>
          <span>Drag to Look</span>
          <span>Space↑ Shift↓</span>
          <span>Scroll Speed ({moveSpeed})</span>
        </div>
      )}

      {showSettings && !loading && !error && (
        <div className="viewer-settings-panel">
          <div className="control-group">
            <label>Speed ({moveSpeed}m/s)</label>
            <input
              type="range" min="1" max="30" value={moveSpeed}
              onChange={(e) => setMoveSpeed(Number(e.target.value))}
            />
          </div>
          <div className="control-group checkbox">
            <label>
              <input type="checkbox" checked={wireframe}
                onChange={(e) => setWireframe(e.target.checked)}
              />
              Wireframe
            </label>
          </div>
        </div>
      )}
    </div>
  )
}
