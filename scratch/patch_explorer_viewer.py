import pathlib

path = pathlib.Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\ExplorerViewer.jsx")
raw = path.read_text(encoding="utf-8")
crlf = "\r\n" in raw
sep = "\r\n" if crlf else "\n"

old_block = '''        } else if (msg.result?.ok && msg.result?.url) {
          setExplorerUrl(msg.result.url)
          // Keep smooth loading screen until iframe renders or fallback fires
          if (!fallbackTimerRef.current) {
            fallbackTimerRef.current = setTimeout(() => {
              if (mounted) setLoading(false)
            }, 5000)
          }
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
          setLoading(false)
        }
      }
    })()

    return () => {
      mounted = false
      cleanup()
      window.api?.send('stop_explorer', {})
    }
  }, [slug, blendPath])

  return (
    <div className="explorer-viewer-container">
      {/* Minimalist Floating Back Button */}
      <button
        className="explorer-back-btn"
        onClick={onBack}'''

new_block = '''        } else if (msg.result?.ok && msg.result?.url) {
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

          // Keep smooth loading screen until iframe renders or fallback fires
          if (!fallbackTimerRef.current) {
            fallbackTimerRef.current = setTimeout(() => {
              if (mounted) setLoading(false)
            }, 6000)
          }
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
          setLoading(false)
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
        onClick={handleBack}'''

norm_old = sep.join(old_block.splitlines())
norm_new = sep.join(new_block.splitlines())

assert norm_old in raw, "Old block not found in ExplorerViewer.jsx"
raw = raw.replace(norm_old, norm_new, 1)

# Also update the error back button to use handleBack
raw = raw.replace('onClick={onBack}>', 'onClick={handleBack}>')

path.write_text(raw, encoding="utf-8")
print("Successfully patched ExplorerViewer.jsx!")
