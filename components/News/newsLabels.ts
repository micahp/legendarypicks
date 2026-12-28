export const LEAGUE_LABELS: Record<string, string> = {
  nfl: 'NFL',
  mlb: 'MLB',
  nba: 'NBA',
  nhl: 'NHL',
  mls: 'MLS',
  ncaaf: 'NCAAF',
  ufc: 'UFC',
  atp: 'ATP',
  wta: 'WTA',
  tennis: 'Tennis',
  esports: 'Esports',
  wc: 'FIFA World Cup',
}


export function leagueLabel(lg: string): string {
  return LEAGUE_LABELS[lg] || lg.toUpperCase()
}


export function relativeTime(iso: string): string {
  if (!iso) return ''
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return ''
  const diff = Date.now() - t
  const min = Math.floor(diff / 60000)
  if (min < 1) return 'now'
  if (min < 60) return `${min}m`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr}h`
  const day = Math.floor(hr / 24)
  if (day < 7) return `${day}d`
  const wk = Math.floor(day / 7)
  if (wk < 5) return `${wk}w`
  const mo = Math.floor(day / 30)
  if (mo < 12) return `${mo}mo`
  return `${Math.floor(day / 365)}y`
}


