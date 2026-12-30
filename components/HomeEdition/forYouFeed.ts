// What Home's For You shows, worked out from data the page already has
// (docs/specifications/HOME-FOR-YOU-COMMUNITY.md). Pure: no fetches, no React, so the page and the
// tests share one selector. Every item rests on a real record: the fan's own cards
// (/api/collectibles/me), their winner picks (/api/sports/picks/me), the next-goal market of a live
// NHL game (/api/sports/live-picks/options) and the edition's scoreboard. Nothing is labeled local:
// LP has no neighborhood or team-community data, so the filters are leagues.
import type { EditorialImage, HomeClip, SlateGame, StoryCard } from './types'

export type Side = 'A' | 'B' | 'D'
export interface PickRow {
  matchKey: string; league: string; side: Side | string; teamA?: string; teamB?: string
  createdAt?: number; lockAt?: number | null; settledAt?: number | null; result?: string | null
}
export interface CardPhoto { url: string; credit?: string | null; focal?: { x: number; y: number } | null }
export interface EarnedCard {
  code: string; kind: string; league: string; gameId: string; subject: string; name: string
  team?: string | null; teamName?: string | null; color?: string | null; altColor?: string | null
  jersey?: string | null; ribbon: string; away?: string | null; home?: string | null; gameDate?: string | null
  lockedAt?: number | null; eventAt?: number | null; eventLabel?: string | null; statLine?: string | null
  rarity?: { count: number; total: number; percent: number | null; text: string } | null
  signature?: string | null; status?: string; createdAt?: number | null; photo?: CardPhoto | null
}
export interface Skater { athleteId: string; name: string; short?: string; jersey?: string; seasonGoals?: number; shots?: number; photo?: CardPhoto | null }
export interface LiveTeam { abbrev: string; name?: string | null; score?: number | string | null; skaters: Skater[] }
export interface LivePick {
  athleteId: string; athleteName?: string | null; team?: string | null; lockedAt?: number | null
  result?: string | null; settledAt?: number | null; photo?: CardPhoto | null
}
export interface LiveOptions { league: string; gameId: string; state: string; open: boolean; teams: LiveTeam[]; picks: LivePick[] }

// Remote reads: undefined while loading, 'error' when the request failed, otherwise the data.
export type Remote<T> = T | undefined | 'error'

// The leagues whose winner picks the server takes (routers/games/predictions.py _SPORTS) and that
// the game page's Community tab covers (components/Game/Community.tsx supportsCrowd).
export const PICK_LEAGUES = ['nfl', 'nba', 'ncaaf', 'nhl', 'mlb', 'mls', 'wc', 'lcup']
export const DRAW_LEAGUES = ['mls', 'wc', 'lcup']
export const NEXT_GOAL_LEAGUES = ['nhl']
export const RECENT_CARD_MS = 3 * 24 * 3600 * 1000
export const MAX_LIVE_PICKS = 2
export const QUESTION_SKATERS = 2
const UNPLAYABLE = /postpon|cancel|suspend|delay/i

export const keyOf = (league: string, gameId: string) => `${league}:${gameId}`
export const leagueLabel = (league: string) =>
  ({ nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'NCAAF', mlb: 'MLB', mls: 'MLS', wc: 'World Cup', lcup: 'Leagues Cup' } as Record<string, string>)[league] || league.toUpperCase()

export type Item =
  | { kind: 'earned'; key: string; league: string; card: EarnedCard; game?: SlateGame; image: CardPhoto | EditorialImage | null; imageSlot: 'story' | 'mobile' }
  | { kind: 'live_pick'; key: string; league: string; game: SlateGame; pick: 'next_goal' | 'winner'; name: string; team: string | null; photo: CardPhoto | null; progress: string }
  | { kind: 'live_question'; key: string; league: string; game: SlateGame; teams: LiveTeam[] }
  | { kind: 'upcoming'; key: string; league: string; game: SlateGame; pick: PickRow | null }
  // A play from a game under way, with the current score and the fan's pick in that game if any.
  | { kind: 'live_moment'; key: string; league: string; game: SlateGame; clip: HomeClip; progress: string | null }

export interface Feed {
  filters: string[]                // 'All' then league codes, in the order they first appear
  groups: Item[][]                 // non-empty groups only; the page draws a band between them
  shownPicks: string[]             // match keys of winner picks this feed shows (Your Picks skips them)
  failed: ('picks' | 'cards')[]    // reads that failed, so an empty result is never mistaken for one
}

