// The December 30 Home order for the website (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md,
// docs/design/homepage/LP-Home-Mobile.png): live strip, Featured Props, Top Stories, For You,
// Upcoming, Completed Games, Around the Leagues. Pure, shared by phone and desktop widths. The app's
// copy is mobile/homeFeed.cjs. It writes no sentence a record does not support.
import type { AroundItem, HomeClip, SlateGame } from './types'
import { isBigPlay, keyOf, phaseOf } from './gameFeed'

const ms = (iso: string | null | undefined) => { const t = iso ? Date.parse(iso) : NaN; return Number.isFinite(t) ? t : null }
const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0)
const num = (v: unknown) => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)) ? null : Number(v))

// A one-possession game, a one-goal game, a two-shot basketball game.
const CLOSE: Record<string, number> = { nfl: 8, ncaaf: 8, nba: 5, nhl: 1, mls: 1, wc: 1, lcup: 1 }
export function isClose(g: SlateGame): boolean {
  const a = num(g.away.score), h = num(g.home.score)
  return a !== null && h !== null && Math.abs(a - h) <= (CLOSE[g.league] ?? 0)
}

// Live games only, the fan's picked games first, then close games. With nothing live there is no
// strip and Featured Props leads; the full schedule stays under Scores and Today's games.
export function stripGames(games: SlateGame[], pickKeys: Set<string> = new Set()): SlateGame[] {
  const weight = (g: SlateGame) => (pickKeys.has(keyOf(g)) ? 2 : 0) + (isClose(g) ? 1 : 0)
  return games.filter((g) => phaseOf(g) === 'live')
    .sort((a, b) => weight(b) - weight(a) || (ms(a.start_time) ?? 0) - (ms(b.start_time) ?? 0) || cmp(keyOf(a), keyOf(b)))
}

const clipKey = (c: HomeClip) => `${c.league}:${c.game_id}:${c.provider}:${c.clip_id}`
const clipTime = (c: HomeClip) => ms(c.occurred_at) ?? ms(c.published_at) ?? ms(c.first_seen ?? null) ?? 0

// A result's video: the full game compilation first (basketball's condensed reel, football's game
// recap, hockey and soccer's match highlights), then decisive plays, late game-changers first,
// newest first. One the page can play wins over a link to an equal clip.
export function orderResultClips(clips: HomeClip[], canPlay: (c: HomeClip) => boolean = () => false): HomeClip[] {
  return [...clips].sort((a, b) =>
    Number(b.kind === 'compilation') - Number(a.kind === 'compilation')
    || Number(isBigPlay(b.league, b.play_score)) - Number(isBigPlay(a.league, a.play_score))
    || Number(canPlay(b)) - Number(canPlay(a))
    || clipTime(b) - clipTime(a) || cmp(clipKey(a), clipKey(b)))
}

// ------------------------------------------------------------------------------ picks

export interface Counts { countA: number; countB: number; countDraw?: number; total: number }
export interface PickLike { side: string; teamA?: string; teamB?: string; result?: string | null }

// "You took the Clippers. 22 of 40 other fans did too." LP winner picks for this game
// (GET /api/sports/crowd), never a local audience.
export function crowdLine(pick: PickLike | null | undefined, counts: Counts | null | undefined, g: SlateGame): string | null {
  if (!pick || !counts || !Number.isFinite(counts.total) || counts.total < 1) return null
  const same = pick.side === 'A' ? counts.countA : pick.side === 'B' ? counts.countB : counts.countDraw
  if (!Number.isFinite(same)) return null
  if (counts.total === 1) return 'You were the only fan to pick this game.'
  const name = pick.side === 'A' ? pick.teamA || g.away.name : pick.side === 'B' ? pick.teamB || g.home.name : 'Draw'
  const others = counts.total - 1, agree = Math.max(0, (same as number) - 1)
  return `You took the ${name}. ${agree.toLocaleString('en-US')} of ${others.toLocaleString('en-US')} other ${others === 1 ? 'fan' : 'fans'} did too.`
}

const RESULT: Record<string, string> = { win: 'Won', loss: 'Lost', void: 'No result' }
export const pickResult = (p: PickLike | null | undefined) => (p?.result ? RESULT[p.result] || null : null)

// ------------------------------------------------------------------------------ news

export interface EditorialStory {
  id: number | string; league: string; headline: string; url: string; source: string; published: string
  summary?: string; image_url?: string | null; source_count?: number; sources?: { source: string; url: string }[]
}
export interface Editorial { featured: EditorialStory[]; latest: EditorialStory[] }

export const HOME_LEAGUES = ['nfl', 'nba', 'nhl', 'ncaaf']
const STALE_MS = 48 * 3600 * 1000
const ok = (s: EditorialStory, now: number) => {
  const t = ms(s?.published)
  return !!s && !!s.headline && /^https:\/\//.test(s.url || '') && t !== null && now - t <= STALE_MS && t <= now + 5 * 60000
}

// Top Stories: the editorial feed's featured developments (one representative per cluster of
// reports, backend/news_editorial.py), in the reader's leagues and from the last two days. No fixed
// count: thin coverage shows fewer, none shows nothing.
export function topStories(e: Editorial | null | undefined, leagues: string[] = HOME_LEAGUES, now = Date.now()): EditorialStory[] {
  return (e?.featured || []).filter((s) => ok(s, now) && leagues.includes(s.league))
}

export interface AroundRow { key: string; league: string; headline: string; url: string; source: string; published: string; image: string | null; layer?: string }

// Around the Leagues: the rest of the editorial feed (longer reads, other leagues), then the
// edition's injury, trade and staff items, minus anything Top Stories shows, by story or by any
// outlet's link to it. Newest first.
export function aroundTheLeagues(e: Editorial | null | undefined, around: AroundItem[], top: EditorialStory[], now = Date.now()): AroundRow[] {
  const shown = new Set(top.flatMap((s) => [s.url, ...(s.sources || []).map((x) => x.url)]))
  const ids = new Set(top.map((s) => String(s.id)))
  const seen = new Set<string>()
  const out: AroundRow[] = []
  for (const s of e?.latest || []) {
    const links = [s.url, ...(s.sources || []).map((x) => x.url)]
    if (!ok(s, now) || ids.has(String(s.id)) || s.league === 'esports' || links.some((u) => shown.has(u) || seen.has(u))) continue
    links.forEach((u) => seen.add(u))
    out.push({ key: `story:${s.id}`, league: s.league, headline: s.headline, url: s.url, source: s.source,
      published: s.published, image: /^https:\/\//.test(s.image_url || '') ? s.image_url! : null })
  }
  for (const a of around) {
    if (!a?.headline || !/^https:\/\//.test(a.url || '') || shown.has(a.url) || seen.has(a.url)) continue
    seen.add(a.url)
    out.push({ key: `around:${a.url}`, league: a.league, headline: a.headline, url: a.url, source: a.source,
      published: a.published, image: null, layer: a.layer })
  }
  return out.sort((a, b) => (ms(b.published) ?? 0) - (ms(a.published) ?? 0) || cmp(a.key, b.key))
}
