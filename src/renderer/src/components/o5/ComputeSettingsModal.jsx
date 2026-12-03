import React, { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Icon } from './ToolIcon'

const WORKER_PY_CMD = 'python -m cloud_worker --tunnel'
const WORKER_DOCKER_CMD =
  'docker build -t o5-worker -f cloud_worker/Dockerfile . && docker run --gpus all -p 8420:8420 o5-worker'

function callBackendRpc(method, params = {}, timeoutMs = 25000) {
  return new Promise((resolve, reject) => {
    if (!window.api?.send || !window.api?.onBackendMessage) {
      reject(new Error('Desktop backend is not available'))
      return
    }
    let expectedId = null
    let settled = false
    const earlyMsgs = []

    const finish = (fn, val) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      unsub?.()
      fn(val)
    }

    const handleMsg = (msg) => {
      if (!msg || typeof msg.id !== 'number') return
      if (expectedId === null) {
        earlyMsgs.push(msg)
        return
      }
      if (msg.id !== expectedId) return
      if (msg.error) {
        const errText = typeof msg.error === 'string' ? msg.error : msg.error?.message || 'Request failed'
        finish(reject, new Error(errText))
      } else {
        finish(resolve, msg.result)
      }
    }

    const unsub = window.api.onBackendMessage(handleMsg)
    const timer = setTimeout(() => {
      finish(reject, new Error('Connection check timed out'))
    }, timeoutMs)

    window.api
      .send(method, params)
      .then((reqId) => {
        if (typeof reqId !== 'number' || reqId < 0) {
          finish(reject, new Error('Backend connection is offline'))
          return
        }
        expectedId = reqId
        const buffered = earlyMsgs.find((m) => m.id === expectedId)
        if (buffered) handleMsg(buffered)
      })
      .catch((err) => finish(reject, err))
  })
}

function formatHealthSummary(res, provider, fallbackUser) {
  if (!res || !res.ok) return res?.error || 'Connection failed'
  if (provider === 'kaggle') {
    const uname = res.username || fallbackUser
    return uname ? `Verified @${uname} on Kaggle` : 'Verified Kaggle credentials'
  }
  const caps = res.capabilities || {}
  const hw = caps.gpu || (caps.cpu_cores ? `${caps.cpu_cores} CPU threads` : '')
  const tools = [caps.blender && 'Blender', caps.mujoco && 'MuJoCo', caps.torch && 'PyTorch']
    .filter(Boolean)
    .join(', ')
  const parts = [res.label || 'Worker connected', hw, tools].filter(Boolean)
  return parts.join(' · ')
}