export interface FeedInput {
  games: SlateGame[]; stories: StoryCard[]
  picks: Remote<PickRow[]>; cards: Remote<EarnedCard[]>
  live: Record<string, Remote<LiveOptions>>   // by game_id
  chosen?: string[] | null                    // leagues the fan kept under Personalize; null = all
  filter?: string                             // 'All' or a league code
  hold?: string | null                        // match key of a winner pick just saved: keep it showing
  now?: number
  // Home (December 30 order): the newest stored plays of live games, by game key in feed order,
  // become live moments; and the winner question moves to the Upcoming section (upcoming: false).
  moments?: Record<string, HomeClip[]>
  upcoming?: boolean
}
export const MAX_MOMENTS = 3

const lastName = (name: string) => {
  const parts = name.trim().split(/\s+/)
  return parts.length > 1 ? parts.slice(1).join(' ') : parts[0]
}
export const possessive = (name: string) => (/s$/i.test(name) ? `${name}’` : `${name}’s`)

export function earnedHeadline(card: EarnedCard): string {
  if (card.subject === 'team') return `You called the ${card.teamName || card.team || card.name} win`
  return card.ribbon === 'Next goal scorer' ? `You called ${possessive(lastName(card.name))} goal` : `You called it on ${card.name}`
}

// "8 of 31 fans picked McDavid to score that goal." The counts are LP picks graded against the
// same goal (or the same game, for a winner card); never a local or league-wide audience.
export function earnedCrowd(card: EarnedCard): string | null {
  const r = card.rarity
  if (!r || !r.total) return null
  const who = card.subject === 'team' ? (card.teamName || card.team || card.name) : lastName(card.name)
  const what = card.subject === 'team' ? `picked the ${who}` : card.ribbon === 'Next goal scorer' ? `picked ${who} to score that goal` : `picked ${who}`
  if (r.count === 1 && r.total === 1) return `You were the only fan who ${what}.`
  return `${r.count.toLocaleString('en-US')} of ${r.total.toLocaleString('en-US')} fans ${what}.`
}

// The final line a winner card stores ("EDM 4, CGY 2"), read back into teams and scores.
export function parseStatLine(line?: string | null): { away: string; awayScore: number; home: string; homeScore: number } | null {
  const m = /^(\S+) (\d+), (\S+) (\d+)$/.exec((line || '').trim())
  return m ? { away: m[1], awayScore: Number(m[2]), home: m[3], homeScore: Number(m[4]) } : null
}

const score = (v: unknown) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)) ? null : Number(v))

function standing(game: SlateGame, side: string): string | null {
  const away = score(game.away.score), home = score(game.home.score)
  if (away === null || home === null || (side !== 'A' && side !== 'B')) return null
  const mine = side === 'A' ? away : home, theirs = side === 'A' ? home : away
  return mine > theirs ? 'leading' : mine < theirs ? 'trailing' : 'tied'
}

const pickedName = (p: PickRow, game: SlateGame) =>
  p.side === 'A' ? (p.teamA || game.away.name || game.away.abbrev) : p.side === 'B' ? (p.teamB || game.home.name || game.home.abbrev) : 'Draw'

const startMs = (g: SlateGame) => { const t = Date.parse(g.start_time || ''); return Number.isFinite(t) ? t : null }

