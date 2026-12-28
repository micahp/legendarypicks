export const LEAGUE_LABEL: Record<string, string> = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'NCAAF' }

export const num = (v: number) => (Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10))

// American odds as a sportsbook prints them: +105, −120 (a true minus sign).
export const american = (v: number) => (v > 0 ? `+${v}` : `\u2212${Math.abs(v)}`)

// "+17.1%", "−4.5%"
export const evPct = (v: number) => (v > 0 ? `+${v.toFixed(1)}%` : v < 0 ? `\u2212${Math.abs(v).toFixed(1)}%` : '0.0%')

const BOOK_SHORT: Record<string, string> = {
  DraftKings: 'DK', FanDuel: 'FD', BetMGM: 'MGM', Caesars: 'CZR', 'Hard Rock': 'HR', BetRivers: 'BR',
  Bovada: 'BOV', 'ESPN BET': 'ESPN', Fanatics: 'FAN',
}
export const bookShort = (b: string) => BOOK_SHORT[b] || b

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

// "Los Angeles Rams at Seattle Seahawks · Fri, Dec 25 · 7:15 pm CT" -> parts the lead kicker uses
export function kickerTime(lead: { start_time: string; frozen: boolean; state: string }): string {
  if (lead.frozen) return lead.state === 'post' ? 'FINAL · BEFORE THE GAME' : 'LIVE · BEFORE THE GAME'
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
