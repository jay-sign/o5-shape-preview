import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  AI_PROVIDERS,
  ANTIGRAVITY_EXTRA_MODELS,
  ANTIGRAVITY_PRIMARY_MODELS,
  CODEX_EFFORTS,
  CODEX_MODELS,
  DEFAULT_AI_CONFIG,
  GEMINI_WEB_MODELS,
  callBackendRpc,
} from '../../utils/aiConfig'
import AccountAvatar from './AccountAvatar'
import SettingsSelect from './SettingsSelect'
import './settings-view.css'

const WORKER_PY_CMD = 'python -m cloud_worker --tunnel'
const WORKER_DOCKER_CMD =
  'docker build -t o5-worker -f cloud_worker/Dockerfile . && docker run --gpus all -p 8420:8420 o5-worker'

const ALL_ANTIGRAVITY_OPTIONS = [
  ...ANTIGRAVITY_PRIMARY_MODELS.map((m) => {
    const shortEffort = m.note.split('·')[0].trim().replace(/\s*effort$/i, '')
    return {
      value: m.id,
      label: m.title,
      note: m.note,
      triggerLabel: `${m.title} · ${shortEffort}`,
    }
  }),
  ...ANTIGRAVITY_EXTRA_MODELS.map((m, idx) => ({
    value: m.id,
    label: m.title,
    note: m.note,
    triggerLabel: m.title === '4 Hydrogen' ? '4 Hydrogen · XHigh' : m.title,
    dividerBefore: idx === 1,
  })),
]

const CODEX_OPTIONS = CODEX_MODELS.map((m) => ({
  value: m.id,
  label: m.title,
  note: m.note,
  triggerLabel: m.title,
}))

const COMPUTE_POLICY_OPTIONS = [
  {
    value: 'device',
    label: 'On this device',
    note: 'Run locally using your machine GPU / CPU',
    triggerLabel: 'On this device',
  },
  {
    value: 'ask',
    label: 'Ask before cloud',
    note: 'Prompt before submitting heavy jobs to cloud',
    triggerLabel: 'Ask before cloud',
  },
  {
    value: 'cloud',
    label: 'Always use cloud',
    note: 'Send Blender, training, and heavy jobs automatically',
    triggerLabel: 'Always use cloud',
  },
]

const KAGGLE_ACCEL_OPTIONS = [
  {
    value: 'NvidiaTeslaT4',
    label: 'Tesla T4 x2',
    note: 'Dual 16 GB T4 GPUs (balanced)',
    triggerLabel: 'Tesla T4 x2',
  },
  {
    value: 'NvidiaTeslaP100',
    label: 'Tesla P100 (16 GB)',
    note: 'High FP64 single-GPU bandwidth',
    triggerLabel: 'Tesla P100 (16 GB)',
  },
]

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

function GeneralSection({ appInfo }) {
  return (
    <>
      <div className="st-head">
        <h1>General</h1>
      </div>

      <div className="st-section-label">
        <h2>Workspace</h2>
      </div>
      <div className="st-card">
        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Projects folder</div>
            <div className="st-row-desc">
              Where new 3D scenes, scripts, and experiment runs are saved by default.
            </div>
          </div>
          <div className="st-row-ctrl">
            <span className="st-path" title={appInfo?.projects_dir || ''}>
              {appInfo?.projects_dir || 'Default app data directory'}
            </span>
            <button
              type="button"
              className="st-btn"
              disabled={!appInfo?.projects_dir}
              onClick={() => window.api?.openFolder?.(appInfo.projects_dir)}
            >
              Open folder
            </button>
          </div>
        </div>

        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">App data &amp; credentials folder</div>
            <div className="st-row-desc">
              Local storage for signed-in accounts, model preferences, and compute setup.
            </div>
          </div>
          <div className="st-row-ctrl">
            <span className="st-path" title={appInfo?.data_dir || ''}>
              {appInfo?.data_dir || 'AppData'}
            </span>
            <button
              type="button"
              className="st-btn"
              disabled={!appInfo?.data_dir}
              onClick={() => window.api?.openFolder?.(appInfo.data_dir)}
            >
              Open folder
            </button>
          </div>
        </div>
      </div>

      <div className="st-section-label">
        <h2>Application</h2>
      </div>
      <div className="st-card">
        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Keyboard shortcuts</div>
            <div className="st-row-desc">
              Ctrl+B toggles the sidebar, Ctrl+, opens Settings, and Esc returns to the workspace.
            </div>
          </div>
          <div className="st-row-ctrl">
            <span className="st-tag">Ctrl+,</span>
          </div>
        </div>

        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Version</div>
            <div className="st-row-desc">o5 Shape desktop preview build.</div>
          </div>
          <div className="st-row-ctrl">
            <span className="st-meta">0.9.0-preview</span>
          </div>
        </div>
      </div>
    </>
  )
}

