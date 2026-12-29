// One ordering for the homepage's game content, shared by phone and desktop
// (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md). Pure: it reads the edition, the latest
// live refresh and the clips, and returns Live → Upcoming → Past. It writes no sentence and
// infers no game state; a piece it cannot join to a game stays in its existing section.
import type { Edition, HomeClip, Lead, LiveFeed, ResearchCard, ResearchRow, SlateGame, StoryCard } from './types'
import { hockeyDate, nhlCode, type GoalVideo } from '../../lib/nhlGoals'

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

const ms = (iso: string | null | undefined) => {
  const t = iso ? Date.parse(iso) : NaN
  return Number.isFinite(t) ? t : null
}
const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0)

// ---------------------------------------------------------------------------- moments

const LATE: Record<string, number> = { nfl: 4, ncaaf: 4, nhl: 3, nba: 4 }

// A play that changes a late game: a tie, a lead change, or (football) a score that brings
// the margin within one possession, 1–8 points. Compares the scores immediately before and
// after the play; never today's score or a clip title. Unknown without both.
export function isBigPlay(league: string, s: HomeClip['play_score']): boolean {
  if (!s || !s.before || !(s.period >= (LATE[league] || 99))) return false
  const before = s.before.home - s.before.away
  const after = s.home - s.away
  if (before === after) return false
  if (after === 0) return true // tied it
  if (before !== 0 && Math.sign(before) !== Math.sign(after)) return true // lead change
  if (before === 0) return true // go-ahead from a tie
  if (league === 'nfl' || league === 'ncaaf') return Math.abs(after) <= 8 && Math.abs(before) > 8
  return false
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

// Newest verified play first, late game-changing plays ahead of the rest; single plays before
// game compilations; stable by key.
export function orderMoments(clips: HomeClip[]): HomeClip[] {
  return [...clips].sort((a, b) =>
    Number(isBigPlay(b.league, b.play_score)) - Number(isBigPlay(a.league, a.play_score))
    || Number(a.kind === 'compilation') - Number(b.kind === 'compilation')
    || (clipTime(b) ?? 0) - (clipTime(a) ?? 0)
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
  slides: Lead[]; carouselPhase: Phase | null; featuredKey: string | null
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

export function reconcileEdition(e: Edition, scoreboard: SlateGame[]): Edition {
  const games = new Map(scoreboard.map(g => [keyOf(g), g] as const))
  const available = (item: Lead | ResearchCard) => {
    const game = games.get(keyOf(item))
    return !game || (phaseOf(game) !== null && !(game.stale && game.state === 'pre'))
  }
  const freeze = (lead: Lead): Lead => {
    const game = games.get(keyOf(lead))
    if (!game || game.state === 'pre' || (game.state === lead.state && lead.frozen)) return lead
    return { ...lead, state: game.state, frozen: true, current: undefined,
      links: { ...lead.links, share: game.link } }
  }
  return { ...e, scoreboard,
    trending: e.trending.map(t => {
      const game = t.game_id && games.get(gameKey(t.league, t.game_id))
      if (!game || (!game.stale && phaseOf(game) === 'upcoming')) return t
      return { ...t, line: null, history: `/player/${t.player_id}?league=${t.league}&market=${t.market}` }
    }),
    lead: e.lead && available(e.lead) ? freeze(e.lead) : null,
    discoveries: e.discoveries.filter(available).map(freeze),
    free_research: e.free_research.filter(available).map(card => {
      const game = games.get(keyOf(card))
      return game && game.state !== 'pre' ? { ...card, frozen: true } : card
    }),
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
  const pinned = (list: GameItem[]) => pin ? [...list].sort((a, b) =>
    (pin[a.key]?.index ?? Infinity) - (pin[b.key]?.index ?? Infinity)) : list
  const phases = { live: pinned(live), upcoming: pinned(upcoming), past: pinned(past) }

  // The carousel keeps every editorial slide; they are ordered by phase so a frozen pregame
  // hero never outranks a live game. A slide whose game is on the slate but out of the phases
  // (canceled, postponed, suspended) is left out: its prop is not actionable. A slide whose
  // game is not on the slate keeps the state its lead was served with.
  const phaseBy = new Map(items.map((i) => [i.key, i.phase] as [string, Phase]))
  const LEAD_PHASE: Record<string, Phase> = { in: 'live', pre: 'upcoming', post: 'past' }
  const slidePhase = (l: Lead): Phase | null => phaseBy.get(keyOf(l)) || (games.has(keyOf(l)) ? null : LEAD_PHASE[l.state] || null)
  const slides = Array.from(leadBy.values()).map((x) => x.lead).filter((l) => slidePhase(l))
    .sort((a, b) => PHASES.indexOf(slidePhase(a) as Phase) - PHASES.indexOf(slidePhase(b) as Phase))
  const carouselPhase = slides[0] ? slidePhase(slides[0]) : null

  const placed = new Set(items.map((i) => i.key))
  // Only an upcoming card shows the pregame research itself (headline, line, windows). Once a
  // game is live or final its card shows the frozen line or the graded result, so the
  // discovery and the free chart stay in their own sections, where the chart lives.
  const researchShown = new Set(items.filter((i) => i.phase === 'upcoming').map((i) => i.key))
  return {
    ...phases,
    witching: witchingHour(Array.from(games.values())),
    slides, carouselPhase, featuredKey: slides[0] ? keyOf(slides[0]) : null,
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

export function needsRefresh(feed: LiveFeed): boolean {
  return !!feed.failed?.length || feed.scoreboard.some(g => g.stale || g.state === 'in' || g.state === 'pre')
}

// Failed leagues keep their last rows. Reject older snapshots and state
// reversals, but allow corrections to a final score.
export function mergeLive(prev: LiveFeed | null, next: LiveFeed): LiveFeed {
  if (!prev) return next
  if ((ms(next.generated_at) ?? 0) < (ms(prev.generated_at) ?? 0)) return prev
  const before = new Map(prev.scoreboard.map((g) => [keyOf(g), g]))
  const failed = new Set(next.failed || [])
  const rows = next.scoreboard.map((g) => {
    const old = before.get(keyOf(g))
    if (!old) return g
    const regress = (STATE_RANK[g.state] ?? -1) < (STATE_RANK[old.state] ?? -1)
      && (old.state !== 'post' || hasScore(old))
    return regress ? { ...old, stale: true } : g
  })
  const present = new Set(rows.map(keyOf))
  const kept = prev.scoreboard.filter((g) => failed.has(g.league) && !present.has(keyOf(g)) && (prev.day === next.day || g.state === 'in'))
    .map((g) => ({ ...g, stale: true }))
  // Clips: a refresh that failed to read a league keeps that league's previous clips.
  const clipLeagues = new Set(next.clips.map((c) => c.league))
  const keptClips = prev.clips.filter((c) => failed.has(c.league) && !clipLeagues.has(c.league))
  return { ...next, scoreboard: [...rows, ...kept], clips: [...next.clips, ...keptClips] }
}

// ---------------------------------------------------------------------------- NHL goal player

export interface NhlDay { day: string; games: { home: string; away: string; videos: GoalVideo[] }[] }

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
    const home = nhlCode(g.home.abbrev)
    for (const v of matches[0].videos) {
      const scoredHome = v.team === home
      out.push({
        league: 'nhl', game_id: g.game_id, clip_id: v.id, provider: 'nhl', play_id: null,
        headline: `${v.scorer} scores`, poster: v.thumbnail || null, duration: null,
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
