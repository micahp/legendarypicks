// One ordering for the homepage's game content, shared by phone and desktop
// (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md). Pure: it reads the edition, the latest
// live refresh and the clips, and returns Live → Upcoming → Past. It writes no sentence and
// infers no game state; a piece it cannot join to a game stays in its existing section.
import type { Edition, HomeClip, Lead, LiveFeed, ResearchCard, ResearchRow, SlateGame, StoryCard } from './types'
import { hockeyDate, nhlCode, type GoalVideo, type NhlRecap } from '../../lib/nhlGoals'

export type Phase = 'live' | 'upcoming' | 'past'
export type Flag = 'canceled' | 'postponed' | 'suspended' | 'delayed'
export const PHASES: Phase[] = ['live', 'upcoming', 'past']

// Join key: league + canonical LP detail game id (the edition already resolved provider ids).
export const gameKey = (league: string, id: string | number) => `${league}:${id}`
export const keyOf = (g: { league: string; game_id: string | number }) => gameKey(g.league, g.game_id)

const FLAG_TEXT: [Flag, RegExp][] = [
  ['canceled', /cancel|abandon|forfeit|no contest/i], ['postponed', /postpon/i],
  ['suspended', /suspend/i], ['delayed', /delay/i],
]

export function flagOf(g: SlateGame): Flag | null {
  if (g.flag) return g.flag
  const text = `${g.status || ''} ${g.status_detail || ''}`
  return FLAG_TEXT.find(([, re]) => re.test(text))?.[0] || null
}

// Called off: the game was not played on this date.
const isOff = (g: SlateGame) => ['canceled', 'postponed'].includes(flagOf(g) || '')

// The label a schedule shows for a game. A cancellation is never "Final".
export function flagLabel(flag: Flag | null): string | null {
  return flag ? flag[0].toUpperCase() + flag.slice(1) : null
}

const hasScore = (g: SlateGame) => typeof g.home.score === 'number' && typeof g.away.score === 'number'

// Authoritative scoreboard state, with explicit exceptions first. Canceled, postponed and
// suspended games stay in the schedule (score strip, Today's games) and out of the phases.
// A finished game without a confirmed score is not Past yet. A late start is not Live.
export function phaseOf(g: SlateGame): Phase | null {
  const flag = flagOf(g)
  if (flag === 'canceled' || flag === 'postponed' || flag === 'suspended') return null
  if (g.state === 'in') return 'live'
  if (g.state === 'pre') return 'upcoming'
  if (g.state === 'post') return hasScore(g) ? 'past' : null
  return null
}

export function liveStrip(games: SlateGame[], active: string[], follows: string[] = []) {
  const picked = new Set(active)
  const followed = (g: SlateGame) => [g.home, g.away].some(t => follows.includes(gameKey(g.league, t.abbrev)))
  const margin = (g: SlateGame) => hasScore(g) ? Math.abs(g.home.score! - g.away.score!) : Infinity
  return games.filter(g => phaseOf(g) === 'live').sort((a, b) =>
    Number(picked.has(keyOf(b))) - Number(picked.has(keyOf(a))) ||
    Number(followed(b)) - Number(followed(a)) || margin(a) - margin(b) || cmp(keyOf(a), keyOf(b)))
}

const ms = (iso: string | null | undefined) => {
  const t = iso ? Date.parse(iso) : NaN
  return Number.isFinite(t) ? t : null
}
const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0)

// ---------------------------------------------------------------------------- moments

const LATE: Record<string, number> = { nfl: 4, ncaaf: 4, nhl: 3, nba: 4 }

