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

// Next-goal picks (NHL): GET /api/sports/live-picks/crowd. A goal's numbers are the ones its
// called-it cards store, so For You's "8 of 31 fans picked McDavid to score that goal" reads the
// same here.
interface GoalCrowd { playId: string; at: number | null; scorer: string | null; picked: number; total: number }
interface NextGoal { goals: GoalCrowd[]; open: { athleteId: string; name: string | null; count: number }[]; openTotal: number }
export const supportsNextGoal = (league: string) => league === 'nhl'

function NextGoalPicks({ crowd }: { crowd: NextGoal }) {
  const goals = crowd.goals.filter((g) => g.total > 0)
  return <div className="space-y-2 text-sm">
    {goals.map((g) => <p key={g.playId}>
      <b>{g.scorer || 'Goal'}</b> <span className="text-lp-muted">· {g.picked} of {g.total} fans picked {g.scorer || 'the scorer'} to score that goal</span>
    </p>)}
    {crowd.openTotal > 0 && <p>
      <b>Next goal</b> <span className="text-lp-muted">· {crowd.openTotal} open {crowd.openTotal === 1 ? 'pick' : 'picks'}
        {crowd.open.length > 0 && <>: {crowd.open.slice(0, 3).map((o) => `${o.name || 'a skater'} (${o.count})`).join(', ')}</>}</span>
    </p>}
  </div>
}

export default function Community({ league, gameId, away, home }: {
  league: string; gameId: string; away: string; home: string
}) {
  const [counts,set] = useState<Counts | null | undefined>()
  const [goal,setGoal] = useState<NextGoal | null | undefined>()
  useEffect(() => {
    const ctl = new AbortController()
    const params = new URLSearchParams({league, matchKey: league+':'+gameId})
    set(undefined)
    fetch('/api/sports/crowd?'+params, { signal: ctl.signal })
      .then(r => r.ok ? r.json() : Promise.reject())
      .then(c => { if (!ctl.signal.aborted) set(validCounts(c) ? c : null) })
      .catch(() => { if (!ctl.signal.aborted) set(null) })
    if (supportsNextGoal(league)) {
      setGoal(undefined)
      fetch('/api/sports/live-picks/crowd?'+new URLSearchParams({league, gameId}), { signal: ctl.signal })
        .then(r => r.ok ? r.json() : Promise.reject())
        .then(c => { if (!ctl.signal.aborted) setGoal(Array.isArray(c?.goals) && Array.isArray(c?.open) ? c : null) })
        .catch(() => { if (!ctl.signal.aborted) setGoal(null) })
    }
    return () => ctl.abort()
  },[league,gameId])
  const nextGoal = supportsNextGoal(league)
  const goalPicks = goal ? goal.openTotal + goal.goals.reduce((n, g) => n + g.total, 0) : 0
  const none = counts && !counts.total && (!nextGoal || (goal && !goalPicks))
  return <section className="rounded-2xl border border-lp-line bg-lp-card p-4 text-lp-text">
    <h3 className="mb-3 text-lg font-black">Community picks</h3>
    {none ? <p className="text-sm text-lp-muted">No picks recorded for this game.</p> : <div className="space-y-5">
      <div>
        {nextGoal && <h4 className="mb-2 text-sm font-bold">Winner picks</h4>}
        {counts ? (counts.total ? <Breakdown counts={counts} away={away} home={home} /> : <p className="text-sm text-lp-muted">No winner picks for this game.</p>) :
          <p className="text-sm text-lp-muted">{counts === null ? 'Picks unavailable.' : 'Loading picks…'}</p>}
      </div>
      {nextGoal && <div>
        <h4 className="mb-2 text-sm font-bold">Next goal picks</h4>
        {goal ? (goalPicks ? <NextGoalPicks crowd={goal} /> : <p className="text-sm text-lp-muted">No next-goal picks for this game.</p>) :
          <p className="text-sm text-lp-muted">{goal === null ? 'Next-goal picks unavailable.' : 'Loading picks…'}</p>}
      </div>}
    </div>}
  </section>
}
