import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'

// The pregame story lead (docs/STRATEGY-pregame-stories.md): one verified comparison beside
// one featured prop. Built server-side from our own rows by backend/story_lead.py; this
// component only lays it out. Nothing here computes a number.
// It only renders on the game page, so it repeats neither the matchup line nor the
// update/capture stamps, and the featured prop sits flat in the story card, not in a card of its own.

interface Window { games: number; cleared: number; pct: number }
interface Row { date: string; opponent: string; value: number; diff: number }
interface Bar { date: string; opponent: string; value: number; cleared: boolean }
type RankedCard = Omit<StoryLead, 'alternatives' | 'stakes' | 'updated_at'>
const cardKey = ({ featured: f }: RankedCard) => `${f.player_id}:${f.market}:${f.line}`

export interface StoryLead {
  alternatives?: RankedCard[]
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

function shortDate(day: string) {
  const d = new Date(day + 'T12:00:00Z')
  return isNaN(d.getTime()) ? day : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
}

// Bars oldest → newest, left to right, against the one threshold every result is read by.
function FeaturedChart({ bars, line, label }: { bars: Bar[]; line: number; label: string }) {
  const shown = [...bars].reverse()
  const dots = shown.filter(b => b.value === 0).length >= shown.length / 3
  const center = (i: number) => pad + (i + 0.5) * bw
  const max = Math.max(line * 1.25, ...shown.map(b => b.value)) || 1
  const W = 320, H = 132, pad = 18
  const bw = (W - pad) / shown.length
  const y = (v: number) => H - (v / max) * (H - 14)
  // A narrow last bar has no room for a centred team name, so that one ends at the chart edge.
  const edge = (i: number) => i === shown.length - 1 && bw < 24
  return (
    <figure className="mx-auto w-full max-w-[520px] space-y-1">
      <svg viewBox={`0 0 ${W} ${H + 14}`} className="w-full" role="img"
        aria-label={`${label} in the last ${shown.length} games against a line of ${num(line)}`}>
        {shown.map((b, i) => (
          <g key={b.date + i}>
            <title>{shortDate(b.date)} · {b.opponent} · {num(b.value)}</title>
            {dots || b.value === 0 ? (
              <circle cx={center(i)} cy={y(b.value)} r={3.6}
                className={b.cleared ? 'fill-emerald-500' : 'fill-zinc-400'} />
            ) : <rect x={pad + i * bw + 1.5} y={y(b.value)} width={Math.max(bw - 3, 2)} height={H - y(b.value)}
              rx={1.5} className={b.cleared ? 'fill-emerald-500/80' : 'fill-zinc-600'} />}
            {(shown.length <= 10 || i % 3 === 1) && (
              <text x={edge(i) ? W : center(i)} y={H + 13} textAnchor={edge(i) ? 'end' : 'middle'} className="fill-zinc-500" fontSize="8">{b.opponent}</text>
            )}
          </g>
        ))}
        <line x1={pad} x2={W} y1={y(line)} y2={y(line)} strokeDasharray="4 3" className="stroke-amber-300" strokeWidth={1.2} />
        <text x={0} y={y(line) + 3} className="fill-amber-300" fontSize="8">{num(line)}</text>
      </svg>
      <figcaption className="text-[11px] text-zinc-500">
        Last {shown.length} games, oldest to newest. Green marks cleared {num(line)}.
      </figcaption>
    </figure>
  )
}

export const isFinalState = (state?: string | null) => ['post', 'final', 'completed'].includes((state || '').toLowerCase())

interface Angle {
  scores?: number[]
  phase: 'live' | 'final'
  headline: string
  resolution?: { text: string } | null
}

export default function GameStoryLead({ league, gameId, focus, state, tick, onContext, requestedCard }: {
  league: string; gameId: string; focus?: boolean; state?: string | null; tick?: string
  requestedCard?: string
  onContext?: (context: { key: string; lines: string[] }) => void
}) {
  const [current, setCurrent] = useState<Angle | null>(null)
  const live = ['in', 'live', 'in_progress'].includes(state || '')
  const [apiState, setApiState] = useState<string | null>(null)
  const final = isFinalState(state) || isFinalState(apiState)
  const [lead, setLead] = useState<StoryLead | null | undefined>(undefined)
  const [frozen, setFrozen] = useState(false)
  const [shared, setShared] = useState<string | null>(null)
  const [selected, setSelected] = useState(requestedCard)
  useEffect(() => { setSelected(requestedCard); setShared(null) }, [requestedCard])
  const touch = useRef<{ x: number; y: number } | null>(null)
  const ref = useRef<HTMLElement>(null)

  useEffect(() => {
    let alive = true
    setCurrent(null)
    fetch(`/api/game/${league}/${gameId}/lead`)
      .then(r => r.json())
      .then(d => { if (alive) { setLead(d?.lead || null); setFrozen(!!d?.frozen); setCurrent(d?.current || null); setApiState(d?.state || null) } })
      .catch(() => { if (alive) setLead(null) })
    return () => { alive = false }
  }, [league, gameId, state, tick])

  useEffect(() => {
    if (focus && lead && ref.current) ref.current.scrollIntoView({ block: 'start' })
  }, [focus, lead])

  useEffect(() => {
    if (onContext && lead && !frozen && state === 'pre') {
      onContext({ key: `${league}/${gameId}`, lines: lead.stakes })
    }
  }, [onContext, league, gameId, lead, frozen, state])

  if (lead === undefined) return (
    <div className="rounded-xl bg-zinc-900 p-4 space-y-2 animate-pulse">
      <div className="h-4 bg-zinc-800 rounded w-5/6" />
      <div className="h-3 bg-zinc-800 rounded w-full" />
      <div className="h-24 bg-zinc-800 rounded w-full" />
    </div>
  )
  const active = current && (!tick || !current.scores || current.scores.join('-') === tick) &&
     !(final && current.phase !== 'final') && !(live && current.phase === 'final')
  const top = current && active ? (
    <header className="space-y-2">
      <h2 className="text-2xl font-black leading-tight text-zinc-100">{current.headline}</h2>
      {current.resolution && <p className="text-sm text-zinc-300">{current.resolution.text}</p>}
    </header>
  ) : null
  if (!lead || (final && !focus && !active)) return top

  const cards: RankedCard[] = [lead, ...(lead.alternatives || [])]
  const found = selected ? cards.findIndex(c => cardKey(c) === selected) : 0
  const index = Math.max(found, 0)
  const card = cards[index]
  const f = card.featured
  const choose = (next: number) => {
    setSelected(cardKey(cards[(next + cards.length) % cards.length]))
    setShared(null)
  }
  const share = async () => {
    const url = window.location.origin + card.links.share + '&card=' + encodeURIComponent(cardKey(card))
    try {
      if (navigator.share) { await navigator.share({ title: card.headline, url }); setShared('Shared'); return }
      await navigator.clipboard.writeText(url)
      setShared('Link copied')
    } catch { setShared(null) }
  }

  const original = (
    <article ref={ref} id="story" className="rounded-xl bg-zinc-900 p-4 space-y-3 scroll-mt-20"
      aria-label="Featured props"
      onTouchStart={e => {
        const t = e.touches[0]
        touch.current = e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null
      }}
      onTouchCancel={() => { touch.current = null }}
      onTouchEnd={e => {
        const start = touch.current
        touch.current = null
        if (!start || cards.length < 2) return
        const dx = e.changedTouches[0].clientX - start.x
        const dy = e.changedTouches[0].clientY - start.y
        if (Math.abs(dx) >= 44 && Math.abs(dx) > 1.5 * Math.abs(dy)) choose(index + (dx < 0 ? 1 : -1))
      }}>
      {found < 0 && <p role="status" className="text-sm text-amber-300">That line is no longer featured. Showing the top prop.</p>}
      {cards.length > 1 && (
        <nav aria-label="Featured prop carousel" className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wide text-zinc-400">Featured <span className="hidden sm:inline">prop </span> {index + 1}/{cards.length}</span>
          <div className="flex items-center">
            {cards.map((c, i) => (
              <button type="button" key={cardKey(c)} aria-label={`Show ${c.featured.player} ${c.featured.market_label}`}
                aria-current={i === index ? 'true' : undefined} onClick={() => choose(i)}
                className="flex h-10 w-6 items-center justify-center">
                <span className={`h-2 w-2 rounded-full ${i === index ? 'bg-emerald-400' : 'bg-zinc-600'}`} />
              </button>
            ))}
            {[-1, 1].map(step => (
              <button key={step} type="button" onClick={() => choose(index + step)}
                aria-label={step === 1 ? 'Next prop' : 'Previous prop'}
                className="flex h-11 shrink-0 items-center border-l border-lp-line px-3 text-lp-text hover:bg-lp-sunk">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"
                  className={step < 0 ? 'rotate-180' : undefined} aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
              </button>
            ))}
          </div>
        </nav>
      )}
      <header className="space-y-1.5">
        <h2 aria-live="polite" className="text-lg font-bold leading-snug text-zinc-100">{card.headline}</h2>
        <p className="hidden md:block text-sm leading-relaxed text-zinc-300">{card.body}</p>
        {(frozen || live || final) && (
          <p className="text-xs text-amber-300/90">Original pregame research · Published before the game</p>
        )}
      </header>

      <div className="grid items-center gap-4 md:grid-cols-[2fr_3fr]">
        <section className="space-y-2 min-w-0">
          <h3 className="hidden md:block text-sm font-semibold text-zinc-100">{card.window_title}</h3>
          <p className="hidden md:block text-sm leading-relaxed text-zinc-300">{card.window_text}</p>

          <div className="flex flex-wrap items-baseline justify-between gap-2">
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
        </section>
        <FeaturedChart bars={f.chart} line={f.line} label={f.market_label} />
      </div>
      <details key={cardKey(card)}>
        <summary className="cursor-pointer text-sm font-semibold text-zinc-300">View analysis and last 5 games</summary>
        <p className="md:hidden mt-2 text-sm leading-relaxed text-zinc-300">{card.body}</p>
        <h3 className="md:hidden mt-2 text-sm font-semibold text-zinc-100">{card.window_title}</h3>
        <p className="md:hidden mt-2 text-sm leading-relaxed text-zinc-300">{card.window_text}</p>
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
      </details>
      <p className="text-[11px] leading-relaxed text-zinc-400">{card.caveat}</p>

      <nav className="flex flex-wrap gap-2 text-xs sm:text-sm">
        <Link href={card.links.history} className="rounded-full bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-500">
          Explore {f.player.replace(/\s+(?:jr\.?|sr\.?|ii|iii|iv|v)$/i, '').split(' ').slice(-1)[0]}’s history
        </Link>
        <a href={card.links.props} className="rounded-full border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500">View all game props</a>
        <button onClick={share} className="rounded-full border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500">
          {shared || 'Share'}
        </button>
      </nav>
    </article>
  )
  if (!frozen && !live && !final && !active) return original
  return <div className="space-y-3">
    {top}
    {focus ? original : (
      <details>
        <summary className="cursor-pointer text-sm font-semibold text-zinc-300">
          Pregame research · {lead.featured.player} · {lead.featured.market_label} {num(lead.featured.line)}
        </summary>
        {original}
      </details>
    )}
  </div>
}