// "Changed the game": a play that changes a late game: a tie, a lead change, or (football) a
// score that brings the margin within one possession, 1–8 points. Compares the scores
// immediately before and after the play alone (a touchdown row's extra point is kept apart as
// `conversion`); never today's score or a clip title. Unknown without both. A touchdown is not
// enough on its own: that only makes the clip a highlight (isHighlight).
export function isBigPlay(league: string, s: HomeClip['play_score']): boolean {
  if (!s || !s.before || !(s.period >= (LATE[league] || 99))) return false
  const before = s.before.home - s.before.away
  const after = s.home - s.away
  if (s.turnover && Math.abs(before) <= 8) return true
  if (before === after) return false
  if (after === 0) return true // tied it
  if (before !== 0 && Math.sign(before) !== Math.sign(after)) return true // lead change
  if (before === 0) return true // go-ahead from a tie
  if (league === 'nfl' || league === 'ncaaf') return Math.abs(after) <= 8 && Math.abs(before) > 8
  return false
}

// Whether a verified play ranks ahead of ordinary plays: one that changed the game, or any
// touchdown or takeaway with a verified score. This orders clips; only isBigPlay earns the label.
export function isHighlight(league: string, s: HomeClip['play_score']): boolean {
  return isBigPlay(league, s) || !!(s?.before && (s.touchdown || s.turnover))
}

// The period as each sport says it: Q4 and OT in football and basketball, P3 and OT in hockey.
export function periodLabel(league: string, period: number): string {
  const football = ['nfl', 'ncaaf'].includes(league)
  const hockey = league === 'nhl'
  const regulation = hockey ? 3 : 4
  if (period > regulation) return period === regulation + 1 ? 'OT' : `${period - regulation}OT`
  return `${hockey ? 'P' : football || ['nba', 'wnba', 'ncaab'].includes(league) ? 'Q' : 'P'}${period}`
}

// The try written into a touchdown's row, said once after the play's own score.
export function conversionText(c: { points: number }) {
  return c.points === 2 ? 'two-point try good' : c.points === 1 ? 'extra point good' : 'try no good'
}

// One verified play in words: "At the play: Q4 1:37 · CLE 19–20 BAL · extra point good, 20–20".
// The score is the play's own; the try comes after it; "Changed the game" only from isBigPlay.
export function playLine(g: { league: string; away: { abbrev: string }; home: { abbrev: string } }, s: HomeClip['play_score']): string | null {
  if (!s) return null
  const parts = [`At the play: ${periodLabel(g.league, s.period)}${s.clock ? ` ${s.clock}` : ''}`,
    `${g.away.abbrev} ${s.away}–${s.home} ${g.home.abbrev}`]
  if (s.conversion) parts.push(`${conversionText(s.conversion)}, ${s.conversion.away}–${s.conversion.home}`)
  if (isBigPlay(g.league, s)) parts.push('Changed the game')
  return parts.join(' · ')
}

// The Witching Hour: two or more NFL games live at once, in the fourth quarter or overtime,
// within one possession.
export function witchingHour(games: SlateGame[]): boolean {
  return games.filter((g) => g.league === 'nfl' && phaseOf(g) === 'live' && (g.period || 0) >= 4 && hasScore(g)
    && Math.abs((g.home.score as number) - (g.away.score as number)) <= 8).length >= 2
}

export const clipKey = (c: HomeClip) => `${c.league}:${c.game_id}:${c.provider}:${c.clip_id}`
const clipTime = (c: HomeClip) => ms(c.occurred_at) ?? ms(c.published_at) ?? ms(c.first_seen ?? null)

// Repeated provider versions collapse by game and verified play id, otherwise by source and
// clip id. A playable version wins over a link to the same play. Compilations stay separate.
export function dedupeClips(clips: HomeClip[]): HomeClip[] {
  const rank = (c: HomeClip) => (c.playback.kind === 'link' ? 1 : 0)
  const out = new Map<string, HomeClip>()
  for (const c of clips) {
    const k = c.kind === 'play' && c.play_id ? `${c.league}:${c.game_id}:play:${c.play_id}` : clipKey(c)
    const prev = out.get(k)
    if (!prev || rank(c) < rank(prev) || (!prev.poster && c.poster && rank(c) === rank(prev))) {
      // Keep whatever the earlier version knew that this one does not.
      out.set(k, prev ? { ...c, play_score: c.play_score || prev.play_score, poster: c.poster || prev.poster } : c)
    }
  }
  return Array.from(out.values())
}

