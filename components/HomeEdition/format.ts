import type { Window } from './types'

export function windowResult(window: Window, league: string) {
  const pushes = league === 'nfl' ? window.pushes ?? 0 : 0
  const graded = window.games - pushes
  // Frozen older windows already carry push counts but used games as the denominator.
  const rate = pushes ? (graded ? Math.round(100 * window.cleared / graded) : null) : window.pct
  return { percent: rate === null ? '—' : `${rate}%`, graded, pushes }
}

export const LEAGUE_LABEL: Record<string, string> = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'NCAAF' }

export const num = (v: number) => (Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10))

export function clockCT(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago' })
}

export function stampCT(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago' }) + ' CT'
}

export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return ''
  const t = Date.parse(iso)
  if (!Number.isFinite(t)) return ''
  const m = Math.max(0, Math.round((now - t) / 60000))
  if (m < 60) return `${m} min ago`
  const h = Math.round(m / 60)
  return h < 24 ? `${h} hr ago` : `${Math.round(h / 24)} d ago`
}

// "Los Angeles Rams at Seattle Seahawks · Fri, Dec 25 · 7:15 pm CT" -> parts the lead kicker uses.
// A started game's card is the story published before it: say that first, then where the game is,
// so the label never reads as live and pregame at once.
export function kickerTime(lead: { start_time: string; frozen: boolean; state: string; unconfirmed?: boolean }): string {
  if (lead.unconfirmed) return 'PREGAME STORY'
  if (lead.frozen) return lead.state === 'post' ? 'PREGAME STORY · GAME FINAL' : 'PREGAME STORY · GAME UNDER WAY'
  return `PREGAME · ${clockCT(lead.start_time)} CT`
}

// Fire-and-forget count of an opened research chart (Trending research reads these).
export function recordOpen(league: string, player_id: number, market: string) {
  try {
    const body = JSON.stringify({ league, player_id, market })
    if (navigator.sendBeacon) {
      navigator.sendBeacon('/api/home/research-open', new Blob([body], { type: 'application/json' }))
    } else {
      fetch('/api/home/research-open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, keepalive: true }).catch(() => {})
    }
  } catch { /* counting is best effort; navigation is not blocked */ }
}
