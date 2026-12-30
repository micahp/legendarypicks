import fx from './for-you-fixture.json'
import { SLOT_BOX, anchor, earnedCrowd, earnedHeadline, forYouFeed, parseStatLine, shortAgo, startLabel } from './forYouFeed'
import type { EarnedCard, LiveOptions, PickRow } from './forYouFeed'
import type { SlateGame, StoryCard } from './types'

// The slate, stories and LA at VAN next-goal market are real LP responses (see fixture _source).
// The picks and the card belong to no real fan: they are test inputs shaped like the API's rows.
const games = fx.scoreboard as unknown as SlateGame[]
const stories = fx.stories as unknown as StoryCard[]
const options = fx.options as unknown as LiveOptions
const NOW = Date.parse('2026-12-29T03:15:00Z')

const card: EarnedCard = {
  code: 'test-card', kind: 'called_it', league: 'nhl', gameId: '401893012', subject: 'athlete', name: 'Rieger Lorenz',
  team: 'MIN', teamName: 'Minnesota Wild', color: '#154734', altColor: '#ddcba4', jersey: '48', ribbon: 'Next goal scorer',
  away: 'VGK', home: 'MIN', gameDate: '2026-12-28', lockedAt: NOW - 3 * 3600e3, eventAt: NOW - 2 * 3600e3,
  rarity: { count: 8, total: 31, percent: 25.8, text: '8 of 31 fans called it' }, signature: 'LP fan', status: 'active',
  createdAt: NOW - 2 * 3600e3, photo: null,
}
const nhlLive = games.find((g) => g.league === 'nhl' && g.state === 'in')!
const nflLive = games.find((g) => g.league === 'nfl' && g.state === 'in')!
const nextPre = games.find((g) => g.state === 'pre')!