// NHL goal clips lack wall times. Within one game each verified goal increases the
// combined score, so a provider ID cannot put the opener ahead of the latest goal.
function goalOrder(a: HomeClip, b: HomeClip) {
  if (a.league !== 'nhl' || b.league !== 'nhl' || a.game_id !== b.game_id || !a.play_score || !b.play_score) return 0
  return (b.play_score.away + b.play_score.home) - (a.play_score.away + a.play_score.home)
}

// Newest verified play first, late game-changing plays ahead of the rest; single plays before
// game compilations; stable by key.
export function orderMoments(clips: HomeClip[]): HomeClip[] {
  return [...clips].sort((a, b) =>
    Number(isBigPlay(b.league, b.play_score)) - Number(isBigPlay(a.league, a.play_score))
    || Number(isHighlight(b.league, b.play_score)) - Number(isHighlight(a.league, a.play_score))
    || Number(a.kind === 'compilation') - Number(b.kind === 'compilation')
    || (clipTime(b) ?? 0) - (clipTime(a) ?? 0)
    || goalOrder(a, b)
    || cmp(clipKey(a), clipKey(b)))
}

// ---------------------------------------------------------------------------- the feed

export interface GameItem {
  key: string; phase: Phase; game: SlateGame; flag: Flag | null
  lead: Lead | null; editorialRank: number | null
  preview: StoryCard | null; recap: StoryCard | null; stories: StoryCard[]
  card: ResearchCard | null; clips: HomeClip[]; big: boolean
}
export interface GameFeed {
  live: GameItem[]; upcoming: GameItem[]; past: GameItem[]
  witching: boolean
  slides: Lead[]; featuredKey: string | null
  // Pieces the game cards do not show: they stay in their existing sections.
  unmatched: { stories: StoryCard[]; discoveries: Lead[]; free: ResearchCard[] }
  order: string[] // every placed game, Live → Upcoming → Past
}
// While a clip plays, games keep the phase and position they had when it started, so a
// refresh never moves or replaces the playing node; badges still read the fresh game.
export type Pin = Record<string, { phase: Phase; index: number; held?: GameItem; playing?: GameItem }>

export interface FeedInput {
  edition: Pick<Edition, 'scoreboard' | 'lead' | 'discoveries' | 'stories' | 'free_research' | 'recent_finals'>
  scoreboard?: SlateGame[]
  clips?: HomeClip[]
  pin?: Pin | null
}