export default function ComputeSettingsModal({
  open,
  initialConfig,
  pendingPolicy,
  onClose,
  onSaved,
}) {
  const [provider, setProvider] = useState('remote')
  const [pairingOrUrl, setPairingOrUrl] = useState('')
  const [token, setToken] = useState('')
  const [forceTokenField, setForceTokenField] = useState(false)
  const [kaggleUser, setKaggleUser] = useState('')
  const [kaggleKey, setKaggleKey] = useState('')
  const [kaggleAccel, setKaggleAccel] = useState('NvidiaTeslaT4')
  const [jsonNote, setJsonNote] = useState('')
  const [busy, setBusy] = useState(null) // null | 'testing' | 'saving' | 'disconnecting'
  const [status, setStatus] = useState(null) // null | { ok: boolean, text: string }
  const [verifiedKey, setVerifiedKey] = useState('')
  const [verifiedData, setVerifiedData] = useState(null)
  const [copiedCmd, setCopiedCmd] = useState('')
  const fileInputRef = useRef(null)

  useEffect(() => {
    if (!open) return
    const active = initialConfig?.active_provider === 'kaggle' ? 'kaggle' : 'remote'
    setProvider(active)
    setPairingOrUrl(initialConfig?.remote?.url || '')
    setToken('')
    setForceTokenField(false)
    setKaggleUser(initialConfig?.kaggle?.username || '')
    setKaggleKey('')
    setKaggleAccel(initialConfig?.kaggle?.accelerator || 'NvidiaTeslaT4')
    setJsonNote('')
    setBusy(null)
    setStatus(null)
    setVerifiedKey('')
    setVerifiedData(null)
    setCopiedCmd('')
  }, [open, initialConfig])

  useEffect(() => {
    if (!open) return
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && !busy) {
        onClose?.()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, busy, onClose])

  const trimmedRemote = pairingOrUrl.trim()
  const isPairingCode = trimmedRemote.toLowerCase().startsWith('o5w://')
  const showTokenInput =
    !isPairingCode && (forceTokenField || Boolean(trimmedRemote) || Boolean(initialConfig?.remote?.has_token))

  const formKey = useMemo(() => {
    if (provider === 'remote') {
      return `remote|${trimmedRemote}|${token.trim()}`
    }
    return `kaggle|${kaggleUser.trim()}|${kaggleKey.trim()}|${kaggleAccel}`
  }, [provider, trimmedRemote, token, kaggleUser, kaggleKey, kaggleAccel])

  const buildPayload = (includePolicy = false, healthResult = null) => {
    const out = { active_provider: provider }
    if (includePolicy) {
      const existing = initialConfig?.configured ? initialConfig?.policy : null
      out.policy = pendingPolicy || (existing && existing !== 'device' ? existing : 'ask')
    }
    if (provider === 'remote') {
      if (isPairingCode) {
        out.remote = { pairing: trimmedRemote }
      } else {
        out.remote = {
          url: trimmedRemote,
          ...(token.trim() ? { token: token.trim() } : {}),
        }
      }
      if (healthResult?.label && !out.remote.label) {
        out.remote.label = healthResult.label
      }
      if (healthResult?.capabilities) {
        out.remote.capabilities = healthResult.capabilities
      }
    } else {
      out.kaggle = {
        username: kaggleUser.trim(),
        accelerator: kaggleAccel,
        ...(kaggleKey.trim() ? { key: kaggleKey.trim() } : {}),
      }
      if (healthResult?.user) {
        out.kaggle.user_info = healthResult.user
      }
    }
    return out
  }

  const validateBeforeTest = () => {
    if (provider === 'remote') {
      if (!trimmedRemote) return 'Enter an o5w:// pairing code or server URL.'
      if (!isPairingCode && !/^https?:\/\//i.test(trimmedRemote)) {
        return 'Server URL must start with http:// or https://.'
      }
      return null
    }
    if (!kaggleUser.trim()) return 'Enter your Kaggle username or upload kaggle.json.'
    const hasSavedKey =
      Boolean(initialConfig?.kaggle?.has_key) && kaggleUser.trim() === (initialConfig?.kaggle?.username || '')
    if (!kaggleKey.trim() && !hasSavedKey) {
      return 'Enter your Kaggle API key or upload kaggle.json.'
    }
    return null
  }

  const parseKaggleJsonText = (rawText, sourceLabel) => {
    try {
      const data = JSON.parse(String(rawText || ''))
      if (data && typeof data === 'object' && data.username && data.key) {
        setKaggleUser(String(data.username).trim())
        setKaggleKey(String(data.key).trim())
        setJsonNote(sourceLabel ? `Loaded @${String(data.username).trim()} from ${sourceLabel}` : `Loaded @${String(data.username).trim()}`)
        setStatus(null)
        setVerifiedKey('')
        return true
      }
    } catch {}
    return false
  }

  const handleKaggleFile = async (file) => {
    if (!file) return
    try {
      const text = await file.text()
      if (!parseKaggleJsonText(text, file.name)) {
        setStatus({ ok: false, text: 'Selected file does not contain valid Kaggle username and key fields.' })
      }
    } catch {
      setStatus({ ok: false, text: 'Could not read selected file.' })
    }
  }

  const handleTest = async () => {
    const err = validateBeforeTest()
    if (err) {
      setStatus({ ok: false, text: err })
      return null
    }
    setBusy('testing')
    setStatus(null)
    try {
      const res = await callBackendRpc('test_compute_connection', buildPayload(false))
      const text = formatHealthSummary(res, provider, kaggleUser.trim())
      setStatus({ ok: Boolean(res?.ok), text })
      if (res?.ok) {
        setVerifiedKey(formKey)
        setVerifiedData(res)
        return res
      }
      setVerifiedKey('')
      setVerifiedData(null)
      return null
    } catch (e) {
      setStatus({ ok: false, text: e?.message || 'Connection test failed.' })
      setVerifiedKey('')
      setVerifiedData(null)
      return null
    } finally {
      setBusy(null)
    }
  }

  const handleSave = async () => {
    const err = validateBeforeTest()
    if (err) {
      setStatus({ ok: false, text: err })
      return
    }
    setBusy('saving')
    try {
      let healthRes = verifiedKey === formKey ? verifiedData : null
      if (!healthRes) {
        healthRes = await callBackendRpc('test_compute_connection', buildPayload(false))
        const text = formatHealthSummary(healthRes, provider, kaggleUser.trim())
        setStatus({ ok: Boolean(healthRes?.ok), text })
        if (!healthRes?.ok) {
          setBusy(null)
          return
        }
        setVerifiedKey(formKey)
        setVerifiedData(healthRes)
      }

      const saved = await callBackendRpc('set_compute_config', buildPayload(true, healthRes))
      const effectivePolicy = saved?.configured ? saved.policy || 'ask' : 'device'
      try {
        localStorage.setItem('o5_compute_policy', effectivePolicy)
      } catch {}
      const normalized = { ...saved, policy: effectivePolicy }
      window.__o5ComputeConfig = normalized
      window.dispatchEvent(new CustomEvent('o5:compute-updated', { detail: normalized }))
      onSaved?.(normalized)
      onClose?.()
    } catch (e) {
      setStatus({ ok: false, text: e?.message || 'Could not save compute configuration.' })
    } finally {
      setBusy(null)
    }
  }

  const handleDisconnect = async () => {
    setBusy('disconnecting')
    try {
      const saved = await callBackendRpc('set_compute_config', { disconnect: true, provider: 'all' })
      try {
        localStorage.setItem('o5_compute_policy', 'device')
      } catch {}
      const normalized = { ...saved, policy: 'device', configured: false }
      window.__o5ComputeConfig = normalized
      window.dispatchEvent(new CustomEvent('o5:compute-updated', { detail: normalized }))
      onSaved?.(normalized)
      onClose?.()
    } catch (e) {
      setStatus({ ok: false, text: e?.message || 'Failed to disconnect provider.' })
    } finally {
      setBusy(null)
    }
  }

  const copyCommand = async (id, text) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedCmd(id)
      setTimeout(() => setCopiedCmd((cur) => (cur === id ? '' : cur)), 1600)
    } catch {}
  }

  if (!open) return null

  const subtitle = pendingPolicy
    ? 'Connect your GPU server or Kaggle account to enable cloud runs.'
    : initialConfig?.configured
      ? `Active: ${initialConfig.summary}`
      : 'Choose where heavy renders and physics sweeps run.'

  return createPortal(
    <div
      className="cs-ov"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !busy) onClose?.()
      }}
    >
      <div className="cs-dlg" role="dialog" aria-modal="true" aria-labelledby="cs-title">
        <div className="cs-head">
          <div>
            <h2 id="cs-title">Cloud compute</h2>
            <p>{subtitle}</p>
          </div>
          <button
            type="button"
            className="cs-x"
            onClick={() => !busy && onClose?.()}
            aria-label="Close compute settings"
          >
            <Icon name="close" />
          </button>
        </div>

        <div className="cs-seg" role="tablist" aria-label="Compute provider">
          <button
            type="button"
            role="tab"
            aria-selected={provider === 'remote'}
            className={provider === 'remote' ? 'on' : ''}
            onClick={() => {
              setProvider('remote')
              setStatus(null)
            }}
          >
            Own Server
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={provider === 'kaggle'}
            className={provider === 'kaggle' ? 'on' : ''}
            onClick={() => {
              setProvider('kaggle')
              setStatus(null)
            }}
          >
            Kaggle
          </button>
        </div>

        {provider === 'remote' ? (
          <div className="cs-body">
            <div className="cs-field">
              <div className="cs-lrow">
                <label htmlFor="cs-pairing">Pairing code or URL</label>
                {!isPairingCode && (
                  <button
                    type="button"
                    className="cs-link"
                    onClick={() => setForceTokenField((v) => !v)}
                  >
                    {showTokenInput ? 'Hide token field' : 'Enter token separately'}
                  </button>
                )}
              </div>
              <input
                id="cs-pairing"
                type="text"
                className="cs-in cs-mono"
                spellCheck={false}
                autoComplete="off"
                placeholder="o5w://... or https://your-gpu-host:8765"
                value={pairingOrUrl}
                onChange={(e) => {
                  setPairingOrUrl(e.target.value)
                  setStatus(null)
                }}
              />
            </div>

            {showTokenInput && (
              <div className="cs-field">
                <label htmlFor="cs-token">Bearer token</label>
                <input
                  id="cs-token"
                  type="password"
                  className="cs-in cs-mono"
                  autoComplete="off"
                  placeholder={
                    initialConfig?.remote?.has_token
                      ? `Saved (${initialConfig.remote.token_hint}) — leave blank to keep`
                      : 'Optional worker secret token'
                  }
                  value={token}
                  onChange={(e) => {
                    setToken(e.target.value)
                    setStatus(null)
                  }}
                />
              </div>
            )}

            <details className="cs-help">
              <summary>How to start a worker on any GPU machine</summary>
              <div className="cs-help-in">
                <div className="cs-cmd-block">
                  <span>Python + automatic tunnel (works in Colab or any Linux/Windows GPU box)</span>
                  <div className="cs-cmd">
                    <code>{WORKER_PY_CMD}</code>
                    <button type="button" onClick={() => copyCommand('py', WORKER_PY_CMD)}>
                      {copiedCmd === 'py' ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                </div>
                <div className="cs-cmd-block">
                  <span>Docker GPU worker (or run notebooks/o5_shape_worker.ipynb)</span>
                  <div className="cs-cmd">
                    <code>{WORKER_DOCKER_CMD}</code>
                    <button type="button" onClick={() => copyCommand('dk', WORKER_DOCKER_CMD)}>
                      {copiedCmd === 'dk' ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                </div>
              </div>
            </details>
          </div>
        ) : (
          <div className="cs-body">
            <div
              className="cs-drop"
              role="button"
              tabIndex={0}
              onClick={() => fileInputRef.current?.click()}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  fileInputRef.current?.click()
                }
              }}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                const f = e.dataTransfer?.files?.[0]
                if (f) handleKaggleFile(f)
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".json,application/json"
                style={{ display: 'none' }}
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) handleKaggleFile(f)
                  e.target.value = ''
                }}
              />
              <b>Import kaggle.json</b>
              <span>{jsonNote || 'Drop file or click to autofill username and API token'}</span>
            </div>

            <div className="cs-grid">
              <div className="cs-field">
                <label htmlFor="cs-kg-user">Username</label>
                <input
                  id="cs-kg-user"
                  type="text"
                  className="cs-in"
                  spellCheck={false}
                  autoComplete="off"
                  placeholder="kaggle-username"
                  value={kaggleUser}
                  onChange={(e) => {
                    const val = e.target.value
                    if (!parseKaggleJsonText(val)) {
                      setKaggleUser(val)
                      setStatus(null)
                    }
                  }}
                />
              </div>
              <div className="cs-field">
                <label htmlFor="cs-kg-key">API Key</label>
                <input
                  id="cs-kg-key"
                  type="password"
                  className="cs-in cs-mono"
                  autoComplete="off"
                  placeholder={
                    initialConfig?.kaggle?.has_key
                      ? `Saved (${initialConfig.kaggle.key_hint}) — leave blank to keep`
                      : 'KGAT_... or token'
                  }
                  value={kaggleKey}
                  onChange={(e) => {
                    const val = e.target.value
                    if (!parseKaggleJsonText(val)) {
                      setKaggleKey(val)
                      setStatus(null)
                    }
                  }}
                />
              </div>
            </div>

            <div className="cs-field">
              <label>Accelerator</label>
              <div className="cs-acc" role="radiogroup" aria-label="Kaggle GPU accelerator">
                {[
                  { id: 'NvidiaTeslaT4', title: 'Tesla T4 x2', sub: 'Dual GPU · General & RL' },
                  { id: 'NvidiaTeslaP100', title: 'Tesla P100', sub: '16 GB VRAM · Fast startup' },
                ].map((acc) => (
                  <button
                    key={acc.id}
                    type="button"
                    role="radio"
                    aria-checked={kaggleAccel === acc.id}
                    className={kaggleAccel === acc.id ? 'on' : ''}
                    onClick={() => setKaggleAccel(acc.id)}
                  >
                    <b>{acc.title}</b>
                    <span>{acc.sub}</span>
                  </button>
                ))}
              </div>
              <p style={{ margin: '8px 0 0', fontSize: 11.5, lineHeight: 1.45, color: 'var(--mut)' }}>
                Note: Blender/MuJoCo runs on Kaggle require account phone verification for outbound pip installs; NumPy/PyTorch runs work offline.
              </p>
            </div>
          </div>
        )}

        {(busy === 'testing' || status) && (
          <div className={`cs-status ${busy === 'testing' ? 'wait' : status?.ok ? 'ok' : 'bad'}`}>
            {busy === 'testing' ? 'Checking connection…' : status?.text}
          </div>
        )}

        <div className="cs-foot">
          <div>
            {initialConfig?.configured && (
              <button
                type="button"
                className="cs-disc"
                disabled={Boolean(busy)}
                onClick={handleDisconnect}
              >
                {busy === 'disconnecting' ? 'Disconnecting…' : 'Disconnect'}
              </button>
            )}
          </div>
          <div className="cs-acts">
            <button
              type="button"
              className="cs-btn"
              disabled={Boolean(busy)}
              onClick={handleTest}
            >
              {busy === 'testing' ? 'Testing…' : 'Test'}
            </button>
            <button
              type="button"
              className="cs-btn pri"
              disabled={Boolean(busy)}
              onClick={handleSave}
            >
              {busy === 'saving'
                ? 'Connecting…'
                : verifiedKey === formKey && verifiedKey
                  ? pendingPolicy
                    ? 'Save & Enable'
                    : 'Save'
                  : pendingPolicy
                    ? 'Connect & Enable'
                    : 'Connect & Save'}
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  )
}
