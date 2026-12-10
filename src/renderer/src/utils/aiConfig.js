/**
 * Shared RPC helper & AI provider catalog / presentation formatters.
 */

export function callBackendRpc(method, params = {}, timeoutMs = 25000) {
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
        const errText =
          typeof msg.error === 'string'
            ? msg.error
            : msg.error?.message || 'Request failed'
        finish(reject, new Error(errText))
      } else {
        finish(resolve, msg.result)
      }
    }

    const unsub = window.api.onBackendMessage(handleMsg)
    const timer = setTimeout(() => {
      finish(reject, new Error('Request timed out'))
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

export const AI_PROVIDERS = [
  { id: 'ANTIGRAVITY', label: 'Antigravity', subtitle: 'Google DeepMind OAuth' },
  { id: 'CODEX', label: 'Codex', subtitle: 'ChatGPT / OpenAI OAuth' },
  { id: 'GEMINI-WEB', label: 'Gemini Web', subtitle: 'No login needed (Auto)' },
]

export const ANTIGRAVITY_PRIMARY_MODELS = [
  { id: 'gemini-4-hydrogen-low', title: '4 Hydrogen', note: 'Low effort · Fast' },
  { id: 'gemini-4-hydrogen-medium', title: '4 Hydrogen', note: 'Medium · Default' },
  { id: 'gemini-4-hydrogen-high', title: '4 Hydrogen', note: 'High effort · Deep' },
]

export const ANTIGRAVITY_EXTRA_MODELS = [
  { id: 'gemini-4-hydrogen-xhigh', title: '4 Hydrogen', note: 'Extra High effort' },
  { id: 'gemini-3.8-flash-tiered', title: '3.8 Flash Tiered', note: 'Legacy tiered Flash' },
  { id: 'gemini-3-flash', title: '3 Flash', note: 'Legacy fast Flash' },
  { id: 'gemini-3.1-pro-high', title: '3.1 Pro High', note: 'Legacy deep Pro' },
]

export const CODEX_MODELS = [
  { id: 'gpt-6.2-sol', title: 'gpt-6.2-sol', note: 'Codex simulation & engineering agent' },
]

export const CODEX_EFFORTS = [
  { id: 'low', label: 'Low' },
  { id: 'medium', label: 'Medium' },
  { id: 'high', label: 'High' },
  { id: 'xhigh', label: 'XHigh' },
]

export const GEMINI_WEB_MODELS = [
  { id: 'auto', title: 'Auto', note: 'No login · 4 Hydrogen', requiresAuth: false },
  { id: '4-hydrogen', title: '4 Hydrogen', note: 'No login · Everyday', requiresAuth: false },
  { id: '4-neon', title: '4 Neon', note: 'Thinking · Cookie account', requiresAuth: true },
  { id: '4-carbon', title: '4 Carbon', note: 'Complex code · Cookie account', requiresAuth: true },
]

export const DEFAULT_AI_CONFIG = {
  client_type: 'ANTIGRAVITY',
  model: 'gemini-4-hydrogen-medium',
  fallback_to_web: true,
  antigravity: { model: 'gemini-4-hydrogen-medium', primary_account: '' },
  codex: { model: 'gpt-6.2-sol', reasoning_effort: 'medium', primary_account: '' },
  gemini_web: { model: 'auto', primary_account: '' },
  accounts: { ANTIGRAVITY: [], CODEX: [], 'GEMINI-WEB': [] },
  active_ready: false,
  summary: 'Antigravity · 4 Hydrogen · Med',
  account_subtitle: 'Auto-backup to Gemini Web',
}

export function formatCompactModelPill(cfg) {
  const cur = cfg || DEFAULT_AI_CONFIG
  const ct = String(cur.client_type || 'ANTIGRAVITY').toUpperCase()
  const model = String(cur.model || '')
  if (ct === 'ANTIGRAVITY') {
    return (
      {
        'gemini-4-hydrogen-low': '4 Hydrogen · Low',
        'gemini-4-hydrogen-medium': '4 Hydrogen · Med',
        'gemini-4-hydrogen-high': '4 Hydrogen · High',
        'gemini-4-hydrogen-xhigh': '4 Hydrogen · XHigh',
        'gemini-3.8-flash-tiered': '3.8 Flash',
        'gemini-3-flash': '3 Flash',
        'gemini-3.1-pro-high': '3.1 Pro',
      }[model] || '4 Hydrogen · Med'
    )
  }
  if (ct === 'CODEX') {
    const eff = String(cur.codex?.reasoning_effort || 'medium')
    const shortEff = eff === 'medium' ? 'Med' : eff === 'xhigh' ? 'XHigh' : eff.charAt(0).toUpperCase() + eff.slice(1)
    return `Codex · ${shortEff}`
  }
  const webMap = {
    auto: 'Gemini Web · Auto',
    '4-hydrogen': 'Gemini Web · Hydrogen',
    '4-neon': 'Gemini Web · Neon',
    '4-carbon': 'Gemini Web · Carbon',
  }
  return webMap[model.toLowerCase()] || 'Gemini Web · Auto'
}

export function getSidebarAccountSummary(cfg) {
  const cur = cfg || DEFAULT_AI_CONFIG
  const ct = String(cur.client_type || 'ANTIGRAVITY').toUpperCase()
  const accounts = (cur.accounts?.[ct] || []).filter((a) => a && a.valid !== false)
  const primary = accounts.find((a) => a.primary) || accounts[0]
  if (primary?.email) {
    const providerLabel =
      ct === 'CODEX' ? 'Codex' : ct === 'GEMINI-WEB' ? 'Gemini Web' : 'Antigravity'
    const initial = String(primary.name || primary.email).trim().charAt(0).toUpperCase() || 'A'
    return {
      signedIn: true,
      initial,
      name: primary.name || '',
      avatarUrl: primary.avatar_url || '',
      title: primary.email,
      subtitle: providerLabel,
      tooltip: `${primary.email} (${providerLabel}) — Manage accounts`,
    }
  }
  const usingAnonWeb =
    ct === 'GEMINI-WEB' || (ct === 'ANTIGRAVITY' && cur.fallback_to_web !== false)
  return {
    signedIn: false,
    initial: '',
    name: '',
    avatarUrl: '',
    title: 'Sign in',
    subtitle: usingAnonWeb ? 'Anonymous Gemini Web' : 'Account required',
    tooltip: usingAnonWeb
      ? 'Sign in (currently using anonymous Gemini Web)'
      : 'Sign in to connect an account',
  }
}
