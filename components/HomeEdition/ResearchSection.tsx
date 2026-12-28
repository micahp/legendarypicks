import Link from 'next/link'
import { useEffect, useRef, useState } from 'react'
import type { Edition, ResearchRow } from './types'
import { LEAGUE_LABEL, american, bookShort, evPct, num } from './format'
import { Lock } from './Sections'
import TeamChip from './TeamChip'
import { authFetch, useAccount } from '../../lib/session'

const PRO_MONTHLY = '$9.99'

type SortKey = 'line' | 'odds' | 'ev' | 'l5' | 'l10' | 'l20'
type Sort = { key: SortKey | ''; dir: 'desc' | 'asc' }
const NO_SORT: Sort = { key: '', dir: 'desc' }
// A header click sorts high to low, the next low to high, the third back to the board's order.
const nextSort = (s: Sort, key: SortKey): Sort =>
  s.key !== key ? { key, dir: 'desc' } : s.dir === 'desc' ? { key, dir: 'asc' } : NO_SORT

const locked = (row: ResearchRow) => !row.free && !row.windows?.length

function OddsCell({ row }: { row: ResearchRow }) {
  const o = row.odds
  if (!o || (!o.over && !o.under)) {
    return <td className="px-1.5 py-3 text-right text-lp-muted sm:px-3" title="No sportsbook price at this line">—</td>
  }
  const books = [o.over?.book, o.under?.book].filter(Boolean).map((b) => bookShort(b as string))
  return (
    <td className="whitespace-nowrap px-1.5 py-3 text-right tabular-nums sm:px-3"
      title={[o.over && `Over ${american(o.over.price)} at ${o.over.book}`, o.under && `Under ${american(o.under.price)} at ${o.under.book}`].filter(Boolean).join(' · ')}>
      <div className="font-bold text-lp-text"><span className="text-[10px] font-black text-lp-muted">O </span>{o.over ? american(o.over.price) : '—'}</div>
      <div className="font-bold text-lp-text"><span className="text-[10px] font-black text-lp-muted">U </span>{o.under ? american(o.under.price) : '—'}</div>
      <div className="hidden text-[10px] text-lp-muted sm:block">{Array.from(new Set(books)).join(' · ')}</div>
    </td>
  )
}

function EvCell({ row }: { row: ResearchRow }) {
  if (locked(row)) return <td className="px-1.5 py-3 text-right sm:px-3"><span className="inline-flex justify-end"><Lock /></span></td>
  const ev = row.ev
  if (!ev) return <td className="px-1.5 py-3 text-right text-lp-muted sm:px-3" title={row.odds ? 'Fewer than 10 games against this line' : 'No sportsbook price at this line'}>—</td>
  // One value per row: the side to take and its EV. Green only when it pays; a loss stays gray.
  return (
    <td className={`whitespace-nowrap px-1.5 py-3 text-right font-extrabold tabular-nums sm:px-3 ${ev.value > 0 ? 'text-lp-pos' : 'text-lp-muted'}`}
      title={`${ev.side === 'over' ? 'Over' : 'Under'} ${american(ev.price)} at ${ev.book}, last ${ev.games} games`}>
      {ev.side === 'over' ? 'Over' : 'Under'} {evPct(ev.pct)}
    </td>
  )
}

function SortHeader({ label, k, sort, onSort, title }: { label: string; k: SortKey; sort: Sort; onSort: (k: SortKey) => void; title?: string }) {
  const active = sort.key === k
  return (
    <th className="px-1.5 py-2 text-right sm:px-3" aria-sort={active ? (sort.dir === 'desc' ? 'descending' : 'ascending') : 'none'}>
      <button type="button" onClick={() => onSort(k)} title={title}
        className={`inline-flex items-center gap-0.5 uppercase tracking-wider hover:text-lp-text ${active ? 'text-lp-text' : ''}`}>
        {label}<span aria-hidden className={`text-[9px] ${active ? '' : 'opacity-30'}`}>{active ? (sort.dir === 'desc' ? '▼' : '▲') : '▼'}</span>
      </button>
    </th>
  )
}