function ModelsSection({ aiConfig, onAiUpdated, onNavigateAccounts }) {
  const [savedFlag, setSavedFlag] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const savedTimerRef = useRef(null)

  const cur = aiConfig || DEFAULT_AI_CONFIG
  const provider = cur.client_type || 'ANTIGRAVITY'
  const accounts = cur.accounts || { ANTIGRAVITY: [], CODEX: [], 'GEMINI-WEB': [] }
  const activeAccounts = accounts[provider] || []
  const hasWebCookies = (accounts['GEMINI-WEB'] || []).some((a) => a && a.valid !== false)
  const codexCount = (accounts.CODEX || []).filter((a) => a && a.valid !== false).length

  const geminiWebOptions = useMemo(
    () =>
      GEMINI_WEB_MODELS.map((m, idx) => ({
        value: m.id,
        label: m.title,
        note: m.requiresAuth && !hasWebCookies ? 'Requires Google account' : m.note,
        triggerLabel: m.title,
        disabled: Boolean(m.requiresAuth && !hasWebCookies),
        dividerBefore: idx === 2,
      })),
    [hasWebCookies]
  )

  useEffect(() => {
    return () => {
      if (savedTimerRef.current) clearTimeout(savedTimerRef.current)
    }
  }, [])

  const applyPatch = async (patch) => {
    setErrorMsg('')
    try {
      const updated = await callBackendRpc('set_ai_config', patch, 10000)
      onAiUpdated?.(updated)
      setSavedFlag(true)
      if (savedTimerRef.current) clearTimeout(savedTimerRef.current)
      savedTimerRef.current = setTimeout(() => setSavedFlag(false), 1800)
    } catch (err) {
      setErrorMsg(err?.message || 'Could not update settings.')
    }
  }

  const currentModel =
    provider === 'ANTIGRAVITY'
      ? cur.antigravity?.model || cur.model || 'gemini-4-hydrogen-medium'
      : provider === 'CODEX'
      ? cur.codex?.model || 'gpt-6.2-sol'
      : cur.gemini_web?.model || 'auto'

  const primaryEmail =
    provider === 'GEMINI-WEB' && activeAccounts.length === 0
      ? 'Anonymous session (no sign-in required)'
      : activeAccounts.find((a) => a.primary)?.email ||
        activeAccounts[0]?.email ||
        'No account connected'

  return (
    <>
      <div className="st-head">
        <h1>Models</h1>
        {savedFlag && <span className="st-saved-note">Saved</span>}
      </div>

      <div className="st-section-label">
        <h2>AI configuration</h2>
      </div>
      <div className="st-card">
        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Default provider</div>
            <div className="st-row-desc">
              Choose which AI backend runs new chats and simulations.
            </div>
          </div>
          <div className="st-row-ctrl">
            <div className="st-pills" role="radiogroup" aria-label="Default provider">
              {AI_PROVIDERS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  role="radio"
                  aria-checked={provider === p.id}
                  className={provider === p.id ? 'on' : ''}
                  onClick={() => applyPatch({ client_type: p.id })}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {provider === 'CODEX' && codexCount === 0 && (
          <div className="st-note-row">
            <span>Codex requires a connected ChatGPT account before running jobs.</span>
            <button type="button" className="st-btn" onClick={onNavigateAccounts}>
              Go to Accounts
            </button>
          </div>
        )}

        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Model</div>
            <div className="st-row-desc">
              {provider === 'ANTIGRAVITY'
                ? 'Model tier and built-in thinking budget for Antigravity.'
                : provider === 'CODEX'
                ? 'Primary coding and simulation model for OpenAI Codex.'
                : 'Select anonymous tiers or cookie-gated tiers for Gemini Web.'}
            </div>
          </div>
          <div className="st-row-ctrl">
            {provider === 'ANTIGRAVITY' && (
              <SettingsSelect
                ariaLabel="Antigravity model"
                value={currentModel}
                options={ALL_ANTIGRAVITY_OPTIONS}
                onChange={(nextModel) =>
                  applyPatch({
                    client_type: 'ANTIGRAVITY',
                    model: nextModel,
                    antigravity: { model: nextModel },
                  })
                }
              />
            )}

            {provider === 'CODEX' && (
              <SettingsSelect
                ariaLabel="Codex model"
                value={currentModel}
                options={CODEX_OPTIONS}
                onChange={(nextModel) =>
                  applyPatch({
                    client_type: 'CODEX',
                    model: nextModel,
                    codex: { model: nextModel },
                  })
                }
              />
            )}

            {provider === 'GEMINI-WEB' && (
              <SettingsSelect
                ariaLabel="Gemini Web tier"
                value={currentModel}
                options={geminiWebOptions}
                onChange={(nextModel) =>
                  applyPatch({
                    client_type: 'GEMINI-WEB',
                    model: nextModel,
                    gemini_web: { model: nextModel },
                  })
                }
              />
            )}
          </div>
        </div>

        {provider === 'CODEX' && (
          <div className="st-row">
            <div className="st-row-copy">
              <div className="st-row-title">Reasoning effort</div>
              <div className="st-row-desc">
                Depth of reasoning applied to Codex simulation tasks.
              </div>
            </div>
            <div className="st-row-ctrl">
              <div className="st-pills" role="radiogroup" aria-label="Codex reasoning effort">
                {CODEX_EFFORTS.map((eff) => {
                  const active = (cur.codex?.reasoning_effort || 'medium') === eff.id
                  return (
                    <button
                      key={eff.id}
                      type="button"
                      role="radio"
                      aria-checked={active}
                      className={active ? 'on' : ''}
                      onClick={() =>
                        applyPatch({
                          client_type: 'CODEX',
                          codex: { reasoning_effort: eff.id },
                        })
                      }
                    >
                      {eff.label}
                    </button>
                  )
                })}
              </div>
            </div>
          </div>
        )}

        {provider === 'ANTIGRAVITY' && (
          <div className="st-row">
            <div className="st-row-copy">
              <div className="st-row-title">Automatic Gemini Web backup</div>
              <div className="st-row-desc">
                Fall back seamlessly to anonymous Gemini Web if Antigravity quota runs out.
              </div>
            </div>
            <div className="st-row-ctrl">
              <button
                type="button"
                className="st-sw"
                role="switch"
                aria-checked={cur.fallback_to_web !== false}
                aria-label="Automatic Gemini Web backup"
                onClick={() => applyPatch({ fallback_to_web: cur.fallback_to_web === false })}
              />
            </div>
          </div>
        )}

        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Active account</div>
            <div className="st-row-desc">{primaryEmail}</div>
          </div>
          <div className="st-row-ctrl">
            <button type="button" className="st-btn" onClick={onNavigateAccounts}>
              Manage accounts
            </button>
          </div>
        </div>
      </div>

      {errorMsg && (
        <div className="st-status bad" style={{ marginTop: 12 }}>
          {errorMsg}
        </div>
      )}
    </>
  )
}

function AccountsSection({ aiConfig, onAiUpdated }) {
  const [activeFlow, setActiveFlow] = useState(null) // { flowId, provider, authUrl }
  const [busy, setBusy] = useState('')
  const [showCookieForm, setShowCookieForm] = useState(false)
  const [cookieEmail, setCookieEmail] = useState('')
  const [cookieRaw, setCookieRaw] = useState('')
  const [statusByProv, setStatusByProv] = useState({})
  const flowRef = useRef(null)

  const cur = aiConfig || DEFAULT_AI_CONFIG
  const accounts = cur.accounts || { ANTIGRAVITY: [], CODEX: [], 'GEMINI-WEB': [] }

  const setProvStatus = (prov, kind, text) => {
    setStatusByProv((prev) => ({ ...prev, [prov]: text ? { kind, text } : null }))
  }

  useEffect(() => {
    const onAuthResult = (e) => {
      const data = e?.detail
      if (!data) return
      if (flowRef.current && data.flow_id && data.flow_id !== flowRef.current.flowId) {
        return
      }
      const prov = data.provider || flowRef.current?.provider || 'ANTIGRAVITY'
      flowRef.current = null
      setActiveFlow(null)
      if (data.ok && data.config) {
        onAiUpdated?.(data.config)
        setProvStatus(prov, 'ok', `Connected ${data.email}`)
      } else if (data.cancelled) {
        setProvStatus(prov, 'wait', 'Sign-in cancelled.')
      } else if (data.error) {
        setProvStatus(prov, 'bad', data.error)
      }
    }
    window.addEventListener('o5:provider-auth-result', onAuthResult)
    return () => {
      window.removeEventListener('o5:provider-auth-result', onAuthResult)
      if (flowRef.current?.flowId) {
        callBackendRpc('cancel_provider_auth', { flow_id: flowRef.current.flowId }, 4000).catch(() => {})
        flowRef.current = null
      }
    }
  }, [onAiUpdated])

  const startBrowserOAuth = async (provider) => {
    setProvStatus(provider, '', '')
    try {
      const res = await callBackendRpc('start_provider_auth', { provider, activate: false }, 15000)
      const flow = { flowId: res.flow_id, provider: res.provider, authUrl: res.auth_url }
      flowRef.current = flow
      setActiveFlow(flow)
      if (res.auth_url) {
        await window.api?.openUrl?.(res.auth_url)
      }
    } catch (err) {
      flowRef.current = null
      setActiveFlow(null)
      setProvStatus(provider, 'bad', err?.message || 'Could not start sign-in flow.')
    }
  }

  const cancelOAuth = async (provider) => {
    const fid = flowRef.current?.flowId
    flowRef.current = null
    setActiveFlow(null)
    try {
      if (fid) await callBackendRpc('cancel_provider_auth', { flow_id: fid }, 6000)
      setProvStatus(provider, 'wait', 'Sign-in cancelled.')
    } catch {}
  }

  const handleSetPrimary = async (provider, email) => {
    setProvStatus(provider, '', '')
    try {
      const updated = await callBackendRpc('set_active_provider_account', { provider, email }, 10000)
      onAiUpdated?.(updated)
      setProvStatus(provider, 'ok', `Primary account set to ${email}`)
    } catch (err) {
      setProvStatus(provider, 'bad', err?.message || 'Failed to update primary account.')
    }
  }

  const handleRemove = async (provider, email) => {
    setBusy(`rm:${provider}:${email}`)
    setProvStatus(provider, '', '')
    try {
      const res = await callBackendRpc('remove_provider_account', { provider, email }, 10000)
      if (res?.config) onAiUpdated?.(res.config)
      if (provider === 'GEMINI-WEB' && (accounts['GEMINI-WEB'] || []).length <= 1) {
        window.api?.clearGeminiWebLoginSession?.().catch(() => {})
      }
      setProvStatus(provider, 'ok', `Removed ${email}`)
    } catch (err) {
      setProvStatus(provider, 'bad', err?.message || 'Could not remove account.')
    } finally {
      setBusy('')
    }
  }

  const handleGeminiWindowLogin = async () => {
    if (!window.api?.captureGeminiWebLogin) {
      setShowCookieForm(true)
      setProvStatus('GEMINI-WEB', 'wait', 'Browser popup unavailable here — paste cookies below instead.')
      return
    }
    setBusy('web_login')
    setProvStatus('GEMINI-WEB', 'wait', 'Sign in inside the Google window to connect Gemini Web…')
    try {
      const cap = await window.api.captureGeminiWebLogin()
      if (!cap?.ok) {
        setProvStatus(
          'GEMINI-WEB',
          cap?.cancelled ? 'wait' : 'bad',
          cap?.cancelled ? 'Google sign-in window closed.' : cap?.error || 'Could not capture cookies.'
        )
        return
      }
      const res = await callBackendRpc(
        'submit_gemini_web_cookies',
        { cookies: cap.cookies, avatar_url: cap.avatarUrl || '', verify: true },
        25000
      )
      if (res?.config) onAiUpdated?.(res.config)
      setProvStatus('GEMINI-WEB', 'ok', `Connected ${res?.email || 'Google account'}`)
    } catch (err) {
      setProvStatus('GEMINI-WEB', 'bad', err?.message || 'Cookie verification failed.')
    } finally {
      setBusy('')
    }
  }

  const handleManualCookies = async () => {
    if (!cookieRaw.trim()) {
      setProvStatus('GEMINI-WEB', 'bad', 'Paste the Cookie header from gemini.google.com.')
      return
    }
    setBusy('cookies')
    setProvStatus('GEMINI-WEB', 'wait', 'Verifying Gemini Web cookies…')
    try {
      const res = await callBackendRpc(
        'submit_gemini_web_cookies',
        { cookies: cookieRaw.trim(), email: cookieEmail.trim(), verify: true },
        25000
      )
      if (res?.config) onAiUpdated?.(res.config)
      setCookieRaw('')
      setCookieEmail('')
      setShowCookieForm(false)
      setProvStatus('GEMINI-WEB', 'ok', `Connected ${res?.email || 'Google account'}`)
    } catch (err) {
      setProvStatus('GEMINI-WEB', 'bad', err?.message || 'Could not verify cookies.')
    } finally {
      setBusy('')
    }
  }

  const renderOAuthGroup = (provId, heading, hint, btnLabel) => {
    const list = accounts[provId] || []
    const isPending = activeFlow?.provider === provId
    const st = statusByProv[provId]
    return (
      <>
        <div className="st-section-label">
          <h2>{heading}</h2>
          <span>{hint}</span>
        </div>
        <div className="st-card">
          <div className="st-row">
            <div className="st-row-copy">
              <div className="st-row-title">
                {list.length > 0 ? `${list.length} connected account${list.length > 1 ? 's' : ''}` : 'No account connected'}
              </div>
              <div className="st-row-desc">
                {provId === 'ANTIGRAVITY'
                  ? 'Google OAuth powers Antigravity Hydrogen & Flash models.'
                  : 'OpenAI ChatGPT account enables Codex agent runs.'}
              </div>
            </div>
            <div className="st-row-ctrl">
              {isPending ? (
                <>
                  <span className="st-meta">Waiting for browser sign-in…</span>
                  {activeFlow?.authUrl && (
                    <button
                      type="button"
                      className="st-btn"
                      onClick={() => window.api?.openUrl?.(activeFlow.authUrl)}
                    >
                      Reopen
                    </button>
                  )}
                  <button type="button" className="st-btn" onClick={() => cancelOAuth(provId)}>
                    Cancel
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className="st-btn"
                  disabled={Boolean(activeFlow) || Boolean(busy)}
                  onClick={() => startBrowserOAuth(provId)}
                >
                  {btnLabel}
                </button>
              )}
            </div>
          </div>

          {list.map((acct) => (
            <div key={acct.filename || acct.email} className="st-row">
              <div className="st-acct-copy">
                <AccountAvatar
                  src={acct.avatar_url || ''}
                  email={acct.email}
                  name={acct.name || ''}
                  size={28}
                  signedIn={true}
                />
                <div className="st-row-copy">
                  <div className="st-row-title">{acct.email}</div>
                  <div className="st-row-desc">
                    {acct.plan_type ? `Plan: ${acct.plan_type}` : acct.primary ? 'Active primary account' : 'Secondary rotation account'}
                  </div>
                </div>
              </div>
              <div className="st-row-ctrl">
                {acct.primary ? (
                  <span className="st-tag ok">Primary</span>
                ) : (
                  <button
                    type="button"
                    className="st-btn"
                    disabled={Boolean(busy)}
                    onClick={() => handleSetPrimary(provId, acct.email)}
                  >
                    Set primary
                  </button>
                )}
                <button
                  type="button"
                  className="st-btn ghost danger"
                  disabled={Boolean(busy)}
                  onClick={() => handleRemove(provId, acct.email)}
                >
                  Remove
                </button>
              </div>
            </div>
          ))}

          {st && (
            <div className="st-note-row">
              <span className={`st-status ${st.kind}`}>{st.text}</span>
            </div>
          )}
        </div>
      </>
    )
  }

  const webList = accounts['GEMINI-WEB'] || []
  const webSt = statusByProv['GEMINI-WEB']

  return (
    <>
      <div className="st-head">
        <h1>Accounts</h1>
      </div>

      {renderOAuthGroup(
        'ANTIGRAVITY',
        'Antigravity',
        'Multiple accounts rotate automatically on quota limits',
        'Sign in with Google'
      )}

      {renderOAuthGroup(
        'CODEX',
        'Codex',
        'ChatGPT Plus / Pro / Team authentication',
        'Sign in with ChatGPT'
      )}

      <div className="st-section-label">
        <h2>Gemini Web</h2>
        <span>Optional — Auto and 4 Hydrogen work without signing in</span>
      </div>
      <div className="st-card">
        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Anonymous access</div>
            <div className="st-row-desc">
              Powers Auto and 4 Hydrogen generation out of the box with zero login.
            </div>
          </div>
          <div className="st-row-ctrl">
            <span className="st-tag ok">Ready</span>
          </div>
        </div>

        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Optional Google cookie session</div>
            <div className="st-row-desc">
              Connect a Google account to unlock 4 Neon, 4 Carbon, and web image generation.
            </div>
          </div>
          <div className="st-row-ctrl">
            <button
              type="button"
              className="st-btn ghost"
              onClick={() => setShowCookieForm((v) => !v)}
            >
              {showCookieForm ? 'Hide paste' : 'Paste cookies'}
            </button>
            <button
              type="button"
              className="st-btn"
              disabled={Boolean(busy)}
              onClick={handleGeminiWindowLogin}
            >
              {busy === 'web_login' ? 'Waiting…' : 'Connect Google Account'}
            </button>
          </div>
        </div>

        {showCookieForm && (
          <div className="st-drawer">
            <div className="st-field">
              <label htmlFor="st-cookie-email">Account label (optional)</label>
              <input
                id="st-cookie-email"
                type="text"
                className="st-in"
                placeholder="you@gmail.com"
                value={cookieEmail}
                onChange={(e) => setCookieEmail(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div className="st-field">
              <label htmlFor="st-cookie-raw">Cookie header from gemini.google.com</label>
              <textarea
                id="st-cookie-raw"
                className="st-in mono area"
                placeholder="__Secure-1PSID=...; __Secure-3PSID=..."
                value={cookieRaw}
                onChange={(e) => setCookieRaw(e.target.value)}
              />
            </div>
            <div className="st-drawer-foot">
              <span className="st-meta">Stored locally inside AppData credentials</span>
              <div className="st-row-ctrl">
                <button
                  type="button"
                  className="st-btn ghost"
                  onClick={() => setShowCookieForm(false)}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="st-btn pri"
                  disabled={busy === 'cookies'}
                  onClick={handleManualCookies}
                >
                  {busy === 'cookies' ? 'Verifying…' : 'Verify & Save'}
                </button>
              </div>
            </div>
          </div>
        )}

        {webList.map((acct) => (
          <div key={acct.filename || acct.email} className="st-row">
            <div className="st-acct-copy">
              <AccountAvatar
                src={acct.avatar_url || ''}
                email={acct.email}
                name={acct.name || ''}
                size={28}
                signedIn={true}
              />
              <div className="st-row-copy">
                <div className="st-row-title">{acct.email}</div>
                <div className="st-row-desc">Cookie session active for 4 Neon &amp; 4 Carbon</div>
              </div>
            </div>
            <div className="st-row-ctrl">
              <button
                type="button"
                className="st-btn ghost danger"
                disabled={Boolean(busy)}
                onClick={() => handleRemove('GEMINI-WEB', acct.email)}
              >
                Remove
              </button>
            </div>
          </div>
        ))}

        {webSt && (
          <div className="st-note-row">
            <span className={`st-status ${webSt.kind}`}>{webSt.text}</span>
          </div>
        )}
      </div>
    </>
  )
}

function ComputeSection({ computeConfig, pendingPolicy, onComputeUpdated }) {
  const [provider, setProvider] = useState(
    computeConfig?.active_provider === 'kaggle' ? 'kaggle' : 'remote'
  )
  const [expanded, setExpanded] = useState(Boolean(pendingPolicy))
  const [pairingOrUrl, setPairingOrUrl] = useState(computeConfig?.remote?.url || '')
  const [token, setToken] = useState('')
  const [showTokenInput, setShowTokenInput] = useState(false)
  const [kaggleUser, setKaggleUser] = useState(computeConfig?.kaggle?.username || '')
  const [kaggleKey, setKaggleKey] = useState('')
  const [kaggleAccel, setKaggleAccel] = useState(
    computeConfig?.kaggle?.accelerator || 'NvidiaTeslaT4'
  )
  const [jsonNote, setJsonNote] = useState('')
  const [busy, setBusy] = useState('')
  const [status, setStatus] = useState(null)
  const [verifiedKey, setVerifiedKey] = useState('')
  const [verifiedData, setVerifiedData] = useState(null)
  const [copiedCmd, setCopiedCmd] = useState('')
  const fileInputRef = useRef(null)

  useEffect(() => {
    if (!computeConfig) return
    if (computeConfig.active_provider === 'kaggle' || computeConfig.active_provider === 'remote') {
      setProvider(computeConfig.active_provider)
    }
    setPairingOrUrl(computeConfig?.remote?.url || '')
    setKaggleUser(computeConfig?.kaggle?.username || '')
    setKaggleAccel(computeConfig?.kaggle?.accelerator || 'NvidiaTeslaT4')
  }, [computeConfig])

  useEffect(() => {
    if (pendingPolicy) setExpanded(true)
  }, [pendingPolicy])

  const effectivePolicy = computeConfig?.configured ? computeConfig.policy || 'device' : 'device'
  const trimmedRemote = pairingOrUrl.trim()
  const isPairingCode = trimmedRemote.toLowerCase().startsWith('o5w://')
  const needsTokenField =
    !isPairingCode && (showTokenInput || Boolean(trimmedRemote) || Boolean(computeConfig?.remote?.has_token))

  const formKey = useMemo(() => {
    if (provider === 'remote') return `remote|${trimmedRemote}|${token.trim()}`
    return `kaggle|${kaggleUser.trim()}|${kaggleKey.trim()}|${kaggleAccel}`
  }, [provider, trimmedRemote, token, kaggleUser, kaggleKey, kaggleAccel])

  const handlePolicyChange = async (nextPolicy) => {
    if ((nextPolicy === 'ask' || nextPolicy === 'cloud') && !computeConfig?.configured) {
      setExpanded(true)
      setStatus({ ok: false, text: 'Connect a GPU worker or Kaggle account below to enable cloud runs.' })
      return
    }
    try {
      const saved = await callBackendRpc('set_compute_config', { policy: nextPolicy }, 10000)
      onComputeUpdated?.(saved)
    } catch (err) {
      setStatus({ ok: false, text: err?.message || 'Could not update compute policy.' })
    }
  }

  const parseKaggleJsonText = (rawText, sourceLabel) => {
    try {
      const data = JSON.parse(String(rawText || ''))
      if (data && typeof data === 'object' && data.username && data.key) {
        setKaggleUser(String(data.username).trim())
        setKaggleKey(String(data.key).trim())
        setJsonNote(
          sourceLabel
            ? `Loaded @${String(data.username).trim()} from ${sourceLabel}`
            : `Loaded @${String(data.username).trim()}`
        )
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
        setStatus({ ok: false, text: 'File is missing valid Kaggle username and key fields.' })
      }
    } catch {
      setStatus({ ok: false, text: 'Could not read selected file.' })
    }
  }

  const buildPayload = (includePolicy = false, healthResult = null) => {
    const out = { active_provider: provider }
    if (includePolicy) {
      const existing = computeConfig?.configured ? computeConfig?.policy : null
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
      if (healthResult?.label && !out.remote.label) out.remote.label = healthResult.label
      if (healthResult?.capabilities) out.remote.capabilities = healthResult.capabilities
    } else {
      out.kaggle = {
        username: kaggleUser.trim(),
        accelerator: kaggleAccel,
        ...(kaggleKey.trim() ? { key: kaggleKey.trim() } : {}),
      }
      if (healthResult?.user) out.kaggle.user_info = healthResult.user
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
      Boolean(computeConfig?.kaggle?.has_key) && kaggleUser.trim() === (computeConfig?.kaggle?.username || '')
    if (!kaggleKey.trim() && !hasSavedKey) return 'Enter your Kaggle API key or upload kaggle.json.'
    return null
  }

  const handleTest = async () => {
    const err = validateBeforeTest()
    if (err) {
      setStatus({ ok: false, text: err })
      return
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
      } else {
        setVerifiedKey('')
        setVerifiedData(null)
      }
    } catch (e) {
      setStatus({ ok: false, text: e?.message || 'Connection test failed.' })
    } finally {
      setBusy('')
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
          setBusy('')
          return
        }
        setVerifiedKey(formKey)
        setVerifiedData(healthRes)
      }
      const saved = await callBackendRpc('set_compute_config', buildPayload(true, healthRes))
      onComputeUpdated?.(saved)
      setExpanded(false)
      setStatus({ ok: true, text: `Saved: ${saved.summary || 'Connected'}` })
    } catch (e) {
      setStatus({ ok: false, text: e?.message || 'Could not save compute settings.' })
    } finally {
      setBusy('')
    }
  }

  const handleDisconnect = async () => {
    setBusy('disconnecting')
    try {
      const saved = await callBackendRpc('set_compute_config', { disconnect: true, provider: 'all' })
      onComputeUpdated?.({ ...saved, policy: 'device', configured: false })
      setExpanded(false)
      setStatus({ ok: true, text: 'Cloud compute disconnected.' })
    } catch (e) {
      setStatus({ ok: false, text: e?.message || 'Failed to disconnect provider.' })
    } finally {
      setBusy('')
    }
  }

  const copyCommand = async (id, text) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedCmd(id)
      setTimeout(() => setCopiedCmd((cur) => (cur === id ? '' : cur)), 1600)
    } catch {}
  }

  return (
    <>
      <div className="st-head">
        <h1>Compute</h1>
      </div>

      <div className="st-section-label">
        <h2>Cloud execution</h2>
      </div>
      <div className="st-card">
        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Default compute mode</div>
            <div className="st-row-desc">
              Where heavy Blender renders, training, and physics sweeps execute.
            </div>
          </div>
          <div className="st-row-ctrl">
            <SettingsSelect
              ariaLabel="Default compute mode"
              value={effectivePolicy}
              options={COMPUTE_POLICY_OPTIONS}
              onChange={(nextPolicy) => handlePolicyChange(nextPolicy)}
            />
          </div>
        </div>

        <div className="st-row">
          <div className="st-row-copy">
            <div className="st-row-title">Cloud backend</div>
            <div className="st-row-desc">
              {computeConfig?.configured
                ? computeConfig.summary || 'Connected'
                : 'Not configured — runs use local CPU/GPU'}
            </div>
          </div>
          <div className="st-row-ctrl">
            <div className="st-pills" role="tablist" aria-label="Compute backend">
              <button
                type="button"
                role="tab"
                aria-selected={provider === 'remote'}
                className={provider === 'remote' ? 'on' : ''}
                onClick={() => {
                  setProvider('remote')
                  setExpanded(true)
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
                  setExpanded(true)
                  setStatus(null)
                }}
              >
                Kaggle
              </button>
            </div>
            <button
              type="button"
              className="st-btn"
              onClick={() => setExpanded((v) => !v)}
            >
              {expanded ? 'Hide' : 'Configure'}
            </button>
          </div>
        </div>

        {expanded && (
          <div className="st-drawer">
            {provider === 'remote' ? (
              <>
                <div className="st-field">
                  <div className="st-field-top">
                    <label htmlFor="st-cs-pairing">Pairing code or URL</label>
                    {!isPairingCode && (
                      <button
                        type="button"
                        className="st-btn ghost"
                        onClick={() => setShowTokenInput((v) => !v)}
                      >
                        {needsTokenField ? 'Hide token' : 'Add bearer token'}
                      </button>
                    )}
                  </div>
                  <input
                    id="st-cs-pairing"
                    type="text"
                    className="st-in mono"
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

                {needsTokenField && (
                  <div className="st-field">
                    <label htmlFor="st-cs-token">Bearer token</label>
                    <input
                      id="st-cs-token"
                      type="password"
                      className="st-in mono"
                      autoComplete="off"
                      placeholder={
                        computeConfig?.remote?.has_token
                          ? `Saved (${computeConfig.remote.token_hint}) — leave blank to keep`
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
                  <summary style={{ fontSize: 12.5, color: '#98948b', cursor: 'pointer' }}>
                    How to start a worker on any GPU machine
                  </summary>
                  <div className="st-cmd-list" style={{ marginTop: 8 }}>
                    <div className="st-cmd">
                      <code>{WORKER_PY_CMD}</code>
                      <button type="button" className="st-btn" onClick={() => copyCommand('py', WORKER_PY_CMD)}>
                        {copiedCmd === 'py' ? 'Copied' : 'Copy'}
                      </button>
                    </div>
                    <div className="st-cmd">
                      <code>{WORKER_DOCKER_CMD}</code>
                      <button type="button" className="st-btn" onClick={() => copyCommand('dk', WORKER_DOCKER_CMD)}>
                        {copiedCmd === 'dk' ? 'Copied' : 'Copy'}
                      </button>
                    </div>
                  </div>
                </details>
              </>
            ) : (
              <>
                <div
                  className="st-drop"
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
                  <span>{jsonNote || 'Click or drop file to autofill'}</span>
                </div>

                <div className="st-two-col">
                  <div className="st-field">
                    <label htmlFor="st-kg-user">Username</label>
                    <input
                      id="st-kg-user"
                      type="text"
                      className="st-in"
                      placeholder="kaggle-username"
                      value={kaggleUser}
                      onChange={(e) => {
                        const v = e.target.value
                        if (!parseKaggleJsonText(v)) {
                          setKaggleUser(v)
                          setStatus(null)
                        }
                      }}
                    />
                  </div>
                  <div className="st-field">
                    <label htmlFor="st-kg-key">API Key</label>
                    <input
                      id="st-kg-key"
                      type="password"
                      className="st-in mono"
                      placeholder={
                        computeConfig?.kaggle?.has_key
                          ? `Saved (${computeConfig.kaggle.key_hint}) — leave blank to keep`
                          : 'KGAT_... or token'
                      }
                      value={kaggleKey}
                      onChange={(e) => {
                        const v = e.target.value
                        if (!parseKaggleJsonText(v)) {
                          setKaggleKey(v)
                          setStatus(null)
                        }
                      }}
                    />
                  </div>
                </div>

                <div className="st-row" style={{ padding: '8px 0 0', borderTop: '1px solid #1f1e1c' }}>
                  <div className="st-row-copy">
                    <div className="st-row-title">Accelerator</div>
                  </div>
                  <div className="st-row-ctrl">
                    <SettingsSelect
                      ariaLabel="Kaggle GPU accelerator"
                      value={kaggleAccel}
                      options={KAGGLE_ACCEL_OPTIONS}
                      onChange={(nextAccel) => setKaggleAccel(nextAccel)}
                    />
                  </div>
                </div>
              </>
            )}

            <div className="st-drawer-foot">
              <div>
                {computeConfig?.configured && (
                  <button
                    type="button"
                    className="st-btn ghost danger"
                    disabled={Boolean(busy)}
                    onClick={handleDisconnect}
                  >
                    {busy === 'disconnecting' ? 'Disconnecting…' : 'Disconnect'}
                  </button>
                )}
              </div>
              <div className="st-row-ctrl">
                <button
                  type="button"
                  className="st-btn"
                  disabled={Boolean(busy)}
                  onClick={handleTest}
                >
                  {busy === 'testing' ? 'Testing…' : 'Test'}
                </button>
                <button
                  type="button"
                  className="st-btn pri"
                  disabled={Boolean(busy)}
                  onClick={handleSave}
                >
                  {busy === 'saving' ? 'Connecting…' : 'Connect & Save'}
                </button>
              </div>
            </div>
          </div>
        )}

        {status && (
          <div className="st-note-row">
            <span className={`st-status ${status.ok ? 'ok' : 'bad'}`}>{status.text}</span>
          </div>
        )}
      </div>
    </>
  )
}

export default function SettingsView({
  section = 'models',
  aiConfig,
  computeConfig,
  pendingComputePolicy = null,
  appInfo = null,
  onSelectSection,
  onAiUpdated,
  onComputeUpdated,
}) {
  return (
    <div className="st-page" role="region" aria-label={`Settings — ${section}`}>
      <div className="st-inner">
        {section === 'general' && <GeneralSection appInfo={appInfo} />}
        {section === 'models' && (
          <ModelsSection
            aiConfig={aiConfig}
            onAiUpdated={onAiUpdated}
            onNavigateAccounts={() => onSelectSection?.('accounts')}
          />
        )}
        {section === 'accounts' && (
          <AccountsSection aiConfig={aiConfig} onAiUpdated={onAiUpdated} />
        )}
        {section === 'compute' && (
          <ComputeSection
            computeConfig={computeConfig}
            pendingPolicy={pendingComputePolicy}
            onComputeUpdated={onComputeUpdated}
          />
        )}
      </div>
    </div>
  )
}
