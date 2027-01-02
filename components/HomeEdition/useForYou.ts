// The reads behind Home's For You (docs/specifications/HOME-FOR-YOU-COMMUNITY.md). Each is one
// request on page load: the fan's winner picks (shared with Your Picks so the page asks once), their
// cards, and up to MAX_MARKETS NHL games. Recheck pending markets on scoreboard
// updates: a goal may stand for several minutes before settlement.
// A failed read stays distinct from an empty result.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { Wallet } from './Rewards'
import { authFetch } from '../../lib/session'
import { getDeviceId } from '../../lib/deviceId'
import type { SlateGame, StoryCard } from './types'
import { NEXT_GOAL_LEAGUES, forYouFeed, keyOf } from './forYouFeed'
import type { EarnedCard, Feed, LiveOptions, PickRow, Remote } from './forYouFeed'

export const PICK_READ_LEAGUES = 'nfl,nba,nhl,ncaaf'
export const MAX_MARKETS = 2
const CHOSEN_KEY = 'lp.forYou.leagues'

const device = () => ({ 'X-Device-Id': getDeviceId() })

export interface PicksState { picks: Remote<PickRow[]>; refresh: () => Promise<PickRow[] | null> }

export function useMyPicks(): PicksState {
  const [picks, setPicks] = useState<Remote<PickRow[]>>(undefined)
  const refresh = useCallback(async () => {
    try {
      const r = await fetch(`/api/sports/picks/me?leagues=${PICK_READ_LEAGUES}`, { headers: device() })
      if (!r.ok) throw new Error(String(r.status))
      const d = await r.json()
      const rows: PickRow[] = Array.isArray(d?.picks) ? d.picks : []
      setPicks(rows)
      return rows
    } catch {
      setPicks('error')
      return null
    }
  }, [])
  useEffect(() => { refresh() }, [refresh])
  return { picks, refresh }
}

function useCollection() {
  const [wallet, setWallet] = useState<Wallet>()
  const [revision, refresh] = useState(0)
  const refreshCollection = useCallback(() => refresh(v => v + 1), [])
  const [packs, setPacks] = useState<string[]>([])
  const [cards, setCards] = useState<Remote<EarnedCard[]>>(undefined)
  useEffect(() => {
    const ctl = new AbortController()
    authFetch('/api/collectibles/me', { headers: device(), signal: ctl.signal })
      .then(async (r) => {
        // 503 means collectibles are not set up on this server: there is nothing to show, not a failure.
        if (r.status === 503) return setCards([])
        if (!r.ok) throw new Error(String(r.status))
        const d = await r.json()
        setWallet(d.rewards)
        setPacks(Array.isArray(d?.packs) ? d.packs.filter(p => p.code && !p.openedAt).map(p => p.code) : [])
        setCards(Array.isArray(d?.cards) ? d.cards : [])
      })
      .catch((e) => { if (e?.name !== 'AbortError') setCards('error') })
    return () => ctl.abort()
  }, [revision])
  return { cards, packs, wallet, setWallet, refreshCollection }
}

export function useMyCards() { return useCollection().cards }

type Markets = Record<string, Remote<LiveOptions>>
const unsettled = (m: Remote<LiveOptions>) => !!m && m !== 'error' && m.picks.some((p) => p.settledAt == null)

// Live NHL games to read the next-goal market for: games with an unsettled next-goal pick, then
// the fan's picked games, then by start.
export function marketGames(games: SlateGame[], picks: Remote<PickRow[]>, live: Markets = {}): SlateGame[] {
  const picked = new Set(Array.isArray(picks) ? picks.map((p) => p.matchKey) : [])
  return games
    .filter((g) => g.state === 'in' && NEXT_GOAL_LEAGUES.includes(g.league))
    .sort((a, b) => Number(unsettled(live[String(b.game_id)])) - Number(unsettled(live[String(a.game_id)]))
      || Number(picked.has(keyOf(b.league, b.game_id))) - Number(picked.has(keyOf(a.league, a.game_id)))
      || String(a.start_time || '').localeCompare(String(b.start_time || '')))
    .slice(0, MAX_MARKETS)
}

