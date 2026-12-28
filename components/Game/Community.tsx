import { useEffect, useState } from 'react'

export const supportsCrowd = (league: string) => ['nfl','nba','ncaaf','nhl','mlb','mls','wc','lcup'].includes(league)
export interface Counts { countA: number; countB: number; countDraw: number; total: number }
export function validCounts(c: Counts) {
  return !!c && [c.countA,c.countB,c.countDraw,c.total].every(n => Number.isSafeInteger(n) && n >= 0)
    && c.countA + c.countB + c.countDraw === c.total
}

export function Breakdown({ counts, away, home }: { counts: Counts; away: string; home: string }) {
  if (!counts.total) return <p className="text-sm text-lp-muted">No picks recorded for this game.</p>
  const rows: [string, number][] = [[away,counts.countA],[home,counts.countB]]
  if (counts.countDraw) rows.push(['Draw',counts.countDraw])
  return <div className="space-y-3">
    {rows.map(([name,n],i) => <div key={i}>
      <div className="mb-1 flex justify-between gap-2 text-sm font-bold"><span>{name}</span><span>{n} of {counts.total}</span></div>
      <div className="h-1.5 overflow-hidden rounded-full bg-lp-sunk">
        <div className="h-full rounded-full bg-lp-accent" style={{ width: (100*n/counts.total)+'%' }} />
      </div>
    </div>)}
  </div>
}

export default function Community({ league, gameId, away, home }: {
  league: string; gameId: string; away: string; home: string
}) {
  const [counts,set] = useState<Counts | null | undefined>()
  useEffect(() => {
    const ctl = new AbortController()
    const params = new URLSearchParams({league, matchKey: league+':'+gameId})
    set(undefined)
    fetch('/api/sports/crowd?'+params, { signal: ctl.signal })
      .then(r => r.ok ? r.json() : Promise.reject())
      .then(c => { if (!ctl.signal.aborted) set(validCounts(c) ? c : null) })
      .catch(() => { if (!ctl.signal.aborted) set(null) })
    return () => ctl.abort()
  },[league,gameId])
  return <section className="rounded-2xl border border-lp-line bg-lp-card p-4 text-lp-text">
    <h3 className="mb-3 text-lg font-black">Community picks</h3>
    {counts ? <Breakdown counts={counts} away={away} home={home} /> :
      <p className="text-sm text-lp-muted">{counts === null ? 'Picks unavailable.' : 'Loading picks…'}</p>}
  </section>
}
