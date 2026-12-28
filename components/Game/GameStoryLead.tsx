import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'

// The pregame story lead (docs/STRATEGY-pregame-stories.md): one verified comparison beside
// one featured prop. Built server-side from our own rows by backend/story_lead.py; this
// component only lays it out. Nothing here computes a number.

interface Window { games: number; cleared: number; pct: number }
interface Row { date: string; opponent: string; value: number; diff: number }
interface Bar { date: string; opponent: string; value: number; cleared: boolean }
export interface StoryLead {
  league: string
  game_id: string
  header: string
  headline: string
  body: string
  window_title: string
  window_text: string
  featured: {
    player_id: number; player: string; team: string; market: string; market_label: string
    line: number; provider: string; captured_at: string | null
    windows: Window[]; last_five: Row[]; chart: Bar[]
  }
  caveat: string
  stakes: string[]
  start_time: string
  links: { history: string; props: string; share: string }
  updated_at: string
  logs_through: string | null
}

const num = (v: number) => (Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10))
const signed = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '±') + num(Math.abs(v))

function stamp(iso: string | null | undefined) {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleString('en-US', {
    month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago',
  }) + ' CT'
}

function shortDate(day: string) {
  const d = new Date(day + 'T12:00:00Z')
  return isNaN(d.getTime()) ? day : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
}

// Bars oldest → newest, left to right, against the one threshold every result is read by.
function FeaturedChart({ bars, line, label }: { bars: Bar[]; line: number; label: string }) {
  const shown = [...bars].reverse()
  const max = Math.max(line * 1.25, ...shown.map(b => b.value)) || 1
  const W = 320, H = 132, pad = 18
  const bw = (W - pad) / shown.length
  const y = (v: number) => H - (v / max) * (H - 14)
  return (
    <figure className="space-y-1">
      <svg viewBox={`0 0 ${W} ${H + 14}`} className="w-full" role="img"
        aria-label={`${label} in the last ${shown.length} games against a line of ${num(line)}`}>
        {shown.map((b, i) => (
          <g key={b.date + i}>
            <rect x={pad + i * bw + 1.5} y={y(b.value)} width={Math.max(bw - 3, 2)} height={H - y(b.value)}
              rx={1.5} className={b.cleared ? 'fill-emerald-500/80' : 'fill-zinc-600'} />
            {shown.length <= 10 && (
              <text x={pad + i * bw + bw / 2} y={H + 11} textAnchor="middle" className="fill-zinc-500" fontSize="8">{b.opponent}</text>
            )}
          </g>
        ))}
        <line x1={pad} x2={W} y1={y(line)} y2={y(line)} strokeDasharray="4 3" className="stroke-amber-300" strokeWidth={1.2} />
        <text x={0} y={y(line) + 3} className="fill-amber-300" fontSize="8">{num(line)}</text>
      </svg>
      <figcaption className="text-[11px] text-zinc-500">
        Last {shown.length} games, oldest to newest. Green bars cleared {num(line)}.
      </figcaption>
    </figure>
  )
}

// Once a game is final the page opens on the result (the recap, What decided it, How the
// props landed), so the pregame lead steps aside. A shared story link (?story=lead) still
// opens it, so a claim someone sent can be checked against the evidence that was published.
const FINAL_STATES = ['post', 'final', 'completed']
export const isFinalState = (state?: string | null) => FINAL_STATES.includes((state || '').toLowerCase())