// The edition is built once a day, so its game states age. The live scoreboard says which games
// have started; a game no longer on it is over once its start time has passed. A canceled,
// postponed or unread pregame game offers nothing. `withdrawn`: games seen canceled or postponed
// that have since left the slate; they were never played, so they do not become finals.
export function reconcileEdition(e: Edition, scoreboard: SlateGame[], now = Date.now(), withdrawn: string[] = []): Edition {
  const games = new Map(scoreboard.map(g => [keyOf(g), g] as const))
  const leads = e.lead ? [e.lead, ...e.discoveries] : e.discoveries
  const starts = new Map([...e.scoreboard, ...leads].map(g => [keyOf(g), g.start_time] as const))
  const begun = (iso: string | null | undefined) => { const t = ms(iso); return t !== null && t <= now }
  const stateOf = (key: string) => games.get(key)?.state || (begun(starts.get(key)) ? 'post' : 'pre')
  const off = new Set([...withdrawn, ...e.scoreboard.filter(isOff).map(keyOf)])
  const available = (item: { league: string; game_id: string | number }) => {
    const game = games.get(keyOf(item))
    if (!game) return !off.has(keyOf(item))
    return phaseOf(game) !== null && !(game.stale && game.state === 'pre')
  }
  const freeze = (lead: Lead): Lead => {
    const game = games.get(keyOf(lead))
    const state = game || lead.state !== 'post' ? stateOf(keyOf(lead)) : 'post'
    if (state === 'pre' || (state === lead.state && lead.frozen)) return lead
    return { ...lead, state, frozen: true, current: undefined,
      // Gone from the slate is not a final anyone confirmed: the label must not say so.
      unconfirmed: !game && state !== lead.state ? true : lead.unconfirmed,
      links: { ...lead.links, share: game?.link || `/game/${lead.league}/${lead.game_id}` } }
  }
  const gone = (key: string) => !games.has(key) && off.has(key)
  const rows = e.research?.rows.filter(r => !begun(r.start_time) && !gone(keyOf(r)))
  return { ...e, scoreboard,
    trending: e.trending.map(t => {
      if (!t.game_id) return t
      const key = gameKey(t.league, t.game_id)
      const game = games.get(key)
      if (game ? !game.stale && phaseOf(game) === 'upcoming' : stateOf(key) === 'pre' && !gone(key)) return t
      return { ...t, line: null, history: `/player/${t.player_id}?league=${t.league}&market=${t.market}` }
    }),
    lead: e.lead && available(e.lead) ? freeze(e.lead) : null,
    discoveries: e.discoveries.filter(available).map(freeze),
    free_research: e.free_research.filter(available).map(card => (
      card.frozen || stateOf(keyOf(card)) === 'pre' ? card : { ...card, frozen: true })),
    stories: e.stories.filter(s => s.kind !== 'preview' || games.has(keyOf(s)) || !begun(s.start_time))
      .map(s => (s.kind !== 'preview' || !s.lead?.featured || available(s) ? s : { ...s, lead: { ...s.lead, featured: undefined } })),
    // Same object while nothing started: the research section reads the server again on a change.
    research: !rows || rows.length === e.research.rows.length ? e.research : { ...e.research, rows, trimmed: true },
  }
}