describe('forYouFeed', () => {
  it('orders the earned card, then live picks and the next-goal question, then the next upcoming game', () => {
    const picks: PickRow[] = [{ matchKey: `nfl:${nflLive.game_id}`, league: 'nfl', side: 'B', teamA: 'New York Giants', teamB: 'Detroit Lions', result: null }]
    const feed = forYouFeed({ games, stories, picks, cards: [card], live: { [nhlLive.game_id]: options }, now: NOW })
    expect(feed.groups.map((g) => g.map((i) => i.kind))).toEqual([['earned'], ['live_pick', 'live_question'], ['upcoming']])
    const [earned] = feed.groups[0]
    expect(earned.kind === 'earned' && earned.game?.game_id).toBe('401893012')
    const live = feed.groups[1][0]
    expect(live.kind === 'live_pick' && [live.name, live.progress]).toEqual(['Detroit Lions', 'Your pick to win · leading'])
    const ask = feed.groups[1][1]
    expect(ask.kind === 'live_question' && ask.teams.map((t) => t.skaters.map((s) => s.name))).toEqual([
      ['Alex Laferriere', 'Artemi Panarin'], ['Jonathan Lekkerimaki', 'Liam Ohgren']])
    const up = feed.groups[2][0]
    expect(up.kind === 'upcoming' && up.game.game_id).toBe(nextPre.game_id)
    expect(feed.filters).toEqual(['All', 'nhl', 'nfl', 'nba'])
    expect(feed.shownPicks).toEqual([`nfl:${nflLive.game_id}`])
  })

  it('shows an open next-goal pick with its shots instead of asking again', () => {
    const mine: LiveOptions = { ...options, open: false, picks: [{ athleteId: '4697725', athleteName: 'Alex Laferriere', team: 'LA', settledAt: null, photo: { url: '/media/x.jpg' } }] }
    const feed = forYouFeed({ games, stories, picks: [], cards: [], live: { [nhlLive.game_id]: mine }, now: NOW })
    const live = feed.groups[0]
    expect(live.map((i) => i.kind)).toEqual(['live_pick'])
    expect(live[0].kind === 'live_pick' && [live[0].name, live[0].progress, live[0].photo?.url]).toEqual(['Alex Laferriere', 'Your pick to score next · 1 shot', '/media/x.jpg'])
  })

  it('leaves out old and voided cards, and filters by league', () => {
    const old = { ...card, createdAt: NOW - 4 * 24 * 3600e3, eventAt: NOW - 4 * 24 * 3600e3 }
    expect(forYouFeed({ games, stories, picks: [], cards: [old, { ...card, status: 'void' }], live: {}, now: NOW }).groups.flat().some((i) => i.kind === 'earned')).toBe(false)
    const nba = forYouFeed({ games, stories, picks: [], cards: [card], live: {}, filter: 'nba', now: NOW })
    expect(nba.groups.flat().every((i) => i.league === 'nba')).toBe(true)
  })

  it('keeps only the leagues chosen under Personalize', () => {
    const feed = forYouFeed({ games, stories, picks: [], cards: [card], live: { [nhlLive.game_id]: options }, chosen: ['nba'], now: NOW })
    expect(feed.filters).toEqual(['All', 'nba'])
    expect(feed.groups.flat().map((i) => i.league)).toEqual(['nba'])
  })

  it('reports failed reads instead of treating them as empty', () => {
    const feed = forYouFeed({ games, stories, picks: 'error', cards: 'error', live: { [nhlLive.game_id]: 'error' }, now: NOW })
    expect(feed.failed).toEqual(['picks', 'cards'])
    expect(feed.groups.flat().map((i) => i.kind)).toEqual(['upcoming'])
  })

  it('skips games already picked for the upcoming question and never offers a postponed one', () => {
    const picked: PickRow = { matchKey: `${nextPre.league}:${nextPre.game_id}`, league: nextPre.league, side: 'A', result: null }
    const feed = forYouFeed({ games, stories, picks: [picked], cards: [], live: {}, now: NOW })
    const up = feed.groups.flat().find((i) => i.kind === 'upcoming')!
    // The only upcoming game is picked, so it shows as the fan's pick rather than a fresh question.
    expect(up.kind === 'upcoming' && up.pick?.side).toBe('A')
    const postponed = games.map((g) => (g.state === 'pre' ? { ...g, status_detail: 'Postponed' } : g))
    expect(forYouFeed({ games: postponed, stories, picks: [], cards: [], live: {}, now: NOW }).groups.flat().some((i) => i.kind === 'upcoming')).toBe(false)
  })
})

describe('For You wording', () => {
  it('says what the card records and how many fans called it, with no local label', () => {
    expect(earnedHeadline(card)).toBe('You called Lorenz’s goal')
    expect(earnedCrowd(card)).toBe('8 of 31 fans picked Lorenz to score that goal.')
    expect(earnedCrowd({ ...card, rarity: { count: 1, total: 1, percent: null, text: '' } })).toBe('You were the only fan who picked Lorenz to score that goal.')
    const team: EarnedCard = { ...card, subject: 'team', ribbon: 'Game winner', name: 'Minnesota Wild', statLine: 'VGK 3, MIN 4' }
    expect(earnedHeadline(team)).toBe('You called the Minnesota Wild win')
    expect(parseStatLine(team.statLine)).toEqual({ away: 'VGK', awayScore: 3, home: 'MIN', homeScore: 4 })
  })

  it('words start times in Central and ages briefly', () => {
    expect(startLabel('2026-12-29T03:30Z', NOW)).toEqual({ when: 'Tonight, 9:30 PM CT', question: 'Who wins tonight?' })
    expect(startLabel('2026-12-30T01:00Z', NOW).when).toBe('Tomorrow, 7 PM CT')
    expect(shortAgo(NOW - 12 * 60000, NOW)).toBe('12m ago')
    expect(shortAgo(NOW - 3 * 3600e3, NOW)).toBe('3h ago')
  })
})