export default function GameStoryLead({ league, gameId, focus, final }: { league: string; gameId: string; focus?: boolean; final?: boolean }) {
  const [lead, setLead] = useState<StoryLead | null | undefined>(undefined)
  const [frozen, setFrozen] = useState(false)
  const [state, setState] = useState<string | null>(null)
  const hidden = (final || isFinalState(state)) && !focus
  const [shared, setShared] = useState<string | null>(null)
  const ref = useRef<HTMLElement>(null)

  useEffect(() => {
    let alive = true
    setLead(undefined)
    if (final && !focus) return () => { alive = false }
    fetch(`/api/game/${league}/${gameId}/lead`)
      .then(r => r.json())
      .then(d => { if (alive) { setLead(d?.lead || null); setFrozen(!!d?.frozen); setState(d?.state || null) } })
      .catch(() => { if (alive) setLead(null) })
    return () => { alive = false }
  }, [league, gameId, final, focus])

  useEffect(() => {
    if (focus && lead && ref.current) ref.current.scrollIntoView({ block: 'start' })
  }, [focus, lead])

  if (hidden) return null
  if (lead === undefined) return (
    <div className="rounded-xl bg-zinc-900 p-4 space-y-2 animate-pulse">
      <div className="h-4 bg-zinc-800 rounded w-5/6" />
      <div className="h-3 bg-zinc-800 rounded w-full" />
      <div className="h-24 bg-zinc-800 rounded w-full" />
    </div>
  )
  if (!lead) return null

  const f = lead.featured
  const share = async () => {
    const url = window.location.origin + lead.links.share
    try {
      if (navigator.share) { await navigator.share({ title: lead.headline, url }); setShared('Shared'); return }
      await navigator.clipboard.writeText(url)
      setShared('Link copied')
    } catch { setShared(null) }
  }

  return (
    <article ref={ref} id="story" className="rounded-xl bg-zinc-900 p-4 space-y-4 scroll-mt-20">
      <header className="space-y-1.5">
        <p className="text-[11px] uppercase tracking-wider text-zinc-500">{lead.header}</p>
        <h2 className="text-lg font-bold leading-snug text-zinc-100">{lead.headline}</h2>
        <p className="text-sm leading-relaxed text-zinc-300">{lead.body}</p>
        {frozen && (
          <p className="text-xs text-amber-300/90">Pregame story, as published before the game. Live and final results are below.</p>
        )}
      </header>

      <section className="space-y-1">
        <h3 className="text-sm font-semibold text-zinc-100">{lead.window_title}</h3>
        <p className="text-sm leading-relaxed text-zinc-300">{lead.window_text}</p>
      </section>

      <section className="space-y-3 rounded-lg border border-zinc-800 p-3">
        <div className="flex items-baseline justify-between gap-2">
          <p className="text-sm font-semibold text-zinc-100">{f.player} · {f.market_label} · {num(f.line)}</p>
          <p className="text-[11px] text-zinc-500 whitespace-nowrap">{f.provider}</p>
        </div>
        <div className="grid grid-cols-3 gap-2 text-center">
          {f.windows.map(w => (
            <div key={w.games} className="rounded-md bg-zinc-800/60 py-2">
              <p className="text-[10px] uppercase tracking-wider text-zinc-500">Last {w.games}</p>
              <p className="text-sm font-bold text-zinc-100 tabular-nums">{w.cleared}/{w.games}</p>
              <p className="text-[11px] text-zinc-400 tabular-nums">{w.pct}%</p>
            </div>
          ))}
        </div>
        <FeaturedChart bars={f.chart} line={f.line} label={f.market_label} />
        <div className="overflow-x-auto">
          <table className="w-full min-w-[280px] text-sm">
            <thead>
              <tr className="text-[11px] uppercase tracking-wider text-zinc-500">
                <th className="py-1 text-left font-medium">Game</th>
                <th className="py-1 text-right font-medium">{f.market_label}</th>
                <th className="py-1 text-right font-medium">vs {num(f.line)}</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {f.last_five.map(r => (
                <tr key={r.date} className="border-t border-zinc-800">
                  <td className="py-1.5 text-zinc-300">{shortDate(r.date)} · {r.opponent}</td>
                  <td className="py-1.5 text-right text-zinc-100">{num(r.value)}</td>
                  <td className={`py-1.5 text-right ${r.diff > 0 ? 'text-emerald-400' : 'text-zinc-400'}`}>{signed(r.diff)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-[11px] leading-relaxed text-zinc-500">{lead.caveat}</p>
      </section>

      {lead.stakes.length > 0 && (
        <section className="space-y-1">
          <h3 className="text-sm font-semibold text-zinc-100">What’s at stake?</h3>
          <p className="text-sm leading-relaxed text-zinc-300">{lead.stakes.join(' ')}</p>
        </section>
      )}

      <nav className="flex flex-wrap gap-2 text-sm">
        <Link href={lead.links.history} className="rounded-full bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500">
          Explore {f.player.split(' ').slice(-1)[0]}’s history
        </Link>
        <a href={lead.links.props} className="rounded-full border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500">View all game props</a>
        <button onClick={share} className="rounded-full border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500">
          {shared || 'Share'}
        </button>
      </nav>

      <footer className="text-[11px] leading-relaxed text-zinc-500 space-y-0.5">
        <p>Story updated {stamp(lead.updated_at)}{lead.logs_through ? ` · Game logs through ${shortDate(lead.logs_through)}` : ''}</p>
        <p>Line from {f.provider}, captured {stamp(f.captured_at)}</p>
      </footer>
    </article>
  )
}
