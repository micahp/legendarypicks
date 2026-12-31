// The website's side of onboarding, follows and discovery (docs/specifications/MOBILE-ONBOARDING.md).
// The rules live in mobile/discovery.cjs and mobile/activity.cjs and are shared with the app;
// this file only keeps them on this browser and talks to the API.
//
// - Choices: localStorage, the same shape the app saves. Signed-in choices also go to
//   /api/compete/preferences (leagues, follows, hides, mutes, completion). Hometown and schools
//   stay in this browser.
// - Activity: a short log per guest or account in this browser, never sent as a log.
// - Measurement: POST /api/discovery/events in batches, from an outbox that survives reloads.
//   A failed write never blocks the page.
import { useCallback, useEffect, useState } from 'react'
import { getDeviceId } from './deviceId'
import { authFetch, sessionToken } from './session'

/* eslint-disable @typescript-eslint/no-var-requires */
const activityRules = require('../mobile/activity.cjs')
const { createChecks } = require('../mobile/liveChecks.cjs')

const PREFS = 'lp.prefs.v2'
const OUTBOX = 'lp.discovery.outbox.v1'
const CHANGED = 'lp-prefs-changed'

export type Prefs = Record<string, any>

function read<T>(key: string, fallback: T): T {
  if (typeof window === 'undefined') return fallback
  try { return JSON.parse(window.localStorage.getItem(key) || 'null') ?? fallback } catch { return fallback }
}
function write(key: string, value: unknown) {
  try { window.localStorage.setItem(key, JSON.stringify(value)) } catch { /* private mode: this visit only */ }
}

// The saved choices, upgraded to the current shape. `upgrade` comes from discovery.cjs, loaded by
// the page that needs it so Home does not carry the city and school directories.
export function loadPrefs(upgrade: (p: Prefs) => Prefs): Prefs {
  return upgrade({ step: 'Follow', inputs: [], follows: [], hidden: [], known: [], interests: [], sports: [], ...read(PREFS, {}) })
}
export function savePrefs(next: Prefs) {
  write(PREFS, next)
  window.dispatchEvent(new Event(CHANGED))
}
export function hasPrefs(): boolean {
  return !!read<Prefs | null>(PREFS, null)
}

export function usePrefs(upgrade: ((p: Prefs) => Prefs) | null) {
  const [p, set] = useState<Prefs | null>(null)
  useEffect(() => {
    if (!upgrade) return
    const update = () => set(loadPrefs(upgrade))
    update()
    window.addEventListener(CHANGED, update)
    window.addEventListener('storage', update)
    return () => { window.removeEventListener(CHANGED, update); window.removeEventListener('storage', update) }
  }, [upgrade])
  const save = useCallback((change: Prefs) => {
    if (!upgrade) return
    const next = { ...loadPrefs(upgrade), ...change }
    savePrefs(next)
    set(next)
    queueSync()
  }, [upgrade])
  return { p, save }
}

// ---- Account sync ----
let syncTimer: ReturnType<typeof setTimeout> | null = null
let merge: ((p: Prefs, remote: Prefs) => Prefs) | null = null
let payloadOf: ((p: Prefs) => Prefs) | null = null
let upgradeFn: ((p: Prefs) => Prefs) | null = null
export function configureSync(d: { mergeRemote: any; syncPayload: any; upgrade: any }) {
  merge = d.mergeRemote; payloadOf = d.syncPayload; upgradeFn = d.upgrade
}
function queueSync() {
  if (!sessionToken() || !payloadOf || !upgradeFn) return
  if (syncTimer) clearTimeout(syncTimer)
  syncTimer = setTimeout(() => {
    authFetch('/api/compete/preferences', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payloadOf!(loadPrefs(upgradeFn!))) }).catch(() => {})
  }, 1200)
}
// On sign-in: merge this browser's choices into the account with no duplicates, then save both.
export async function mergeAccount(): Promise<void> {
  if (!sessionToken() || !merge || !payloadOf || !upgradeFn) return
  try {
    const r = await authFetch('/api/compete/preferences')
    if (!r.ok) return
    const remote = (await r.json())?.preferences
    const next = merge(loadPrefs(upgradeFn), remote)
    savePrefs(next)
    await authFetch('/api/compete/preferences', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payloadOf(next)) })
  } catch { /* offline: try again on the next page */ }
}

