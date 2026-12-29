import Link from 'next/link'
import { useEffect, useRef, useState } from 'react'
import type { Edition, ResearchRow, SlateGame } from './types'
import { LEAGUE_LABEL, num, windowResult } from './format'
import { Lock } from './Sections'
import { groupResearchRows, keyOf, phaseOf } from './gameFeed'
import TeamChip from './TeamChip'
import { authFetch, useAccount } from '../../lib/session'

const PRO_MONTHLY = '$9.99'

function Cell({ row, n }: { row: ResearchRow; n: number }) {
  const w = row.windows?.find((x) => x.games === n)
  if (!row.free && !row.windows?.length) return <td className="px-1.5 py-3 text-right sm:px-3"><span className="inline-flex justify-end"><Lock /></span></td>
  return <td className="px-1.5 py-3 text-right font-extrabold tabular-nums text-lp-text sm:px-3">{w ? windowResult(w, row.league).percent : '—'}</td>
}

// Research today's props: every player and market on today's board is visible and searchable.
// The line is always shown; the windows are unlocked on the free cards, and on every row for a
// Legendary Pro account (GET /api/home/research with its session returns them).
// `order`: the homepage feed's game order (gameFeed.ts). The default view groups rows by game
// in that order; a search or a league filter keeps the server's order.
export default function ResearchSection({ research, order, games = [], withdrawn = [] }: { research: Edition['research']; order?: string[]; games?: SlateGame[]; withdrawn?: string[] }) {
  const [q, setQ] = useState('')
  const [league, setLeague] = useState('all')
  const [source, setRows] = useState<ResearchRow[]>(research.rows)
  const [total, setTotal] = useState(research.total)
  const [state, setState] = useState<'idle' | 'loading' | 'error'>('idle')
  const first = useRef(true)
  const { pro } = useAccount()

  useEffect(() => {
    if (first.current && !pro) { first.current = false; return }
    first.current = false
    if (!pro && !q.trim() && league === 'all') { setRows(research.rows); setTotal(research.total); setState('idle'); return }
    const ctl = new AbortController()
    const t = setTimeout(() => {
      setState('loading')
      authFetch(`/api/home/research?q=${encodeURIComponent(q)}&league=${league}&limit=25`, { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then((d) => { setRows(d.rows || []); setTotal(d.total || 0); setState('idle') })
        .catch((e) => { if (e?.name !== 'AbortError') setState('error') })
    }, 220)
    return () => { clearTimeout(t); ctl.abort() }
  }, [q, league, research.rows, research.total, pro])

  // Apply the same guard to the edition, Pro and search results, even for a
  // response that was requested before kickoff and arrived afterwards.
  const closed = new Set([...withdrawn, ...games.filter(g => phaseOf(g) !== 'upcoming' || g.stale).map(keyOf)])
  const rows = source.filter(r => !closed.has(keyOf(r)))
  const countsPending = research.trimmed || rows.length !== source.length || research.rows.some(r => closed.has(keyOf(r)))
  const row = (r: ResearchRow) => (
    <tr key={`${r.league}:${r.player_id}:${r.market}`} className="border-b border-lp-line last:border-0">
      <td className="px-2 py-3 sm:px-3">
        <Link href={r.history} className="flex flex-wrap items-center gap-x-2 gap-y-1 hover:underline">
          <TeamChip league={r.league} team={r.team} className="max-sm:hidden" />
          <span className="font-extrabold text-lp-text">{r.player}</span>
          {r.free && <span className="rounded bg-lp-accent/15 px-1.5 py-0.5 text-[10px] font-black uppercase text-lp-accent">Free</span>}
        </Link>
        <div className="mt-0.5 pl-1 text-[11px] text-lp-muted"><span className="font-semibold text-lp-text sm:hidden">{r.market_label} · </span>{LEAGUE_LABEL[r.league]} · {r.matchup}<span className="hidden sm:inline"> · {r.provider.replace(' (via RotoWire)', '')}</span></div>
      </td>
      <td className="hidden px-3 py-3 text-lp-text sm:table-cell">{r.market_label}</td>
      <td className="px-1.5 py-3 text-right font-extrabold tabular-nums text-lp-text sm:px-3">{num(r.line)}</td>
      <Cell row={r} n={5} /><Cell row={r} n={10} /><Cell row={r} n={20} />
    </tr>
  )
  const tabs = [{ league: 'all', label: 'All', count: research.total }, ...research.leagues]
  return (
    <section id="research" className="scroll-mt-24 rounded-2xl border border-lp-line bg-lp-card p-5 sm:p-7">
      <h2 className="text-3xl font-black tracking-tight text-lp-text sm:text-4xl">Research today&apos;s props</h2>
      <label className="mt-4 flex items-center gap-2 rounded-xl border border-lp-line bg-lp-bg px-4 py-3 focus-within:border-lp-accent">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-lp-muted"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search for an athlete, team or matchup..."
          className="w-full bg-transparent text-base text-lp-text placeholder:text-lp-muted focus:outline-none" aria-label="Search today's props" />
      </label>
      <div className="mt-3 flex gap-2 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" role="tablist">
        {tabs.map((t) => (
          <button key={t.league} type="button" role="tab" aria-selected={league === t.league} onClick={() => setLeague(t.league)}
            className={`shrink-0 rounded-full px-4 py-1.5 text-sm font-bold ${league === t.league ? 'bg-lp-text text-lp-bg' : 'bg-lp-sunk text-lp-text hover:bg-lp-line'}`}>
            {t.label} {!countsPending && <span className="font-semibold opacity-60">{t.count}</span>}
          </button>
        ))}
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-sm sm:min-w-[560px]">
          <thead>
            <tr className="border-b border-lp-line text-left text-xs font-bold uppercase tracking-wider text-lp-muted">
              <th className="px-2 py-2 sm:px-3">Player</th><th className="hidden px-3 py-2 sm:table-cell">Market</th>
              <th className="px-1.5 py-2 text-right sm:px-3">Line</th><th className="px-1.5 py-2 text-right sm:px-3">L5</th>
              <th className="px-1.5 py-2 text-right sm:px-3">L10</th><th className="px-1.5 py-2 text-right sm:px-3">L20</th>
            </tr>
          </thead>
          <tbody className={state === 'loading' ? 'opacity-60' : ''}>
            {order && !q.trim() && league === 'all'
              ? groupResearchRows(rows, order).flatMap((g) => [
                <tr key={`group:${g.key}`} className="border-b border-lp-line">
                  <th colSpan={6} scope="colgroup" className="px-2 pb-1 pt-4 text-left text-xs font-black uppercase tracking-wider text-lp-muted sm:px-3">
                    {LEAGUE_LABEL[g.rows[0].league] || g.rows[0].league} · {g.label}
                  </th>
                </tr>,
                ...g.rows.map(row)])
              : rows.map(row)}
            {!rows.length && (
              <tr><td colSpan={6} className="px-3 py-6 text-center text-lp-muted">
                {state === 'error' ? 'Search is unavailable right now.' : 'No pregame lines match that search.'}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
      {!countsPending && total > rows.length && <p className="mt-2 text-xs text-lp-muted">Showing {rows.length} of {total} lines. Search to find any player.</p>}

      {!pro && <div className="mt-6 flex flex-col gap-4 rounded-2xl bg-lp-sunk p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="text-lg font-black text-lp-text">Unlock complete player research</div>
          <p className="mt-1 text-sm text-lp-muted">Historical performance, sportsbook comparisons, advanced filters and matchup analysis.</p>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <span className="text-2xl font-black text-lp-text">{PRO_MONTHLY}<span className="text-sm font-semibold text-lp-muted">/month</span></span>
          <Link href="/pro" className="rounded-xl bg-lp-accent px-4 py-3 text-sm font-extrabold text-lp-on-accent hover:opacity-90">Explore Legendary Pro →</Link>
        </div>
      </div>}
    </section>
  )
}