export function buildGameFeed({ edition, scoreboard, clips = [], pin }: FeedInput): GameFeed {
  const games = new Map<string, SlateGame>()
  for (const g of [...(scoreboard || edition.scoreboard), ...(edition.recent_finals || [])]) {
    if (!games.has(keyOf(g))) games.set(keyOf(g), g)
  }
  for (const entry of Object.values(pin || {})) {
    const held = entry.held
    if (held && !games.has(held.key)) games.set(held.key, { ...held.game, stale: true })
  }
  const leads = (edition.lead ? [edition.lead, ...edition.discoveries] : edition.discoveries)
  const leadBy = new Map<string, { lead: Lead; rank: number }>()
  leads.forEach((l, rank) => { if (!leadBy.has(keyOf(l))) leadBy.set(keyOf(l), { lead: l, rank }) })
  const storiesBy = new Map<string, StoryCard[]>()
  for (const s of edition.stories) {
    const k = keyOf(s)
    storiesBy.set(k, [...(storiesBy.get(k) || []), s])
  }
  const cardBy = new Map<string, ResearchCard>()
  for (const c of edition.free_research) if (!cardBy.has(keyOf(c))) cardBy.set(keyOf(c), c)
  const clipsBy = new Map<string, HomeClip[]>()
  for (const c of dedupeClips(clips)) {
    const k = gameKey(c.league, c.game_id)
    clipsBy.set(k, [...(clipsBy.get(k) || []), c])
  }

  const items: GameItem[] = []
  for (const [key, game] of Array.from(games.entries())) {
    const phase = pin?.[key]?.held ? pin[key].phase : phaseOf(game)
    if (!phase) continue
    const flag = flagOf(game)
    const l = leadBy.get(key)
    const stories = storiesBy.get(key) || []
    const ordered = pin?.[key]?.playing?.clips || orderMoments(clipsBy.get(key) || [])
    items.push({
      key, phase, game, flag, lead: l?.lead || null, editorialRank: l ? l.rank : null,
      preview: stories.find((s) => s.kind !== 'recap') || null,
      recap: stories.find((s) => s.kind === 'recap') || null,
      stories, card: cardBy.get(key) || null, clips: ordered,
      big: ordered.some((c) => isBigPlay(c.league, c.play_score)),
    })
  }

  const byPhase = (p: Phase) => items.filter((i) => i.phase === p)
  const newest = (i: GameItem) => Math.max(...i.clips.map((c) => clipTime(c) ?? 0), 0)
  const live = byPhase('live').sort((a, b) => Number(b.big) - Number(a.big) || newest(b) - newest(a)
    || (ms(a.game.start_time) ?? 0) - (ms(b.game.start_time) ?? 0) || cmp(a.key, b.key))
  const upcoming = byPhase('upcoming').sort((a, b) => (ms(a.game.start_time) ?? Infinity) - (ms(b.game.start_time) ?? Infinity)
    || (a.editorialRank ?? Infinity) - (b.editorialRank ?? Infinity) || cmp(a.key, b.key))
  // No source records when a game ended, so finals fall back to the verified recap time,
  // then the scheduled start, newest first.
  const finished = (i: GameItem) => ms(i.recap?.story_time) ?? ms(i.game.start_time) ?? 0
  const past = byPhase('past').sort((a, b) => finished(b) - finished(a) || cmp(a.key, b.key))
  // A saved place counts only in the phase it was saved for: a game that arrives from another
  // phase goes last, so it cannot push the playing card out of the visible set.
  const place = (i: GameItem) => (pin?.[i.key]?.phase === i.phase ? pin[i.key].index : Number.MAX_SAFE_INTEGER)
  const pinned = (list: GameItem[]) => pin ? [...list].sort((a, b) => place(a) - place(b)) : list
  const phases = { live: pinned(live), upcoming: pinned(upcoming), past: pinned(past) }

  // Keep editorial order within each group. Research that can still inform a pick opens
  // the carousel ahead of frozen lines, independently of the score and highlight ordering.
  const rank = (l: Lead) => {
    const g = games.get(keyOf(l))
    const state = g?.state ?? l.state
    if (state === 'pre' && !l.frozen && !g?.stale && !l.unconfirmed) return 0
    return state === 'post' ? 2 : 1
  }
  const slides = Array.from(leadBy.values()).map(({ lead }) => lead)
    .filter(l => !games.has(keyOf(l)) || !!phaseOf(games.get(keyOf(l))!))
    .sort((a, b) => rank(a) - rank(b))

  const placed = new Set(items.map((i) => i.key))
  // Only an upcoming card shows the pregame research itself (headline, line, windows). Once a
  // game is live or final its card shows the frozen line or the graded result, so the
  // discovery and the free chart stay in their own sections, where the chart lives.
  const researchShown = new Set(items.filter((i) => i.phase === 'upcoming').map((i) => i.key))
  return {
    ...phases,
    witching: witchingHour(Array.from(games.values())),
    slides, featuredKey: slides[0] ? keyOf(slides[0]) : null,
    unmatched: {
      stories: edition.stories.filter((s) => !placed.has(keyOf(s))),
      discoveries: edition.discoveries.filter((l) => !researchShown.has(keyOf(l))),
      free: edition.free_research.filter((c) => !researchShown.has(keyOf(c))),
    },
    order: [...phases.live, ...phases.upcoming, ...phases.past].map((i) => i.key),
  }
}

export function pinOf(feed: GameFeed, singleKey?: string): Pin {
  const pin: Pin = {}
  for (const p of PHASES) feed[p].forEach((i, index) => {
    const playing = singleKey && i.clips.some(c => clipKey(c) === singleKey) ? i : undefined
    pin[i.key] = { phase: p, index, playing, held: !singleKey && p === 'live' ? i : playing }
  })
  return pin
}

// ---------------------------------------------------------------------------- live refresh

const STATE_RANK: Record<string, number> = { pre: 0, in: 1, post: 2 }

// The edition is already visible when the first live response arrives.
export function editionFeed(e: Pick<Edition, 'generated_at' | 'day' | 'scoreboard'> & Partial<Pick<Edition, 'absent'>>): LiveFeed {
  const failed = Object.keys(e.absent || {}).filter(k => /^scoreboard_[^_]+$/.test(k)).map(k => k.slice('scoreboard_'.length))
  return { contract: 'home-live-v1', generated_at: e.generated_at, day: e.day,
    scoreboard: e.scoreboard, clips: [], failed }
}

