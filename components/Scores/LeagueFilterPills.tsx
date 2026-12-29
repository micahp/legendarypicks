import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import SportIcon from '../SportIcon'
import LiveDot from '../LiveDot'

/**
 * The scoreboard's sport filter: a row of pills, one per sport, replacing the
 * native league <select> it used to sit beside.
 *
 * Why sports and not leagues: the old dropdown offered sixteen leagues, most
 * of which are really the same sport to a reader deciding what to watch
 * (five soccer entries, two tennis, two football). A sport pill maps onto
 * what the board actually does — fetch every league of that sport, show each
 * league's section as before. `All` keeps meaning "every league we carry".
 *
 * The mapping is explicit and exported so the URL contract can keep its
 * promise: `?league=` still accepts every legacy league value (and now also
 * the sport names) and resolves to the corresponding sport pill. NFL and NCAAF
 * URLs also select the matching football league on the scoreboard.
 *
 * Each pill is a real <button> with `aria-pressed`, so keyboard users tab to
 * it and press Enter/Space, and assistive tech hears the on/off state —
 * the native select's affordances without its popup. Icons come from the
 * shared components/SportIcon (inline Material Design paths, no new
 * dependency) and are aria-hidden: the visible label is the accessible name.
 */
export type SportFilter =
  | 'All' | 'Basketball' | 'Baseball' | 'Hockey' | 'Football'
  | 'Soccer' | 'Tennis' | 'MMA' | 'Esports'

export type ScoreFilter = SportFilter | 'NFL' | 'NCAAF'

const FOOTBALL_FILTERS = [
  { value: 'Football', label: 'All football' },
  { value: 'NFL', label: 'NFL' },
  { value: 'NCAAF', label: 'College football' },
] as const
const FOOTBALL_MENU_WIDTH = 176

export const SPORTS: { name: SportFilter }[] = [
  { name: 'All' },
  { name: 'Basketball' },
  { name: 'Baseball' },
  { name: 'Hockey' },
  { name: 'Football' },
  { name: 'Soccer' },
  { name: 'Tennis' },
  { name: 'MMA' },
  { name: 'Esports' },
]

// Every legacy league value the URL ever carried, resolved to its sport.
// The keys are the old <select> options (the LEAGUES list this file replaces).
export const LEAGUE_TO_SPORT: Record<string, SportFilter> = {
  'All': 'All',
  'NBA': 'Basketball',
  'MLB': 'Baseball',
  'NHL': 'Hockey',
  'NFL': 'Football',
  'NCAAF': 'Football',
  'UEFA Nations League': 'Soccer',
  'International Friendlies': 'Soccer',
  'Leagues Cup': 'Soccer',
  'MLS': 'Soccer',
  'Liga MX': 'Soccer',
  'FIFA World Cup': 'Soccer',
  'ATP': 'Tennis',
  'WTA': 'Tennis',
  'UFC': 'MMA',
  'Call of Duty': 'Esports',
}

// `?league=` accepts both the sport names this control writes and every
// legacy league value; anything else was and stays ignored (no silent
// default — an unknown value must not flip the board to All).
export function sportForQuery(value: string): SportFilter | null {
  if ((SPORTS as { name: string }[]).some((s) => s.name === value)) return value as SportFilter
  return LEAGUE_TO_SPORT[value] ?? null
}

// API keys (the LEAGUE_KEYS vocabulary on the page) fetched for each sport.
// `All` is expanded by the page against its own LEAGUE_KEYS, so this map
// carries only the concrete sports.
export const SPORT_FETCH_KEYS: Record<Exclude<SportFilter, 'All'>, string[]> = {
  'Basketball': ['nba'],
  'Baseball': ['mlb'],
  'Hockey': ['nhl'],
  'Football': ['nfl', 'ncaaf'],
  'Soccer': ['unl', 'friendlies', 'lcup', 'mls', 'ligamx', 'wc'],
  'Tennis': ['atp', 'wta'],
  'MMA': ['ufc'],
  'Esports': ['cod'],
}

// The raw league codes the API stamps on games (Game.league), per sport —
// what the live-score poll needs to know which board sections belong to the
// selected sport.
export const SPORT_LEAGUE_CODES: Record<Exclude<SportFilter, 'All'>, string[]> = {
  'Basketball': ['NBA'],
  'Baseball': ['MLB'],
  'Hockey': ['NHL'],
  'Football': ['NFL', 'NCAAF'],
  'Soccer': ['UNL', 'FRIENDLIES', 'LCUP', 'MLS', 'LIGAMX', 'WC'],
  'Tennis': ['ATP', 'WTA'],
  'MMA': ['UFC'],
  'Esports': ['COD'],
}

// A Live pill ahead of the sports, replacing the rail that used to sit above the date control
// (Micah, 2026-10-08). It narrows whatever sport is picked to what is in progress right now;
// the page passes it only while something is live (or the filter is on, so it can be turned off).
export interface LivePill {
  count: number
  active: boolean
  onToggle: () => void
}