export function forYouFeed(input: FeedInput): Feed {
  const { games, stories, live } = input
  const now = input.now ?? Date.now()
  const picks = Array.isArray(input.picks) ? input.picks : []
  const cards = Array.isArray(input.cards) ? input.cards : []
  const mine = new Map(picks.map((p) => [p.matchKey, p]))
  const gameOf = (league: string, id: string) => games.find((g) => g.league === league && String(g.game_id) === String(id))

  // 1. Personal activity: the fan's newest card earned on a pick in the last three days.
  const earned: Item[] = []
  const card = cards.find((c) => c.kind === 'called_it' && c.status !== 'void' &&
    now - Number(c.createdAt || c.eventAt || 0) <= RECENT_CARD_MS)
  if (card) {
    const story = stories.find((s) => s.league === card.league && String(s.game_id) === String(card.gameId) && s.image)
    earned.push({ kind: 'earned', key: `card:${card.code}`, league: card.league, card,
      // The story photo (library "story" slot) first: it is a game photo, not the card's portrait again.
      game: gameOf(card.league, card.gameId), image: story?.image || card.photo || null, imageSlot: story?.image ? 'story' : 'mobile' })
  }

  // 2. Live: the fan's picks in games under way, then the next-goal question of a live NHL game.
  const livePicks: Item[] = []
  const questions: Item[] = []
  for (const game of games.filter((g) => g.state === 'in')) {
    const opts = live[String(game.game_id)]
    const ready = opts && opts !== 'error' ? opts : null
    const open = ready?.picks.find((p) => p.settledAt === null || p.settledAt === undefined)
    if (open) {
      const skater = ready!.teams.flatMap((t) => t.skaters).find((s) => s.athleteId === open.athleteId)
      const shots = skater?.shots
      livePicks.push({ kind: 'live_pick', key: `goal:${game.league}:${game.game_id}`, league: game.league, game, pick: 'next_goal',
        name: open.athleteName || skater?.name || 'Your skater', team: open.team || null, photo: open.photo || null,
        progress: ['Your pick to score next', Number.isFinite(shots) ? `${shots} ${shots === 1 ? 'shot' : 'shots'}` : null].filter(Boolean).join(' · ') })
    }
    const p = mine.get(keyOf(game.league, game.game_id))
    if (p && !p.result) {
      const state = standing(game, String(p.side))
      livePicks.push({ kind: 'live_pick', key: `win:${p.matchKey}`, league: game.league, game, pick: 'winner',
        name: pickedName(p, game), team: p.side === 'A' ? game.away.abbrev : p.side === 'B' ? game.home.abbrev : null, photo: null,
        progress: ['Your pick to win', state].filter(Boolean).join(' · ') })
    }
    if (!game.stale && ready && ready.open && !open && NEXT_GOAL_LEAGUES.includes(game.league) && !questions.length) {
      const teams = ready.teams.map((t) => ({ ...t, skaters: t.skaters.slice(0, QUESTION_SKATERS) })).filter((t) => t.skaters.length)
      if (teams.length) questions.push({ kind: 'live_question', key: `ask:${game.league}:${game.game_id}`, league: game.league, game, teams })
    }
  }
  // Newest first by start: a fan's newest-started game is the one they are most likely watching.
  livePicks.sort((a, b) => (startMs((b as { game: SlateGame }).game) || 0) - (startMs((a as { game: SlateGame }).game) || 0))
  // Live moments: a stored play in a game under way. The fan's winner pick in that game rides on
  // the moment instead of showing twice; moments with the fan's pick come first.
  const moments: Item[] = []
  for (const [key, clips] of Object.entries(input.moments || {})) {
    const game = games.find((g) => keyOf(g.league, String(g.game_id)) === key && g.state === 'in')
    const clip = clips.find((c) => c.kind === 'play')
    if (!game || !clip) continue
    const winner = livePicks.find((it) => it.kind === 'live_pick' && it.pick === 'winner' && keyOf(it.game.league, String(it.game.game_id)) === key)
    moments.push({ kind: 'live_moment', key: `moment:${key}`, league: game.league, game, clip,
      progress: winner && winner.kind === 'live_pick' ? `Your pick · ${winner.name} to win${/·/.test(winner.progress) ? ` · ${winner.progress.split(' · ').pop()}` : ''}` : null })
    if (winner) livePicks.splice(livePicks.indexOf(winner), 1)
  }
  moments.sort((a, b) => Number(!!(b as { progress: string | null }).progress) - Number(!!(a as { progress: string | null }).progress))
  const liveGroup = [...moments.slice(0, MAX_MOMENTS), ...livePicks.slice(0, MAX_LIVE_PICKS), ...questions]

  // 3. Upcoming: the next game the fan has not picked, else their next picked one.
  const upcoming = games
    .filter((g) => !g.stale && g.state === 'pre' && PICK_LEAGUES.includes(g.league) && !UNPLAYABLE.test(`${g.status || ''} ${g.status_detail || ''}`))
    .filter((g) => { const t = startMs(g); return t !== null && t > now })
    .sort((a, b) => (startMs(a)! - startMs(b)!) || String(a.game_id).localeCompare(String(b.game_id)))
  // A pick the fan just saved stays in place, with its confirmation, until they move on.
  const held = input.hold ? upcoming.find((g) => keyOf(g.league, g.game_id) === input.hold) : undefined
  const next = held || upcoming.find((g) => !mine.has(keyOf(g.league, g.game_id))) || upcoming[0]
  const upcomingGroup: Item[] = next && input.upcoming !== false
    ? [{ kind: 'upcoming', key: `next:${next.league}:${next.game_id}`, league: next.league, game: next, pick: mine.get(keyOf(next.league, next.game_id)) || null }]
    : []

  // Filters: All plus each league that has an item, kept to the leagues chosen under Personalize.
  const all = [earned, liveGroup, upcomingGroup]
  const chosen = input.chosen && input.chosen.length ? input.chosen : null
  const kept = all.map((g) => g.filter((it) => !chosen || chosen.includes(it.league)))
  const leagues: string[] = []
  kept.flat().forEach((it) => { if (!leagues.includes(it.league)) leagues.push(it.league) })
  const filter = input.filter && input.filter !== 'All' && leagues.includes(input.filter) ? input.filter : 'All'
  const groups = kept.map((g) => g.filter((it) => filter === 'All' || it.league === filter)).filter((g) => g.length)
  const shownPicks = groups.flat().flatMap((it) =>
    it.kind === 'live_pick' && it.pick === 'winner' ? [keyOf(it.game.league, it.game.game_id)]
      : it.kind === 'live_moment' && it.progress ? [keyOf(it.game.league, it.game.game_id)]
      : it.kind === 'upcoming' && it.pick ? [it.pick.matchKey] : [])
  const failed: Feed['failed'] = []
  if (input.picks === 'error') failed.push('picks')
  if (input.cards === 'error') failed.push('cards')
  return { filters: leagues.length ? ['All', ...leagues] : [], groups, shownPicks, failed }
}