// Use the current slate only. Historical finals and an incomplete refresh cannot
// unlock continuous playback while a game may still be scheduled or underway.
export function recapQueue(feed: GameFeed, live: LiveFeed | null): HomeClip[] {
  if (!live || live.failed?.length || feed.live.length || feed.upcoming.length ||
      Object.keys(live.absent || {}).some(k => k.startsWith('scoreboard_'))) return []
  const slate = live.scoreboard.filter(g => !isOff(g))
  if (!slate.length || slate.some(g => g.stale || flagOf(g) || phaseOf(g) !== 'past')) return []
  const keys = new Set(slate.map(keyOf))
  return feed.past.filter(i => keys.has(i.key)).flatMap(i => i.clips.filter(c => c.kind === 'play' || c.playback.kind === 'youtube'))
}

export function needsRefresh(feed: LiveFeed): boolean {
  return !!feed.failed?.length || feed.scoreboard.some(g => g.stale || g.state === 'in' || g.state === 'pre')
}

// No live response arrived. Scores under way, and games whose start has passed, are unread, so
// their pregame offers close. A game that has not started keeps its offer.
export function markUnread(feed: LiveFeed, now = Date.now()): LiveFeed {
  const unread = (g: SlateGame) => !g.stale && (g.state === 'in' || (g.state === 'pre' && (ms(g.start_time) ?? Infinity) <= now))
  return feed.scoreboard.some(unread)
    ? { ...feed, scoreboard: feed.scoreboard.map((g) => (unread(g) ? { ...g, stale: true } : g)) } : feed
}

// The day's edition has rows for a league the live feed has failed to read since midnight.
export function fillFailed(feed: LiveFeed, e: Pick<Edition, 'day' | 'scoreboard'>): LiveFeed {
  if (feed.day !== e.day || !feed.failed?.length) return feed
  const have = new Set(feed.scoreboard.map(keyOf))
  const rows = e.scoreboard.filter((g) => feed.failed.includes(g.league) && !have.has(keyOf(g)))
  return rows.length ? { ...feed, scoreboard: [...feed.scoreboard, ...rows.map((g) => ({ ...g, stale: true }))] } : feed
}

// Play stopped or started again. The stores publish a suspended game as `pre`, `in` or `post`.
const paused = (g: SlateGame, old: SlateGame) => (flagOf(g) === 'suspended' && (old.state !== 'post' || !!flagOf(old)))
  || (g.state === 'in' && ['suspended', 'delayed'].includes(flagOf(old) || ''))

// Failed leagues keep their last rows. Reject older snapshots and state reversals, but allow
// corrections to a final score, a game called off, one put back on, and a pause in play.
export function mergeLive(prev: LiveFeed | null, next: LiveFeed): LiveFeed {
  if (!prev) return next
  if ((ms(next.generated_at) ?? 0) < (ms(prev.generated_at) ?? 0)) return prev
  const before = new Map(prev.scoreboard.map((g) => [keyOf(g), g]))
  const failed = new Set(next.failed || [])
  const rows = next.scoreboard.map((g) => {
    const old = before.get(keyOf(g))
    if (!old) return g
    if (isOff(g) || isOff(old) || paused(g, old)) return g
    const regress = (STATE_RANK[g.state] ?? -1) < (STATE_RANK[old.state] ?? -1)
      && (old.state !== 'post' || hasScore(old))
    return regress ? { ...old, stale: true } : g
  })
  const present = new Set(rows.map(keyOf))
  // After midnight a live game comes from yesterday's slate, which can fail on its own.
  const carriedFailed = (g: SlateGame) => g.state === 'in' && !!next.absent?.[`scoreboard_${g.league}_yesterday`]
  const kept = prev.scoreboard.filter((g) => !present.has(keyOf(g))
    && ((failed.has(g.league) && (prev.day === next.day || g.state === 'in')) || carriedFailed(g)))
    .map((g) => ({ ...g, stale: true }))
  // Clips: a refresh that failed to read a league keeps that league's previous clips.
  const clipLeagues = new Set(next.clips.map((c) => c.league))
  const keptClips = prev.clips.filter(c => (failed.has(c.league) && !clipLeagues.has(c.league)) ||
    (present.has(keyOf(c)) && (next.absent?.[`clips_${c.league}`] || next.absent?.[`clips_${c.league}_${c.game_id}`])))
  const scoreboard = [...rows, ...kept]
  const listed = new Set(scoreboard.map(keyOf))
  const withdrawn = Array.from(new Set([...(prev.withdrawn || []), ...prev.scoreboard.filter(isOff).map(keyOf)]))
    .filter((k) => !listed.has(k))
  return { ...next, scoreboard, withdrawn, clips: [...next.clips, ...keptClips] }
}