function Cell({ row, n }: { row: ResearchRow; n: number }) {
  const w = row.windows?.find((x) => x.games === n)
  if (!row.free && !row.windows?.length) return <td className="px-1.5 py-3 text-right sm:px-3"><span className="inline-flex justify-end"><Lock /></span></td>
  return <td className="px-1.5 py-3 text-right font-extrabold tabular-nums text-lp-text sm:px-3">{w ? `${w.pct}%` : '—'}</td>
}

// Research today's props: every player and market on today's board is visible and searchable.
// Odds and EV sit after L20, so the hit-rate history a reader knows comes first and the price after.
// The line is always shown; the windows are unlocked on the free cards, and on every row for a
// Legendary Pro account (GET /api/home/research with its session returns them).
export default function ResearchSection({ research }: { research: Edition['research'] }) {
  const [q, setQ] = useState('')
  const [league, setLeague] = useState('all')
  const [rows, setRows] = useState<ResearchRow[]>(research.rows)
  const [total, setTotal] = useState(research.total)
  const [state, setState] = useState<'idle' | 'loading' | 'error'>('idle')
  const [sort, setSort] = useState<Sort>(NO_SORT)
  const first = useRef(true)
  const { pro } = useAccount()

  useEffect(() => {
    if (first.current && !pro) { first.current = false; return }
    first.current = false
    if (!pro && !q.trim() && league === 'all' && !sort.key) { setRows(research.rows); setTotal(research.total); setState('idle'); return }
    const ctl = new AbortController()
    const t = setTimeout(() => {
      setState('loading')
      authFetch(`/api/home/research?q=${encodeURIComponent(q)}&league=${league}&limit=25${sort.key ? `&sort=${sort.key}&dir=${sort.dir}` : ''}`, { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then((d) => { setRows(d.rows || []); setTotal(d.total || 0); setState('idle') })
        .catch((e) => { if (e?.name !== 'AbortError') setState('error') })
    }, 220)
    return () => { clearTimeout(t); ctl.abort() }
  }, [q, league, sort, research.rows, research.total, pro])
  const onSort = (k: SortKey) => setSort((s) => nextSort(s, k))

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
            {t.label} <span className="font-semibold opacity-60">{t.count}</span>
          </button>
        ))}
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[500px] text-sm sm:min-w-[700px]">
          <thead>
            <tr className="border-b border-lp-line text-left text-xs font-bold uppercase tracking-wider text-lp-muted">
              <th className="sticky left-0 z-10 bg-lp-card px-2 py-2 sm:static sm:px-3">Player</th><th className="hidden px-3 py-2 sm:table-cell">Market</th>
              <SortHeader label="Line" k="line" sort={sort} onSort={onSort} />
              <SortHeader label="L5" k="l5" sort={sort} onSort={onSort} />
              <SortHeader label="L10" k="l10" sort={sort} onSort={onSort} />
              <SortHeader label="L20" k="l20" sort={sort} onSort={onSort} />
              <SortHeader label="Odds" k="odds" sort={sort} onSort={onSort} title="Best sportsbook price on this exact line. Sorts by the over price." />
              <SortHeader label="EV" k="ev" sort={sort} onSort={onSort} title="Expected return per $1 on the better side, at the best price, from his last 20 games." />
            </tr>
          </thead>
          <tbody className={state === 'loading' ? 'opacity-60' : ''}>
            {rows.map((r) => (
              <tr key={`${r.league}:${r.player_id}:${r.market}`} className="border-b border-lp-line last:border-0">
                <td className="sticky left-0 z-10 max-w-[150px] bg-lp-card px-2 py-3 sm:static sm:max-w-none sm:px-3">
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
                <OddsCell row={r} /><EvCell row={r} />
              </tr>
            ))}
            {!rows.length && (
              <tr><td colSpan={8} className="px-3 py-6 text-center text-lp-muted">
                {state === 'error' ? 'Search is unavailable right now.' : 'No pregame lines match that search.'}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
      {total > rows.length && <p className="mt-2 text-xs text-lp-muted">Showing {rows.length} of {total} lines. Search to find any player.</p>}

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