describe('inset photo anchor', () => {
  // A portrait library photo, 800 x 1200, face a fifth of the way down. Its "mobile" slot position
  // (358 x 340 box, face a third down) is what the API returns; reused as is in the 358 x 163 box it
  // put the face above the top edge.
  const natural = { w: 800, h: 1200 }
  const slotY = ((0.2 * 537) - 0.3 * 340) / (537 - 340) * 100
  it('puts the face a little above the middle of the wide box', () => {
    const { x, y } = anchor({ x: 50, y: slotY }, natural, { w: 358, h: 163 }, SLOT_BOX.mobile)
    expect(x).toBe(50)
    const faceInBox = 0.2 * 537 - (y / 100) * (537 - 163)
    expect(Math.round(faceInBox)).toBe(Math.round(0.4 * 163))
  })
  it('falls back to the middle when the image has no room to move', () => {
    expect(anchor({ x: 50, y: 35 }, { w: 358, h: 163 }, { w: 358, h: 163 }, SLOT_BOX.story)).toEqual({ x: 50, y: 50 })
  })
})

describe('a saved pick stays put', () => {
  it('keeps the just-picked upcoming game in place instead of jumping to the next one', () => {
    const extra = { ...nextPre, game_id: 'second-pre', start_time: '2026-12-29T04:00Z' } as SlateGame
    const slate = [...games, extra]
    const picked: PickRow = { matchKey: `${nextPre.league}:${nextPre.game_id}`, league: nextPre.league, side: 'B', result: null }
    const moved = forYouFeed({ games: slate, stories, picks: [picked], cards: [], live: {}, now: NOW })
    expect(moved.groups.flat().find((i) => i.kind === 'upcoming')!.key).toBe(`next:${nextPre.league}:second-pre`)
    const held = forYouFeed({ games: slate, stories, picks: [picked], cards: [], live: {}, hold: picked.matchKey, now: NOW })
    const up = held.groups.flat().find((i) => i.kind === 'upcoming')!
    expect(up.kind === 'upcoming' && [up.game.game_id, up.pick?.side]).toEqual([nextPre.game_id, 'B'])
  })
})

describe('December 30 Home: live moments in For You, the winner question in Upcoming', () => {
  const clip = (g: SlateGame, id: string, kind: 'play' | 'compilation' = 'play') => ({
    league: g.league, game_id: String(g.game_id), clip_id: id, provider: 'x', play_id: null, headline: `Play ${id}`, poster: null,
    duration: null, occurred_at: null, published_at: null, kind, playback: { kind: 'x_post' as const, id, author: 'NFL' },
    source_url: `https://x.com/NFL/status/${id}`, play_score: null,
  })
  it('turns a live game\'s stored play into a moment and folds the fan\'s winner pick into it', () => {
    const key = `nfl:${nflLive.game_id}`
    const picks: PickRow[] = [{ matchKey: key, league: 'nfl', side: 'B', teamA: 'New York Giants', teamB: 'Detroit Lions', result: null }]
    const feed = forYouFeed({ games, stories, picks, cards: [], live: {}, now: NOW, moments: { [key]: [clip(nflLive, '1')] }, upcoming: false })
    const flat = feed.groups.flat()
    expect(flat.map((i) => i.kind)).toEqual(['live_moment'])
    const m = flat[0]
    expect(m.kind === 'live_moment' && m.progress).toMatch(/^Your pick · Detroit Lions to win/)
    expect(feed.shownPicks).toEqual([key])
  })
  it('never makes a moment from a compilation or a game that is not under way', () => {
    const feed = forYouFeed({ games, stories, picks: [], cards: [], live: {}, now: NOW, upcoming: false,
      moments: { [`nfl:${nflLive.game_id}`]: [clip(nflLive, '2', 'compilation')], [`${nextPre.league}:${nextPre.game_id}`]: [clip(nextPre, '3')] } })
    expect(feed.groups.flat().some((i) => i.kind === 'live_moment')).toBe(false)
    expect(feed.groups.flat().some((i) => i.kind === 'upcoming')).toBe(false)
  })
})
