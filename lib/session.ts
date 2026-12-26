import { useCallback, useEffect, useState } from 'react'

// The web's account session: the same passwordless accounts the app's CFP panel uses
// (/api/compete/auth/*), kept on this browser so Legendary Pro follows the person between pages.
// Spec: docs/specifications/PRO-CHECKOUT.md.
const KEY = 'lp_session'
const EVENT = 'lp-session-changed'

export function sessionToken(): string | null {
  if (typeof window === 'undefined') return null
  try { return window.localStorage.getItem(KEY) } catch { return null }
}

export function setSessionToken(token: string | null) {
  try {
    if (token) window.localStorage.setItem(KEY, token)
    else window.localStorage.removeItem(KEY)
  } catch { /* private mode: the session lasts for this page only */ }
  window.dispatchEvent(new Event(EVENT))
}

// fetch with the account's session attached. Every history request goes through this so a Pro
// reader gets full research and everyone else gets the free cards and the locked previews.
export function authFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const token = sessionToken()
  if (!token) return fetch(input, init)
  const headers = new Headers(init.headers || {})
  headers.set('Authorization', `Bearer ${token}`)
  return fetch(input, { ...init, headers })
}

export interface Account {
  loading: boolean
  signedIn: boolean
  name: string | null
  pro: boolean
  plan: 'monthly' | 'annual' | null
  renewsAt: number | null
  cancelAtPeriodEnd: boolean
  canManage: boolean
}

const SIGNED_OUT: Account = { loading: false, signedIn: false, name: null, pro: false, plan: null, renewsAt: null, cancelAtPeriodEnd: false, canManage: false }

export function useAccount(): Account & { refresh: () => void; signOut: () => Promise<void> } {
  const [account, setAccount] = useState<Account>({ ...SIGNED_OUT, loading: true })
  const [tick, setTick] = useState(0)
  const refresh = useCallback(() => setTick((t) => t + 1), [])

  useEffect(() => {
    const on = () => refresh()
    window.addEventListener(EVENT, on)
    return () => window.removeEventListener(EVENT, on)
  }, [refresh])

  useEffect(() => {
    let live = true
    if (!sessionToken()) { setAccount(SIGNED_OUT); return }
    authFetch('/api/billing/status')
      .then(async (r) => {
        if (r.status === 401) { setSessionToken(null); return SIGNED_OUT }
        if (!r.ok) throw new Error(String(r.status))
        const d = await r.json()
        return { loading: false, signedIn: true, name: d.name ?? null, pro: !!d.pro, plan: d.plan ?? null,
          renewsAt: d.renews_at ?? null, cancelAtPeriodEnd: !!d.cancel_at_period_end, canManage: !!d.can_manage }
      })
      .then((a) => { if (live) setAccount(a) })
      .catch(() => { if (live) setAccount({ ...SIGNED_OUT, signedIn: true }) })
    return () => { live = false }
  }, [tick])

  const signOut = useCallback(async () => {
    try { await authFetch('/api/compete/auth/logout', { method: 'POST' }) } catch { /* sign out locally anyway */ }
    setSessionToken(null)
  }, [])

  return { ...account, refresh, signOut }
}

export interface LockedHistory {
  locked: true
  player?: string
  market?: string
  line?: number
  games_available?: number
  first_game?: string | null
  latest_game?: string | null
}

export function isLocked(d: unknown): d is LockedHistory {
  return !!d && typeof d === 'object' && (d as { locked?: unknown }).locked === true
}

// A same-site path to come back to after checkout, never another site.
export function safeReturn(v: unknown): string {
  return typeof v === 'string' && v.startsWith('/') && !v.startsWith('//') && !v.includes('\\') ? v : '/'
}