// ---------------------------------------------------------------------------- NHL goal player

export interface NhlDay { day: string; games: { home: string; away: string; recap?: NhlRecap; videos: GoalVideo[] }[] }

// Development only: the league's goal player, matched the way the game page matches it (one
// game per hockey date and both team codes, components/Game/NhlGoals.tsx). The score after
// the goal is published with it, so the score before follows from the scoring team.
export function nhlClips(days: NhlDay[], games: SlateGame[]): HomeClip[] {
  const out: HomeClip[] = []
  for (const g of games) {
    if (g.league !== 'nhl' || (g.state !== 'in' && g.state !== 'post')) continue
    const day = hockeyDate(g.start_time)
    const matches = days.filter((d) => d.day === day).flatMap((d) => d.games)
      .filter((x) => x.home === nhlCode(g.home.abbrev) && x.away === nhlCode(g.away.abbrev))
    if (matches.length !== 1) continue
    const recap = matches[0].recap
    if (g.state === 'post' && recap) {
      out.push({
        league: 'nhl', game_id: g.game_id, clip_id: recap.id, provider: 'nhl', play_id: null,
        headline: `${g.away.abbrev} at ${g.home.abbrev} highlights`, poster: recap.thumbnail || null,
        duration: recap.duration ?? null, occurred_at: null, published_at: null, kind: 'compilation',
        playback: { kind: 'brightcove', id: recap.id }, source_url: `https://www.nhl.com${recap.path}`, play_score: null,
      })
    }
    const home = nhlCode(g.home.abbrev)
    for (const v of matches[0].videos) {
      const scoredHome = v.team === home
      out.push({
        league: 'nhl', game_id: g.game_id, clip_id: v.id, provider: 'nhl', play_id: null,
        headline: `${v.scorer} scores`, poster: v.thumbnail || null, duration: v.duration ?? null,
        occurred_at: null, published_at: null, kind: 'play',
        playback: { kind: 'brightcove', id: v.id }, source_url: `https://www.nhl.com/video/${v.id}`,
        play_score: {
          period: v.period, clock: v.clock, away: v.away, home: v.home,
          before: { away: v.away - (scoredHome ? 0 : 1), home: v.home - (scoredHome ? 1 : 0) },
        },
      })
    }
  }
  return out
}

// ---------------------------------------------------------------------------- research

export interface RowGroup { key: string; label: string; rows: ResearchRow[] }

// The default research view groups game-bound rows by game, in the feed's order. Rows for a
// game the feed did not place keep their own order after the groups.
export function groupResearchRows(rows: ResearchRow[], order: string[]): RowGroup[] {
  const groups = new Map<string, RowGroup>()
  for (const r of rows) {
    const k = gameKey(r.league, r.game_id)
    if (!groups.has(k)) groups.set(k, { key: k, label: r.matchup, rows: [] })
    groups.get(k)!.rows.push(r)
  }
  const pos = (k: string) => { const i = order.indexOf(k); return i < 0 ? Infinity : i }
  return Array.from(groups.values()).sort((a, b) => pos(a.key) - pos(b.key))
}