// "Tonight, 9 PM CT" / "Today, 1 PM CT" / "Tomorrow, 7 PM CT" / "Sat, 7 PM CT", in Central time.
export function startLabel(iso: string | null | undefined, now = Date.now()): { when: string; question: string } {
  const t = Date.parse(iso || '')
  if (!Number.isFinite(t)) return { when: '', question: 'Who wins?' }
  const day = (ms: number) => new Date(ms).toLocaleDateString('en-CA', { timeZone: 'America/Chicago' })
  const hour = Number(new Date(t).toLocaleString('en-US', { hour: 'numeric', hour12: false, timeZone: 'America/Chicago' }))
  const clock = new Date(t).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago' }).replace(':00', '')
  if (day(t) === day(now)) {
    return hour >= 17 ? { when: `Tonight, ${clock} CT`, question: 'Who wins tonight?' } : { when: `Today, ${clock} CT`, question: 'Who wins today?' }
  }
  if (day(t) === day(now + 24 * 3600 * 1000)) return { when: `Tomorrow, ${clock} CT`, question: 'Who wins tomorrow?' }
  const wd = new Date(t).toLocaleDateString('en-US', { weekday: 'short', timeZone: 'America/Chicago' })
  return { when: `${wd}, ${clock} CT`, question: 'Who wins?' }
}

// "12m ago", "3h ago", "2d ago".
export function shortAgo(ms: number | null | undefined, now = Date.now()): string {
  if (!ms || !Number.isFinite(ms)) return ''
  const m = Math.max(0, Math.round((now - ms) / 60000))
  if (m < 1) return 'just now'
  if (m < 60) return `${m}m ago`
  const h = Math.round(m / 60)
  return h < 24 ? `${h}h ago` : `${Math.round(h / 24)}d ago`
}

// The library stores each photo's position as object-position percentages worked out for one slot
// box (backend/editorial_images.py focal_for: the face centered across and a third of the way down).
// Our box is wider and shorter than the slot the photo came from, so reusing those percentages can
// cut off the face. This recovers the face point from the slot's numbers and the image's own size,
// then places it a little above the middle of our box and across in the part the card does not
// cover (the left ~62%).
export const SLOT_BOX = { mobile: { w: 358, h: 340 }, story: { w: 358, h: 201 } }
export function anchor(focal: { x: number; y: number } | null | undefined, natural: { w: number; h: number },
  box: { w: number; h: number }, slot: { w: number; h: number }) {
  const point = (full: number, size: number, pct: number, want: number) =>
    full - size < 1 ? want : ((pct / 100) * (full - size) + want * size) / full
  const s = Math.max(slot.w / natural.w, slot.h / natural.h)
  const fx = point(natural.w * s, slot.w, focal?.x ?? 50, 0.5)
  const fy = point(natural.h * s, slot.h, focal?.y ?? 35, 0.3)
  const b = Math.max(box.w / natural.w, box.h / natural.h)
  const W = natural.w * b, H = natural.h * b
  const place = (full: number, size: number, f: number, want: number) =>
    full - size < 1 ? 50 : Math.round(Math.min(1, Math.max(0, (f * full - want * size) / (full - size))) * 1000) / 10
  return { x: place(W, box.w, fx, 0.31), y: place(H, box.h, fy, 0.4) }
}