export function useLiveMarkets(games: SlateGame[], picks: Remote<PickRow[]>) {
  const [live, setLive] = useState<Markets>({})
  const versions = useRef<Record<string, number>>({})
  const applied = useRef<Record<string, number>>({})
  const latest = useRef(live)
  latest.current = live
  const scores = useRef<Record<string, string>>({})
  // `saved`: the read that follows a saved pick. If it fails the question stays, so the fan sees
  // why the pick is not shown yet, and the next refresh reads the market again.
  const read = useCallback(async (league: string, gameId: string, saved = false) => {
    const version = (versions.current[gameId] || 0) + 1
    versions.current[gameId] = version
    try {
      const q = new URLSearchParams({ league, gameId })
      const r = await fetch(`/api/sports/live-picks/options?${q}`, { headers: device() })
      if (!r.ok) throw new Error(String(r.status))
      const d: LiveOptions = await r.json()
      if (!Array.isArray(d?.picks) || !Array.isArray(d?.teams)) throw new Error('bad market response')
      // A newer read may still fail, so an older answer counts until a newer one arrives.
      if (version > (applied.current[gameId] || 0)) {
        applied.current[gameId] = version
        setLive((m) => ({ ...m, [gameId]: d }))
      }
      return d
    } catch {
      if (saved) { delete scores.current[gameId]; return null }
      // Keep the fan's pick on screen, but close the question until a read succeeds.
      if (versions.current[gameId] === version) setLive((m) => {
        const last = m[gameId]
        return { ...m, [gameId]: last && last !== 'error' ? { ...last, open: false } : 'error' }
      })
      return null
    }
  }, [])
  useEffect(() => {
    if (picks === undefined) return
    const next: Record<string, string> = {}
    for (const game of marketGames(games, picks, latest.current)) {
      const id = String(game.game_id)
      const score = JSON.stringify([game.away.score, game.home.score])
      const market = latest.current[id]
      // A closed market can open with no goal: at puck drop, or after a failed read.
      if (scores.current[id] !== score || market === 'error' || (market && !market.open) || unsettled(market)) {
        void read(game.league, id)
      }
      next[id] = score
    }
    scores.current = next
  }, [games, picks, read])
  return { live, read }
}

// The leagues the fan keeps in For You (Personalize), stored on this device. Null means all.
export function useChosenLeagues(): [string[] | null, (next: string[] | null) => void] {
  const [chosen, setChosen] = useState<string[] | null>(null)
  useEffect(() => {
    try {
      const raw = localStorage.getItem(CHOSEN_KEY)
      const parsed = raw ? JSON.parse(raw) : null
      if (Array.isArray(parsed) && parsed.every((x) => typeof x === 'string')) setChosen(parsed)
    } catch { /* unreadable storage: show every league */ }
  }, [])
  const save = useCallback((next: string[] | null) => {
    setChosen(next)
    try {
      if (next && next.length) localStorage.setItem(CHOSEN_KEY, JSON.stringify(next))
      else localStorage.removeItem(CHOSEN_KEY)
    } catch { /* the choice still applies until the page reloads */ }
  }, [])
  return [chosen, save]
}

// One shape, not a union: the project compiles without strictNullChecks, where a union on `ok`
// does not narrow.
export interface SaveResult { ok: boolean; error: string | null }

export async function postWinnerPick(league: string, matchKey: string, side: string): Promise<SaveResult> {
  try {
    const r = await fetch('/api/sports/picks', {
      method: 'POST', headers: { 'Content-Type': 'application/json', ...device() },
      body: JSON.stringify({ league, matchKey, side }),
    })
    if (r.ok) return { ok: true, error: null }
    const d = await r.json().catch(() => null)
    return { ok: false, error: typeof d?.error === 'string' ? d.error : `The pick was not saved (HTTP ${r.status}).` }
  } catch {
    return { ok: false, error: 'The pick was not saved. Check your connection and try again.' }
  }
}