export default function LeagueFilterPills({
  value,
  onChange,
  live,
}: {
  value: ScoreFilter
  onChange: (filter: ScoreFilter) => void
  live?: LivePill
}) {
  const sportValue = sportForQuery(value)
  const footballButton = useRef<HTMLButtonElement>(null)
  const footballMenu = useRef<HTMLDivElement>(null)
  const [menuPosition, setMenuPosition] = useState<{ left: number; top: number } | null>(null)

  useEffect(() => {
    if (!menuPosition) return
    if (sportValue !== 'Football') {
      setMenuPosition(null)
      return
    }
    footballMenu.current?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus({ preventScroll: true })
    const dismiss = () => setMenuPosition(null)
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target as Node
      if (!footballButton.current?.contains(target) && !footballMenu.current?.contains(target)) dismiss()
    }
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      dismiss()
      footballButton.current?.focus()
    }
    document.addEventListener('pointerdown', handlePointerDown)
    document.addEventListener('keydown', handleEscape)
    window.addEventListener('resize', dismiss)
    window.addEventListener('scroll', dismiss, true)
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown)
      document.removeEventListener('keydown', handleEscape)
      window.removeEventListener('resize', dismiss)
      window.removeEventListener('scroll', dismiss, true)
    }
  }, [menuPosition, sportValue])

  const toggleFootball = () => {
    if (sportValue !== 'Football') {
      onChange('Football')
      return
    }
    if (menuPosition) {
      setMenuPosition(null)
      return
    }
    const rect = footballButton.current?.getBoundingClientRect()
    if (!rect) return
    setMenuPosition({
      left: Math.max(8, Math.min(rect.left, window.innerWidth - FOOTBALL_MENU_WIDTH - 8)),
      top: rect.bottom + 6,
    })
  }

  return (
    <div
      role="group"
      aria-label="Filter scoreboard by sport"
      /* Keep pills on one line; the parent scroll rail handles overflow and
         provides arrow controls when the row does not fit. */
      className="flex w-max min-w-full gap-2"
    >
      {live ? (
        <button
          type="button"
          aria-pressed={live.active}
          onClick={live.onToggle}
          className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1.5 text-sm font-medium transition-colors ${
            live.active
              ? 'border-red-500/40 bg-red-500/15 text-red-300'
              : 'border-zinc-800 bg-zinc-900/60 text-zinc-300 hover:border-red-500/40 hover:text-red-300'
          }`}
        >
          <LiveDot />
          Live
          {live.count > 0 ? <span className="tabular-nums text-xs opacity-80">{live.count}</span> : null}
        </button>
      ) : null}
      {SPORTS.map((sport) => {
        const active = sportValue === sport.name
        const isFootball = sport.name === 'Football'
        const hasFootballMenu = isFootball && active
        return (
          <button
            type="button"
            key={sport.name}
            ref={isFootball ? footballButton : undefined}
            aria-pressed={active}
            aria-expanded={hasFootballMenu ? Boolean(menuPosition) : undefined}
            aria-controls={hasFootballMenu && menuPosition ? 'scoreboard-football-leagues' : undefined}
            onClick={isFootball ? toggleFootball : () => { setMenuPosition(null); onChange(sport.name) }}
            className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1.5 text-sm font-medium transition-colors ${
              active
                ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                : 'border-zinc-800 bg-zinc-900/60 text-zinc-500 hover:border-zinc-700 hover:text-zinc-300'
            }`}
          >
            <SportIcon league={sport.name} className="h-4 w-4" />
            {sport.name}
            {hasFootballMenu && (
              <svg aria-hidden="true" className="h-3 w-3" viewBox="0 0 12 12" fill="currentColor">
                <path d="M2 4h8L6 8z" />
              </svg>
            )}
          </button>
        )
      })}
      {menuPosition && sportValue === 'Football' && createPortal(
        <div id="scoreboard-football-leagues" ref={footballMenu} role="group" aria-label="Football leagues"
          style={{ ...menuPosition, width: FOOTBALL_MENU_WIDTH }}
          className="fixed z-50 rounded-xl border border-zinc-700 bg-zinc-900 p-1.5 shadow-xl">
          {FOOTBALL_FILTERS.map((option) => (
            <button key={option.value} type="button" aria-pressed={value === option.value}
              onClick={() => {
                onChange(option.value)
                setMenuPosition(null)
                footballButton.current?.focus({ preventScroll: true })
              }}
              className="block w-full rounded-lg px-3 py-2 text-left text-sm text-zinc-300 hover:bg-zinc-800 aria-pressed:bg-emerald-500/10 aria-pressed:text-emerald-300">
              {option.label}
            </button>
          ))}
        </div>,
        document.body,
      )}
    </div>
  )
}
