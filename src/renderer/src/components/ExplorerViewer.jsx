import { useEffect, useState, useRef } from 'react'

export default function ExplorerViewer({ project, onBack }) {
  const [error, setError] = useState(null)
  const [explorerUrl, setExplorerUrl] = useState(null)

  const slug = project?.slug || project?.project_slug
  const blendPath = project?.blend_path || null

  useEffect(() => {
    if (!window.api || !slug) return

    let mounted = true
    let activeReqId = null

    const cleanup = window.api.onBackendMessage((msg) => {
      if (!mounted) return

      const matchesReq = activeReqId != null && msg.id === activeReqId
      const matchesSlug = (msg.slug && msg.slug === slug) || (msg.result?.slug && msg.result.slug === slug)

      if (matchesReq || matchesSlug) {
        if (msg.error) {
          setError(msg.error)
        } else if (msg.result?.ok && msg.result?.url) {
          const targetUrl = msg.result.url
          // Pre-flight health probe: ensure HTTP server answers before mounting iframe
          let attempts = 0
          const pollServer = async () => {
            while (mounted && attempts < 25) {
              attempts++
              try {
                const res = await fetch(targetUrl, { method: 'GET', cache: 'no-store' })
                if (res.ok && mounted) {
                  setExplorerUrl(targetUrl)
                  return
                }
              } catch (_) {
                // Wait briefly for HTTP server socket to be fully ready
              }
              await new Promise((r) => setTimeout(r, 150))
            }
            if (mounted) {
              setExplorerUrl(targetUrl)
            }
          }
          pollServer()
        }
      }
    })

    ;(async () => {
      try {
        const id = await window.api.send('start_explorer', { slug, blend_path: blendPath })
        if (mounted) {
          activeReqId = id
        }
      } catch (err) {
        if (mounted) {
          setError(err.message || 'Failed to start explorer')
        }
      }
    })()

    return () => {
      mounted = false
      cleanup()
    }
  }, [slug, blendPath])

  const handleBack = () => {
    window.api?.send('stop_explorer', {})
    onBack?.()
  }

  return (
    <div className="explorer-viewer-container">
      {/* Minimalist Floating Back Button */}
      <button
        className="explorer-back-btn"
        onClick={handleBack}
        title="Back to Project"
        aria-label="Back to Project"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M19 12H5" />
          <path d="M12 19l-7-7 7-7" />
        </svg>
      </button>

      <div className="explorer-iframe-wrapper">
        {explorerUrl && !error && (
          <iframe
            src={explorerUrl}
            allow="pointer-lock; fullscreen"
            className="explorer-iframe"
            title="Live 3D Explorer"
            onLoad={(e) => {
              try {
                e.target.focus()
              } catch (_) {}
            }}
          />
        )}

        {!explorerUrl && !error && (
          <div className="viewer-overlay-message" style={{ zIndex: 60, pointerEvents: 'none' }}>
            <div className="viewer-spinner" />
            <span>Connecting to 3D World...</span>
          </div>
        )}

        {error && (
          <div className="viewer-overlay-message error" style={{ zIndex: 70 }}>
            <span style={{ color: 'var(--red, #c4896a)', maxWidth: '500px', textAlign: 'center' }}>{error}</span>
            <button className="viewer-btn" style={{ marginTop: '16px', maxWidth: '200px' }} onClick={handleBack}>
              Back to Project
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