export async function postNextGoalPick(league: string, gameId: string, athleteId: string): Promise<SaveResult> {
  try {
    const r = await fetch('/api/sports/live-picks', {
      method: 'POST', headers: { 'Content-Type': 'application/json', ...device() },
      body: JSON.stringify({ league, gameId, athleteId }),
    })
    if (r.ok) return { ok: true, error: null }
    const d = await r.json().catch(() => null)
    return { ok: false, error: typeof d?.error === 'string' ? d.error : `The pick was not saved (HTTP ${r.status}).` }
  } catch {
    return { ok: false, error: 'The pick was not saved. Check your connection and try again.' }
  }
}

// Everything For You needs, read once on the page. Home calls this so Your Picks can share the
// picks read and leave out the picks For You already shows.

export interface ForYouState {
  wallet?: Wallet
  setWallet?: (next: Wallet) => void
  refreshCollection?: () => void
  packs?: string[]
  feed: Feed; filter: string; setFilter: (f: string) => void
  chosen: string[] | null; setChosen: (next: string[] | null) => void
  leagues: string[]   // every league For You could show, before Personalize
  picks: PicksState; readLive: (league: string, gameId: string) => Promise<LiveOptions | null>
  loading: boolean
  // A pick the server confirmed in this visit: the winner pick's match key (kept showing until the
  // fan moves on) and the game of a next-goal pick (its row says it was saved).
  held: string | null; setHeld: (key: string | null) => void
  savedGoal: string | null; setSavedGoal: (gameId: string | null) => void
}

export function useForYou(games: SlateGame[], stories: StoryCard[]): ForYouState {
  const picks = useMyPicks()
  const { cards, packs, wallet, setWallet, refreshCollection } = useCollection()
  const { live, read } = useLiveMarkets(games, picks.picks)
  const readLive = useCallback((league: string, gameId: string) => read(league, gameId, true), [read])
  const [chosen, setChosen] = useChosenLeagues()
  const [filter, setFilter] = useState('All')
  const [held, setHeld] = useState<string | null>(null)
  const [savedGoal, setSavedGoal] = useState<string | null>(null)
  // Only the markets still being read: another game's last answer may be old.
  const markets = Object.fromEntries(marketGames(games, picks.picks, live).map((g) => [String(g.game_id), live[String(g.game_id)]]))
  const base = { games, stories, picks: picks.picks, cards, live: markets }
  const feed = forYouFeed({ ...base, chosen, filter, hold: held })
  const leagues = forYouFeed(base).filters.slice(1)
  const loading = picks.picks === undefined || cards === undefined
  return { packs, wallet, setWallet, refreshCollection, feed, filter: feed.filters.includes(filter) ? filter : 'All', setFilter, chosen, setChosen, leagues, picks, readLive, loading,
    held, setHeld, savedGoal, setSavedGoal }
}

// The final score of a card's game when it is no longer on today's scoreboard: one read of that
// day's games (GET /api/{league}/games?date=), matched by the ESPN id the card stores.
export interface FinalScore { away: string; home: string; awayScore: number; homeScore: number; final: boolean }
export function useFinalScore(league: string, gameId: string, date: string | null | undefined, skip: boolean): FinalScore | null {
  const [score, setScore] = useState<FinalScore | null>(null)
  useEffect(() => {
    if (skip || !date || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return
    const ctl = new AbortController()
    fetch(`/api/${encodeURIComponent(league)}/games?date=${date}`, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((rows) => {
        const g = Array.isArray(rows) ? rows.find((x) => String(x?.detail_game_id) === String(gameId) || String(x?.game_id) === String(gameId)) : null
        const a = Number(g?.away?.score), h = Number(g?.home?.score)
        if (g && g.away?.abbrev && g.home?.abbrev && Number.isFinite(a) && Number.isFinite(h)) {
          setScore({ away: g.away.abbrev, home: g.home.abbrev, awayScore: a, homeScore: h, final: g.state === 'post' || g.completed === true })
        }
      })
      .catch(() => { /* the line keeps the matchup and date */ })
    return () => ctl.abort()
  }, [league, gameId, date, skip])
  return score
}
