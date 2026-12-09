import { useEffect, useState } from 'react'
import Link from 'next/link'

type FantasyRow = {
  game_id: string
  locked: boolean
  stale: boolean
  as_of: string
  player_id: number
  name: string
  team: string
  opponent: string
  position: string
  projected_fantasy_points: number | null
  rank: number | null
  position_rank: number | null
  flex_rank: number | null
  fantasy_tier: string | null
  availability: string
  p_available: number
  projected_stats: Record<string, number | null>
}

type Slate = {
  season?: number
  week?: number
  format?: string
  position?: string
  ready?: boolean
  reason?: string | null
  source_status?: string
  as_of?: string
  games_expected?: number
  games_covered?: number
  missing_games?: string[]
  stale_games?: string[]
  players?: FantasyRow[]
}

const positions = ['ALL', 'QB', 'RB', 'WR', 'TE', 'FLEX'] as const
const formats = [
  { key: 'ppr', label: 'PPR' },
  { key: 'half_ppr', label: 'Half PPR' },
  { key: 'standard', label: 'Standard' },
] as const

function statLine(row: FantasyRow) {
  const s = row.projected_stats
  const n = (key: string) => typeof s[key] === 'number' ? Number(s[key]).toFixed(1) : '—'
  if (row.position === 'QB') return `${n('pass_yds')} pass yds · ${n('pass_td')} pass TD · ${n('rush_yds')} rush yds`
  return `${n('rec')} rec · ${n('rec_yds')} rec yds · ${n('carries')} car · ${n('rush_yds')} rush yds`
}

export default function NflFantasyRankings() {
  const [format, setFormat] = useState<(typeof formats)[number]['key']>('ppr')
  const [position, setPosition] = useState<(typeof positions)[number]>('ALL')
  const [data, setData] = useState<Slate | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    const query = new URLSearchParams({ format })
    if (position !== 'ALL') query.set('position', position)
    fetch(`/api/nfl/fantasy-projections?${query}`, { cache: 'no-store' })
      .then(async response => {
        const payload = await response.json()
        if (!response.ok) throw new Error(payload.detail || `Projection request failed (${response.status})`)
        return payload as Slate
      })
      .then(payload => { if (alive) setData(payload) })
      .catch(reason => { if (alive) setError(reason instanceof Error ? reason.message : 'Projection service unavailable.') })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [format, position])

  return (
    <section aria-label="NFL weekly fantasy rankings" className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-900 p-5 sm:p-6">
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-emerald-400">Weekly fantasy projections</p>
          <h2 className="mt-1 text-2xl font-extrabold tracking-tight text-white">
            {data?.week ? `Week ${data.week} rankings` : 'Upcoming rankings'}
          </h2>
          <p className="mt-1 text-sm text-zinc-400">Opportunity V1 · projected player statistics and fantasy points</p>
        </div>
        <div className="flex gap-2 text-sm font-semibold">
          <Link href="/draft-board" className="rounded-lg border border-zinc-700 px-3 py-2 text-zinc-300 hover:border-zinc-500">Draft board</Link>
          <Link href="/mock-draft" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-emerald-300 hover:bg-emerald-500/15">Mock draft</Link>
        </div>
      </header>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-2" aria-label="Position filter">
          {positions.map(value => (
            <button key={value} type="button" onClick={() => setPosition(value)} aria-pressed={position === value}
              className={`rounded-lg border px-3 py-2 text-xs font-bold ${position === value ? 'border-emerald-500/50 bg-emerald-500/10 text-emerald-300' : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:text-zinc-100'}`}>
              {value === 'ALL' ? 'All' : value}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-xs font-semibold text-zinc-400">
          Scoring
          <select value={format} onChange={event => setFormat(event.target.value as typeof format)}
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100">
            {formats.map(item => <option key={item.key} value={item.key}>{item.label}</option>)}
          </select>
        </label>
      </div>

      {loading ? <div className="animate-pulse rounded-xl border border-zinc-800 bg-zinc-900 p-8 text-sm text-zinc-500">Loading weekly rankings…</div> : null}
      {!loading && error ? <div role="alert" className="rounded-xl border border-red-900/60 bg-red-950/20 p-5 text-sm text-red-300">{error}</div> : null}
      {!loading && !error && (!data?.ready || !data.players?.length) ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-5 text-sm text-zinc-400">
          {data?.reason || 'Weekly projections are not available yet.'}
        </div>
      ) : null}
      {!loading && !error && data?.ready && data.players?.length ? (
        <>
          {(data.missing_games?.length || data.stale_games?.length) ? (
            <p role="status" className="text-sm text-amber-400">
              {data.games_covered ?? 0}/{data.games_expected ?? 0} games covered.
              {data.stale_games?.length ? ` ${data.stale_games.length} game forecasts need refreshing.` : ''}
            </p>
          ) : null}
          <div className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="hidden grid-cols-[4rem_minmax(12rem,1.3fr)_minmax(13rem,1.5fr)_6rem_7rem] gap-3 border-b border-zinc-800 px-4 py-3 text-[11px] font-bold uppercase tracking-wider text-zinc-500 sm:grid">
              <span>{position === 'FLEX' ? 'FLEX rank' : 'Position rank'}</span><span>Player</span><span>Projected stats</span><span>Tier</span><span className="text-right">Fantasy pts</span>
            </div>
            <ol className="divide-y divide-zinc-800/80">
              {data.players.map(row => (
                <li key={`${row.game_id}-${row.player_id}`} className="grid gap-2 px-4 py-3 sm:grid-cols-[4rem_minmax(12rem,1.3fr)_minmax(13rem,1.5fr)_6rem_7rem] sm:items-center sm:gap-3">
                  <span className="font-mono text-sm text-zinc-500">{row.rank == null ? '—' : `#${row.rank}`}</span>
                  <span className="min-w-0">
                    <Link href={`/player/${row.player_id}?league=nfl`} className="font-semibold text-zinc-100 hover:text-emerald-300">{row.name}</Link>
                    <span className="ml-2 text-xs text-zinc-500">{row.position} · {row.team} vs {row.opponent}</span>
                    {row.locked && <span className="ml-2 text-[10px] uppercase text-zinc-500">Locked</span>}
                    {row.stale && <span className="ml-2 text-[10px] uppercase text-amber-400">Stale</span>}
                    {row.availability !== 'available' && <span className="ml-2 text-[10px] uppercase text-amber-400">{row.availability}</span>}
                  </span>
                  <span className="text-xs text-zinc-400">{statLine(row)}</span>
                  <span className="text-xs font-semibold text-emerald-300">{row.fantasy_tier || '—'}</span>
                  <span className="text-left font-mono text-lg font-bold tabular-nums text-white sm:text-right">
                    {row.projected_fantasy_points == null ? '—' : row.projected_fantasy_points.toFixed(1)}
                  </span>
                </li>
              ))}
            </ol>
          </div>
          <p className="text-xs text-zinc-500">
            {data.source_status === 'prospective_verified' ? 'Pregame inputs verified' : 'Research input classification'}
            {data.as_of ? ` · latest capture ${new Date(data.as_of).toLocaleString()}` : ''} · forecasts are preserved by run for evaluation.
          </p>
        </>
      ) : null}
    </section>
  )
}
