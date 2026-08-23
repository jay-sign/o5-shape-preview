import { useEffect, useState } from 'react'

const LOADING_MESSAGES = [
  "Warming up real-time rendering pipeline...",
  "Compiling shader graphs and materials...",
  "Parsing geometry hierarchies and instances...",
  "Evaluating terrain mesh and collision boundaries...",
  "Calculating indirect lighting and environment reflections...",
  "Amm, taking a moment longer than usual to build shaders...",
  "Loading high-detail procedural node networks...",
  "Calibrating camera optics and depth of field...",
  "Synchronizing assets with graphics engine...",
  "Generating real-time viewport cache...",
  "Almost ready, resolving light bounces...",
  "Unpacking geometry buffers for real-time streaming...",
  "Constructing spatial BVH tree for rendering...",
  "Amm, this scene has quite a bit of detail, assembling pieces...",
  "Finalizing ambient occlusion and screen-space shadows...",
  "Initializing live interactive camera controller...",
  "Optimizing render passes for smooth exploration...",
  "Baking procedural textures to memory...",
  "Just putting the finishing touches on the world lighting...",
  "Connecting render stream to live viewport...",
  "Tracing initial rays into the environment...",
  "Reconstructing atmospheric volume and fog...",
  "Amm, lots of procedural geometry here, crunching the vertices...",
  "Synthesizing material shaders across scene objects...",
  "Preparing interactive walkthrough session...",
  "Almost there, rendering the first frame...",
  "Fine-tuning exposure and color grading...",
  "Opening interactive viewport, one second...",
]

export default function ExplorerViewer({ project, onBack }) {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [explorerUrl, setExplorerUrl] = useState(null)
  const [statusMessage, setStatusMessage] = useState(LOADING_MESSAGES[0])

  const slug = project?.slug
  const prompt = project?.prompt || slug || ''

  useEffect(() => {
    let msgIdx = 0
    const msgInterval = setInterval(() => {
      msgIdx = (msgIdx + 1) % LOADING_MESSAGES.length
      setStatusMessage(LOADING_MESSAGES[msgIdx])
    }, 5500)
    return () => clearInterval(msgInterval)
  }, [])

  useEffect(() => {
    if (!window.api || !slug) return

    let mounted = true
    let reqId = null

    const cleanup = window.api.onBackendMessage((msg) => {
      if (!mounted) return

      if (msg.id && msg.id === reqId) {
        if (msg.error) {
          setError(msg.error)
          setLoading(false)
        } else if (msg.result?.ok && msg.result?.url) {
          setExplorerUrl(msg.result.url)
          setLoading(false)
        }
      }
    })

    ;(async () => {
      try {
        reqId = await window.api.send('start_explorer', { slug })
      } catch (err) {
        if (mounted) {
          setError(err.message || 'Failed to start explorer')
          setLoading(false)
        }
      }
    })()

    return () => {
      mounted = false
      cleanup()
      window.api?.send('stop_explorer', {})
    }
  }, [slug])

  return (
    <div className="explorer-viewer-container">
      {/* Minimalist Floating Back Button */}
      <button
        className="explorer-back-btn"
        onClick={onBack}
        title="Back to Project"
        aria-label="Back to Project"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M19 12H5" />
          <path d="M12 19l-7-7 7-7" />
        </svg>
      </button>

      <div className="explorer-iframe-wrapper">
        {loading && (
          <div className="viewer-overlay-message">
            <div className="viewer-spinner" />
            <span>{statusMessage}</span>
          </div>
        )}

        {error && (
          <div className="viewer-overlay-message error">
            <span style={{ color: '#ef4444', maxWidth: '500px', textAlign: 'center' }}>{error}</span>
            <button className="viewer-btn" style={{ marginTop: '16px', maxWidth: '200px' }} onClick={onBack}>
              Back to Project
            </button>
          </div>
        )}

        {explorerUrl && !error && (
          <iframe
            src={explorerUrl}
            allow="pointer-lock; fullscreen"
            className="explorer-iframe"
            title="Live 3D Explorer"
            onLoad={(e) => e.target.focus()}
          />
        )}
      </div>
    </div>
  )
}