import Link from 'next/link'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { SlateGame } from './types'
import { LEAGUE_LABEL, num } from './format'
import { teamColor } from '../../lib/teamColors'
import TeamLogo from '../TeamLogo'

// The horizontal scoreboard under the header (ESPN/Real style). Only live games reach this strip.
function TeamLine({ league, abbrev, score }: { league: string; abbrev: string; score: number | null }) {
  return (
    <div className="flex items-center gap-2">
      <TeamLogo league={league} team={abbrev} size={18}
        fallback={<span className="h-[18px] w-[18px] shrink-0 rounded-[4px] ring-1 ring-inset ring-white/20" style={{ background: teamColor(league, abbrev) }} aria-hidden />} />
      <span className="text-sm font-bold tracking-tight text-lp-text">{abbrev}</span>
      {score != null && <span className="ml-auto pl-3 text-sm font-extrabold tabular-nums text-lp-text">{num(score)}</span>}
    </div>
  )
}

export default function ScoreStrip({ games }: { games: SlateGame[] }) {
  const rail = useRef<HTMLDivElement>(null)
  const [canGoBack, setCanGoBack] = useState(false)
  const [canGoForward, setCanGoForward] = useState(false)
  const measure = useCallback(() => {
    const element = rail.current
    if (!element) return
    setCanGoBack(element.scrollLeft > 1)
    setCanGoForward(element.scrollLeft + element.clientWidth < element.scrollWidth - 1)
  }, [])

  useEffect(() => {
    measure()
    const element = rail.current
    if (!element || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [games, measure])

  if (!games.length) return null
  const scroll = (direction: -1 | 1) => {
    const element = rail.current
    if (element) element.scrollBy({ left: direction * element.clientWidth * 0.8, behavior: 'smooth' })
  }
  return (
    <section aria-label="Live games" className="relative -mx-4 sm:mx-0">
      <div className="flex items-stretch">
        <div className="relative hidden shrink-0 items-center pr-4 text-sm font-extrabold text-lp-text sm:flex">
          <span className={canGoBack ? 'invisible' : undefined}>Live</span>
          {canGoBack && (
            <button type="button" onClick={() => scroll(-1)} aria-label="Previous games"
              className="absolute inset-0 flex items-center justify-center border-r border-lp-line text-lp-text hover:bg-lp-sunk">
              <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M15 6l-6 6 6 6" /></svg>
            </button>
          )}
        </div>
        <div ref={rail} onScroll={measure} className="flex min-w-0 flex-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {games.map((g) => (
              <Link key={`${g.league}:${g.game_id}`} href={g.link}
                className="min-w-[120px] shrink-0 px-2 py-2 hover:bg-lp-sunk">
                <div className="mb-1 flex items-center justify-between gap-1">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-lp-muted">{LEAGUE_LABEL[g.league] || g.league}</span>
                  {g.stale ? <span className="text-xs text-lp-muted">Score not refreshed</span> : <span className="text-xs font-semibold text-lp-live">{g.status_detail || g.clock || 'Live'}</span>}
                </div>
                <TeamLine league={g.league} abbrev={g.away.abbrev} score={g.away.score} />
                <TeamLine league={g.league} abbrev={g.home.abbrev} score={g.home.score} />
              </Link>
          ))}
        </div>
        <button type="button" onClick={() => scroll(1)} aria-label="More games" disabled={!canGoForward}
          className="hidden shrink-0 items-center border-l border-lp-line px-3 text-lp-text hover:bg-lp-sunk disabled:invisible sm:flex">
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M9 6l6 6-6 6" /></svg>
        </button>
      </div>
    </section>
  )
}