// ---- Activity, per guest or account ----
function owner(): string {
  const token = sessionToken()
  // The token itself is never stored as a key; a short hash names the account's log.
  if (!token) return 'guest'
  let h = 2166136261
  for (const ch of token) h = Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0
  return 'account.' + h.toString(36)
}
const logKey = () => 'lp.activity.v1.' + owner()
export function activityScores(off: boolean) {
  return off ? null : activityRules.scores(read(logKey(), []))
}
export function clearActivity() {
  write(logKey(), [])
  window.dispatchEvent(new Event(CHANGED))
}

export const sportOfLeague: (league: string) => string | null = activityRules.sportOfLeague

export function track(fields: Record<string, any>, prefs?: Prefs | null) {
  const event = activityRules.makeEvent(fields)
  if (!event) return
  const off = prefs ? !!prefs.activityOff : !!read<Prefs>(PREFS, {}).activityOff
  if (!off && ['open', 'read', 'watch', 'research', 'pick', 'mute', 'less'].includes(event.action)) {
    write(logKey(), activityRules.record(read(logKey(), []), event))
  }
  send(event)
}
export function measure(name: string, fields: Record<string, any> = {}) {
  send({ id: Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8), at: Date.now(), action: name, ...fields })
}
function send(event: Record<string, any>) {
  const box = read<any[]>(OUTBOX, [])
  if (!box.some((e) => e.id === event.id)) write(OUTBOX, [...box, event].slice(-300))
  flush()
}
let flushing = false
export async function flush() {
  if (flushing || typeof window === 'undefined') return
  flushing = true
  try {
    let box = read<any[]>(OUTBOX, [])
    while (box.length) {
      const batch = box.slice(0, 50)
      const r = await authFetch('/api/discovery/events', { method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Device-Id': getDeviceId() }, body: JSON.stringify({ events: batch }) })
      if (!r.ok) break
      const sent = new Set(batch.map((e) => e.id))
      box = read<any[]>(OUTBOX, []).filter((e) => !sent.has(e.id))
      write(OUTBOX, box)
    }
  } catch { /* keep the outbox */ } finally { flushing = false }
}

// ---- Live checks against our own PWHL data (mobile/liveChecks.cjs, shared with the app) ----
type Verify = (c: string, d: any) => boolean
let verifyWith: Verify | null = null
async function runCheck(check: string): Promise<boolean | null> {
  const [kind, ref] = check.split(':')
  const team = String(ref).split('/')[0]
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), 4000)
  try {
    const url = kind === 'pwhl-team' ? '/api/pwhl/standings' : '/api/pwhl/teams/' + encodeURIComponent(team) + '/roster'
    const r = await fetch(url, { signal: ctl.signal })
    const rows = r.ok ? await r.json() : null
    if (!verifyWith || !Array.isArray(rows) || !rows.length) return null
    return verifyWith(check, kind === 'pwhl-team' ? { standings: rows } : { roster: rows })
  } catch { return null } finally { clearTimeout(timer) }
}
const liveChecks = createChecks(runCheck)
export function useVerified(checks: string[], verify: Verify | null) {
  const [verified, set] = useState<Record<string, boolean>>({ ...liveChecks.results })
  const key = checks.join(',')
  useEffect(() => {
    if (!verify) return
    verifyWith = verify
    set({ ...liveChecks.results })
    return liveChecks.watch(checks, set)
  }, [key, verify]) // eslint-disable-line react-hooks/exhaustive-deps
  return verified
}
// Ranking is assigned per device. A tester can pin one browser profile to an arm by setting
// localStorage 'lp.discovery.arm' to 'baseline' or 'activity' (verification only).
export function armFor(armOf: (id: string) => string): string {
  if (typeof window === 'undefined') return 'baseline'
  const pinned = read<string | null>('lp.discovery.arm', null)
  return pinned === 'baseline' || pinned === 'activity' ? pinned : armOf(getDeviceId())
}
