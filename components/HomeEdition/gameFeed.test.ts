import {
  buildGameFeed, dedupeClips, flagLabel, groupResearchRows, isBigPlay, mergeLive, nhlClips, orderMoments,
  phaseOf, pinOf, witchingHour, editionFeed, needsRefresh, reconcileEdition, clipKey, fillFailed,
  markUnread, recapQueue,
} from './gameFeed'
import { kickerTime } from './format'
import type { GameLead, HomeClip, Lead, LiveFeed, ResearchCard, ResearchRow, SlateGame, StoryCard } from './types'

// A mixed slate: a live game without video, a late scoring play, two upcoming starts, a final
// with a recap and a final awaiting its recap (the spec's acceptance fixture).
function game(id: string, state: string, extra: Partial<SlateGame> = {}): SlateGame {
  return {
    league: 'nfl', game_id: id, state, status: null, status_detail: null, start_time: '2026-12-28T18:00:00Z',
    period: null, clock: null, link: `/game/nfl/${id}`,
    home: { abbrev: 'CHI', name: 'Chicago', record: null, score: state === 'pre' ? null : 0 },
    away: { abbrev: 'GB', name: 'Green Bay', record: null, score: state === 'pre' ? null : 0 },
    ...extra,
  }
}
const score = (g: SlateGame, away: number, home: number, period?: number) =>
  ({ ...g, period: period ?? g.period, away: { ...g.away, score: away }, home: { ...g.home, score: home } })

function lead(id: string, extra: Partial<Lead> = {}): Lead {
  return {
    league: 'nfl', game_id: id, header: `${id} header`, headline: `${id} headline`, body: 'b',
    window_title: '', window_text: '', caveat: '', stakes: [], start_time: '2026-12-28T18:00:00Z', frozen: false, state: 'pre',
    featured: { player_id: 1, player: 'P', team: 'CHI', market: 'rushing_yards', market_label: 'Rush Yds', line: 60.5,
      provider: 'PrizePicks', captured_at: null, windows: [], chart: [], last_five: [] },
    links: { history: '/h', props: '/p', share: '/s' }, ...extra,
  }
}
const story = (id: string, kind: string, extra: Partial<StoryCard> = {}): StoryCard =>
  ({ id: `${kind}-${id}`, league: 'nfl', game_id: id, kind, title: `${kind} ${id}`, ...extra })
function clip(id: string, extra: Partial<HomeClip> = {}): HomeClip {
  return {
    league: 'nfl', game_id: 'L2', clip_id: id, provider: 'nfl.com', play_id: null, headline: `clip ${id}`,
    poster: null, duration: 30, occurred_at: null, published_at: '2026-12-28T20:00:00Z', kind: 'play',
    playback: { kind: 'link' }, source_url: 'https://www.nfl.com/videos/x', play_score: null, ...extra,
  }
}

const slate = [
  game('L1', 'in', { period: 2, status_detail: '2nd - 4:00' }),
  score(game('L2', 'in', { status_detail: '4th - 2:00' }), 20, 21, 4),
  game('U2', 'pre', { start_time: '2026-12-29T01:20:00Z' }),
  game('U1', 'pre', { start_time: '2026-12-28T21:25:00Z' }),
  score(game('P1', 'post', { status_detail: 'Final', start_time: '2026-12-28T15:00:00Z' }), 24, 30),
  score(game('P2', 'post', { status_detail: 'Final/OT', start_time: '2026-12-28T15:05:00Z' }), 27, 24),
]
const edition = {
  scoreboard: slate,
  lead: lead('U1'),
  discoveries: [lead('P1', { frozen: true, state: 'post' }), lead('U2'), lead('ZZ')],
  stories: [story('P1', 'recap', { story_time: '2026-12-28T19:00:00Z' }), story('U1', 'preview'), story('OFF', 'preview')],
  free_research: [{ league: 'nfl', game_id: 'U1', player_id: 1, market: 'rushing_yards', line: 60.5 } as ResearchCard],
  recent_finals: [],
}

describe('homepage game feed', () => {
  it('orders Live, then Upcoming by start, then Past by finish', () => {
    const f = buildGameFeed({ edition, clips: [clip('a', { play_score: { period: 4, away: 20, home: 21, before: { away: 20, home: 14 } } })] })
    expect(f.live.map((i) => i.key)).toEqual(['nfl:L2', 'nfl:L1'])
    expect(f.upcoming.map((i) => i.key)).toEqual(['nfl:U1', 'nfl:U2'])
    expect(f.past.map((i) => i.key)).toEqual(['nfl:P1', 'nfl:P2'])
    expect(f.order).toEqual(['nfl:L2', 'nfl:L1', 'nfl:U1', 'nfl:U2', 'nfl:P1', 'nfl:P2'])
  })

  it('joins stories, leads, free cards and clips by league and game id only', () => {
    const f = buildGameFeed({ edition })
    const u1 = f.upcoming[0]
    expect(u1.lead?.game_id).toBe('U1')
    expect(u1.preview?.id).toBe('preview-U1')
    expect(u1.card?.game_id).toBe('U1')
    expect(f.past[0].recap?.id).toBe('recap-P1')
    // Unmatched content keeps its existing section.
    expect(f.unmatched.stories.map((s) => s.id)).toEqual(['preview-OFF'])
    // A final's card shows only the graded result, so its discovery keeps its own section.
    expect(f.unmatched.discoveries.map((l) => l.game_id)).toEqual(['P1', 'ZZ'])
    expect(f.unmatched.free).toEqual([])
    // When a game ends, its free chart returns to Free research today.
    const ended = slate.map((g) => (g.game_id === 'U1' ? score({ ...g, state: 'post' }, 3, 7) : g))
    expect(buildGameFeed({ edition, scoreboard: ended }).unmatched.free.map((c) => c.game_id)).toEqual(['U1'])
  })

  it('keeps actionable props first even when a frozen live prop was the editorial lead', () => {
    const live = { ...edition, lead: lead('L1', { frozen: true, state: 'in' }), discoveries: [edition.lead, ...edition.discoveries] }
    const f = buildGameFeed({ edition: live })
    expect(f.slides.map(l => l.game_id)).toEqual(['U1', 'U2', 'ZZ', 'L1', 'P1'])
    expect(f.featuredKey).toBe('nfl:U1')
    // Every existing slide stays reachable, including one for a game off today's slate.
    expect(buildGameFeed({ edition }).slides.map((l) => l.game_id)).toEqual(['U1', 'U2', 'ZZ', 'P1'])
  })

  it('keeps every phase empty but useful when nothing is on', () => {
    const f = buildGameFeed({ edition: { scoreboard: [], lead: null, discoveries: [], stories: [], free_research: [] } })
    expect([f.live, f.upcoming, f.past].every((p) => p.length === 0)).toBe(true)
    expect(f.slides).toEqual([])
  })

  it('respects schedule exceptions before the normal state and never calls a cancellation Final', () => {
    expect(phaseOf(game('x', 'post', { status: 'STATUS_CANCELED', status_detail: 'Canceled' }))).toBeNull()
    expect(phaseOf(game('x', 'pre', { flag: 'postponed' }))).toBeNull()
    expect(phaseOf(game('x', 'in', { status_detail: 'Suspended' }))).toBeNull()
    expect(phaseOf(game('x', 'pre', { status_detail: 'Delayed' }))).toBe('upcoming')
    expect(phaseOf(game('x', 'in', { status_detail: 'Rain delay' }))).toBe('live')
    expect(flagLabel('canceled')).toBe('Canceled')
    // A late start is not live, and a final without a confirmed score is not Past.
    expect(phaseOf(game('x', 'pre', { start_time: '2020-01-01T00:00:00Z' }))).toBe('upcoming')
    expect(phaseOf(game('x', 'post', { home: { abbrev: 'CHI', name: null, record: null, score: null } }))).toBeNull()
    const f = buildGameFeed({ edition: { ...edition, scoreboard: [...slate, game('C', 'post', { flag: 'canceled' })],
      discoveries: [lead('C')] } })
    expect(f.order).not.toContain('nfl:C')
    expect(f.slides.map((l) => l.game_id)).not.toContain('C')
  })

  it('keeps a game carried past Central midnight and a recent final a recap names', () => {
    const f = buildGameFeed({ edition: { ...edition, scoreboard: [game('LATE', 'in', { carried: true })],
      recent_finals: [score(game('P1', 'post'), 24, 30)] } })
    expect(f.live.map((i) => i.key)).toEqual(['nfl:LATE'])
    expect(f.past.map((i) => i.key)).toEqual(['nfl:P1'])
  })
})

describe('live moments', () => {
  it('ranks late ties, lead changes and one-possession scores from the scores before and after the play', () => {
    expect(isBigPlay('nfl', { period: 4, away: 21, home: 21, before: { away: 14, home: 21 } })).toBe(true) // tie
    expect(isBigPlay('nfl', { period: 4, away: 22, home: 21, before: { away: 14, home: 21 } })).toBe(true) // lead change
    expect(isBigPlay('nfl', { period: 4, away: 14, home: 21, before: { away: 7, home: 21 } })).toBe(true) // within 8
    expect(isBigPlay('nfl', { period: 4, away: 7, home: 24, before: { away: 0, home: 24 } })).toBe(false)
    expect(isBigPlay('nfl', { period: 2, away: 21, home: 21, before: { away: 14, home: 21 } })).toBe(false) // not late
    expect(isBigPlay('nfl', { period: 4, away: 21, home: 21 })).toBe(false) // no score before the play
    expect(isBigPlay('nhl', { period: 3, away: 2, home: 2, before: { away: 1, home: 2 } })).toBe(true)
  })

  it('puts big plays first, then newest, and compilations after single plays', () => {
    const big = clip('big', { published_at: '2026-12-28T19:00:00Z', play_score: { period: 4, away: 21, home: 21, before: { away: 14, home: 21 } } })
    const recent = clip('new', { published_at: '2026-12-28T21:00:00Z' })
    const comp = clip('comp', { kind: 'compilation', published_at: '2026-12-28T22:00:00Z' })
    expect(orderMoments([comp, recent, big]).map((c) => c.clip_id)).toEqual(['big', 'new', 'comp'])
  })

  it('collapses provider versions of one play and prefers the playable one', () => {
    const link = clip('a', { play_id: '99' })
    const x = clip('b', { play_id: '99', provider: 'x', playback: { kind: 'x_post', id: '1', author: 'NFL' } })
    const other = clip('c', { play_id: '100' })
    const comp = clip('d', { kind: 'compilation', play_id: null })
    expect(dedupeClips([link, x, other, comp]).map((c) => c.clip_id)).toEqual(['b', 'c', 'd'])
  })

  it('names the Witching Hour only for two or more late close NFL games', () => {
    const late = (id: string, a: number, h: number) => score(game(id, 'in'), a, h, 4)
    expect(witchingHour([late('a', 17, 20), late('b', 24, 24)])).toBe(true)
    expect(witchingHour([late('a', 17, 20), late('b', 3, 24)])).toBe(false)
    expect(witchingHour([late('a', 17, 20)])).toBe(false)
  })

  it('updates a late clip in place on the same game card without a second announcement', () => {
    const after = buildGameFeed({ edition, clips: [clip('late', { game_id: 'L1' })] })
    expect(after.live.map((i) => i.key)).toEqual(['nfl:L1', 'nfl:L2'])
    expect(after.live.find((i) => i.key === 'nfl:L1')!.clips.map((c) => c.clip_id)).toEqual(['late'])
    expect(after.order.filter((k) => k === 'nfl:L1')).toHaveLength(1)
  })

  it('keeps a playing game where it was when it goes final, and lets a new clip never promote a final', () => {
    const playing = buildGameFeed({ edition })
    const pin = pinOf(playing)
    const ended = slate.map((g) => (g.game_id === 'L2' ? { ...g, state: 'post', status_detail: 'Final' } : g))
    const held = buildGameFeed({ edition, scoreboard: ended, pin })
    const l2 = held.live.find((i) => i.key === 'nfl:L2')!
    expect(l2.game.status_detail).toBe('Final') // the badge reads the fresh game
    const released = buildGameFeed({ edition, scoreboard: ended, clips: [clip('z', { game_id: 'L2' })] })
    expect(released.past.map((i) => i.key)).toContain('nfl:L2')
    expect(released.live.map((i) => i.key)).not.toContain('nfl:L2')
  })
})

describe('live refresh merge', () => {
  const feed = (at: string, scoreboard: SlateGame[], failed: string[] = [], clips: HomeClip[] = []): LiveFeed =>
    ({ contract: 'home-live-v1', generated_at: at, day: '2026-12-28', scoreboard, clips, failed })

  it('ignores an older response', () => {
    const a = feed('2026-12-28T20:01:00Z', [game('L1', 'in')])
    const b = feed('2026-12-28T20:00:00Z', [game('L1', 'pre')])
    expect(mergeLive(a, b)).toBe(a)
  })

  it('never regresses a confirmed final or a live game, but takes a corrected score', () => {
    const a = feed('2026-12-28T20:00:00Z', [score(game('P1', 'post'), 24, 30), game('L1', 'in')])
    const b = feed('2026-12-28T20:01:00Z', [game('P1', 'in'), game('L1', 'pre')])
    const m = mergeLive(a, b)
    expect(m.scoreboard.map((g) => [g.game_id, g.state])).toEqual([['P1', 'post'], ['L1', 'in']])
    const c = feed('2026-12-28T20:02:00Z', [score(game('P1', 'post'), 24, 31)])
    expect(mergeLive(a, c).scoreboard[0].home.score).toBe(31)
  })

  it('keeps a failed league’s last good rows and clips, marked stale', () => {
    const nba = { ...game('B1', 'in'), league: 'nba' }
    const a = feed('2026-12-28T20:00:00Z', [game('L1', 'in'), nba], [], [{ ...clip('n'), league: 'nba', game_id: 'B1' }])
    const b = feed('2026-12-28T20:01:00Z', [game('L1', 'in')], ['nba'])
    const m = mergeLive(a, b)
    expect(m.scoreboard.find((g) => g.game_id === 'B1')?.stale).toBe(true)
    expect(m.clips.map((c) => c.clip_id)).toEqual(['n'])
  })
})

describe('NHL goal player and research groups', () => {
  it('matches goal videos to one game by hockey date and both team codes', () => {
    const g = { ...score(game('N1', 'in', { start_time: '2026-12-29T00:30:00Z' }), 1, 2, 3), league: 'nhl',
      home: { abbrev: 'CAR', name: null, record: null, score: 2 }, away: { abbrev: 'PIT', name: null, record: null, score: 1 } }
    const clips = nhlClips([{ day: '2026-12-28', games: [{ home: 'CAR', away: 'PIT',
      videos: [{ id: '6380000000001', team: 'CAR', scorer: 'Sebastian Aho', period: 3, clock: '12:01', home: 2, away: 1 }] }] }], [g])
    expect(clips).toHaveLength(1)
    expect(clips[0].play_score?.before).toEqual({ away: 1, home: 1 })
    expect(isBigPlay('nhl', clips[0].play_score)).toBe(true)
    expect(nhlClips([{ day: '2026-12-29', games: [] }], [g])).toEqual([])
    // A finished day's row carries the date alone; it is that hockey date, not the day before.
    const final = { ...g, state: 'post', start_time: '2026-12-28' }
    expect(nhlClips([{ day: '2026-12-28', games: [{ home: 'CAR', away: 'PIT',
      videos: [{ id: '6380000000002', team: 'PIT', scorer: 'Sidney Crosby', period: 1, clock: '5:00', home: 0, away: 1 }] }] }], [final])).toHaveLength(1)
  })

  it('groups default research rows by game in the feed order', () => {
    const row = (id: string, player: string) => ({ league: 'nfl', game_id: id, matchup: `${id} m`, player } as ResearchRow)
    const groups = groupResearchRows([row('U2', 'a'), row('U1', 'b'), row('X', 'c'), row('U2', 'd')], ['nfl:U1', 'nfl:U2'])
    expect(groups.map((g) => [g.key, g.rows.map((r) => r.player)])).toEqual([
      ['nfl:U1', ['b']], ['nfl:U2', ['a', 'd']], ['nfl:X', ['c']]])
  })
})

describe('a daily edition against the live scoreboard', () => {
  const now = Date.parse('2026-12-28T23:00:00Z')
  const row = (id: string, start_time: string) => ({ game_id: id, start_time } as ResearchRow)
  const daily = {
    ...edition, trending: [],
    discoveries: [lead('L1'), lead('U2', { start_time: '2026-12-29T01:20:00Z' }), lead('GONE')],
    stories: [...edition.stories, story('GONE', 'preview', { start_time: '2026-12-28T18:00:00Z' })],
    free_research: ['L1', 'U1'].map((game_id) => ({ league: 'nfl', game_id, frozen: false } as ResearchCard)),
    research: { total: 2, free: 0, leagues: [], rows: [row('L1', '2026-12-28T18:00:00Z'), row('U2', '2026-12-29T01:20:00Z')] },
  }
  const e = reconcileEdition(daily as unknown as import('./types').Edition, slate, now)
  it('marks started games and games that left the slate', () => {
    expect(e.lead).toBe(daily.lead)
    expect(e.discoveries.map((l) => [l.game_id, l.state, l.frozen])).toEqual(
      [['L1', 'in', true], ['U2', 'pre', false], ['GONE', 'post', true]])
    expect(e.free_research.map((c) => c.frozen)).toEqual([true, false])
  })
  it('drops previews and lines for games already played', () => {
    expect(e.stories.map((s) => s.id)).toEqual(edition.stories.map((s) => s.id))
    expect(e.research.rows.map((r) => r.game_id)).toEqual(['U2'])
  })
})

describe('transitions between edition refreshes', () => {
  it('keeps the first scoreboard during an outage and retries until recovery', () => {
    const before = editionFeed({ day: '2026-12-28', generated_at: '2026-12-28T20:00:00Z', scoreboard: slate })
    const failed = mergeLive(before, { ...before, scoreboard: [], failed: ['nfl'] })
    expect(failed.scoreboard.map(g => g.game_id)).toEqual(slate.map(g => g.game_id))
    expect(failed.scoreboard.every(g => g.stale)).toBe(true)
    expect(needsRefresh(failed)).toBe(true)
    expect(needsRefresh({ ...failed, scoreboard: [] })).toBe(true)
    expect(mergeLive(failed, before).scoreboard).toEqual(slate)
    expect(needsRefresh({ ...before, scoreboard: [game('final', 'post')] })).toBe(false)
  })

  it('freezes the lead and its chart before the next edition arrives', () => {
    const input = { ...edition, trending: [{ league: 'nfl', game_id: 'U1', line: 60.5, player_id: 1, market: 'rushing_yards' }] }
    const next = reconcileEdition(input as unknown as import('./types').Edition, [game('U1', 'in')])
    expect(next.trending[0].line).toBeNull()
    expect(next.lead?.state).toBe('in')
    expect(next.lead?.frozen).toBe(true)
    expect(next.lead?.links.share).toBe('/game/nfl/U1')
    expect(next.free_research[0].frozen).toBe(true)
    expect(edition.lead.frozen).toBe(false)
  })

  it('closes a pregame offer when its game is unread, canceled or gone from the slate', () => {
    const now = Date.parse('2026-12-28T17:00:00Z')
    const input = { ...edition, trending: [{ league: 'nfl', game_id: 'U1', line: 60.5, player_id: 1, market: 'rushing_yards' }],
      research: { total: 1, free: 0, leagues: [], rows: [{ league: 'nfl', game_id: 'U1', start_time: '2026-12-28T21:25:00Z' }] },
    } as unknown as import('./types').Edition
    const open = reconcileEdition(input, slate, now)
    expect(open.lead).toBe(input.lead)
    expect(open.trending[0].line).toBe(60.5)
    expect(open.research).toBe(input.research)
    for (const g of [game('U1', 'pre', { stale: true }), game('U1', 'pre', { flag: 'canceled' })]) {
      const next = reconcileEdition(input, [g], now)
      expect(next.lead).toBeNull()
      expect(next.free_research).toEqual([])
      expect(next.trending[0].line).toBeNull()
    }
    const gone = reconcileEdition(input, [], Date.parse('2026-12-29T09:00:00Z'))
    expect(gone.lead).toMatchObject({ state: 'post', frozen: true, links: { share: '/game/nfl/U1' } })
    expect(gone.trending[0].line).toBeNull()
    expect(gone.free_research[0].frozen).toBe(true)
    expect(gone.research).toMatchObject({ rows: [], trimmed: true })
  })

  it('never turns a game called off into a final after it leaves the slate', () => {
    const now = Date.parse('2026-12-29T07:00:00Z')
    const input = { ...edition, trending: [], research: { total: 0, free: 0, leagues: [], rows: [] } } as unknown as import('./types').Edition
    const feed = (day: string, scoreboard: SlateGame[], at = '05:00') => ({ ...editionFeed({ day, generated_at: `2026-12-29T${at}:00Z`, scoreboard }) })
    const off = mergeLive(feed('2026-12-28', slate), feed('2026-12-28', [game('U1', 'pre', { flag: 'postponed' })]))
    const next = mergeLive(mergeLive(off, feed('2026-12-29', [], '06:01')), feed('2026-12-29', [], '06:02'))
    expect(next.withdrawn).toEqual(['nfl:U1'])
    const e = reconcileEdition(input, next.scoreboard, now, next.withdrawn)
    expect(e.lead).toBeNull()
    expect(e.free_research).toEqual([])
    // The edition's own row can say so too.
    expect(reconcileEdition({ ...input, scoreboard: [game('U1', 'pre', { flag: 'canceled' })] }, [], now).lead).toBeNull()
    // Back on the slate: no longer withdrawn.
    expect(mergeLive(next, feed('2026-12-29', [game('U1', 'pre')], '06:03')).withdrawn).toEqual([])
    // Only gone: shown as a pregame piece, without a final nobody confirmed.
    const gone = reconcileEdition(input, [], now)
    expect(kickerTime(gone.lead!)).toBe('PREGAME STORY')
    expect(kickerTime(reconcileEdition(input, [game('U1', 'post')], now).lead!)).toBe('PREGAME STORY · GAME FINAL')
    // Started, not finished: the label says it is the pregame story, never live and before at once.
    const underway = kickerTime(reconcileEdition(input, [game('U1', 'in')], now).lead!)
    expect(underway).toBe('PREGAME STORY · GAME UNDER WAY')
    expect(underway).not.toMatch(/LIVE.*BEFORE THE GAME/)
  })

  it('takes the featured prop off a preview whose game is called off or unread', () => {
    const preview = story('U1', 'preview', { lead: { headline: 'h', featured: { player: 'P' } } })
    const input = { ...edition, trending: [], stories: [preview] } as unknown as import('./types').Edition
    expect(reconcileEdition(input, [game('U1', 'pre')]).stories[0]).toBe(preview)
    for (const extra of [{ flag: 'canceled' as const }, { stale: true }]) {
      expect(reconcileEdition(input, [game('U1', 'pre', extra)]).stories[0].lead).toEqual({ headline: 'h', featured: undefined })
    }
  })

  it('takes a game called off, and one put back on, from a later response', () => {
    const feed = (g: SlateGame, minute: string) => editionFeed({ day: '2026-12-28', generated_at: `2026-12-28T20:${minute}:00Z`, scoreboard: [g] })
    const off = mergeLive(feed(game('A', 'in'), '00'), feed(game('A', 'pre', { flag: 'postponed' }), '01'))
    expect(off.scoreboard[0]).toMatchObject({ state: 'pre', flag: 'postponed' })
    const zero = feed(game('A', 'post', { flag: 'postponed' }), '02')
    expect(mergeLive(zero, feed(game('A', 'in'), '03')).scoreboard[0]).toEqual(game('A', 'in'))
  })

  it('takes a pause in play and its restart, but no other reversal', () => {
    const feed = (g: SlateGame, minute: string) => editionFeed({ day: '2026-12-28', generated_at: `2026-12-28T20:${minute}:00Z`, scoreboard: [g] })
    const step = (from: SlateGame, to: SlateGame) => mergeLive(feed(from, '00'), feed(to, '01')).scoreboard[0]
    const [playing, over] = [score(game('A', 'in'), 1, 2), score(game('A', 'post'), 1, 2)]
    const held = { ...over, flag: 'suspended' as const }
    expect(step(held, playing)).toEqual(playing)
    expect(step(playing, game('A', 'pre', { flag: 'suspended' })).flag).toBe('suspended')
    for (const [from, to] of [[over, { ...playing, flag: 'suspended' as const }], [playing, game('A', 'pre', { flag: 'delayed' })], [held, game('A', 'pre')], [over, playing]]) {
      expect(step(from, to)).toEqual({ ...from, stale: true })
    }
  })

  it('marks only scores under way and started games unread when no live response arrives', () => {
    const feed = editionFeed({ day: '2026-12-28', generated_at: '2026-12-28T20:00:00Z', scoreboard: slate })
    const next = markUnread(feed, Date.parse('2026-12-28T21:30:00Z'))
    expect(next.scoreboard.filter((g) => g.stale).map((g) => g.game_id)).toEqual(['L1', 'L2', 'U1'])
    expect(markUnread(next, Date.parse('2026-12-28T21:30:00Z'))).toBe(next)
  })

  it('adds the new edition’s rows for a league the live feed cannot read', () => {
    const carried = game('L1', 'in', { stale: true })
    const feed = { ...editionFeed({ day: '2026-12-29', generated_at: '2026-12-29T10:00:00Z', scoreboard: [carried] }), failed: ['nfl'] }
    const seed = { day: '2026-12-29', scoreboard: [game('L1', 'pre'), game('N1', 'pre'), game('H1', 'pre', { league: 'nhl' })] }
    expect(fillFailed(feed, seed).scoreboard).toEqual([carried, game('N1', 'pre', { stale: true })])
    expect(fillFailed({ ...feed, failed: [] }, seed).scoreboard).toEqual([carried])
    expect(fillFailed(feed, { ...seed, day: '2026-12-28' })).toBe(feed)
  })

  it('keeps the standalone slot even when its clip drops off the latest response', () => {
    const active = clip('old', { playback: { kind: 'brightcove', id: 'old' } })
    const pin = pinOf(buildGameFeed({ edition, clips: [active] }), clipKey(active))
    const clips = ['a', 'b', 'c'].map(id => clip(id))
    const scoreboard = [game('L2', 'post'), game('U1', 'in')]
    const held = buildGameFeed({ edition, clips, scoreboard, pin })
    expect(held.live.find(i => i.game.game_id === 'L2')?.clips[0]).toEqual(active)
    expect(held.live.some(i => i.game.game_id === 'U1')).toBe(true)
    expect(buildGameFeed({ edition, clips, scoreboard }).past[0].clips).toEqual(clips)
  })
})

it('restricts the recap to a verified completed slate and excludes historical games', () => {
  const final = game('P1', 'post')
  const feed = buildGameFeed({ edition, scoreboard: [final, game('P2', 'post')],
    clips: [clip('today', { game_id: 'P1' }), clip('old', { game_id: 'P2' })] })
  const live = editionFeed({ scoreboard: [final], day: '2026-12-28', generated_at: '' })
  expect(recapQueue(feed, live).map(c => c.clip_id)).toEqual(['today'])
  expect(recapQueue(feed, null)).toEqual([])
  for (const extra of [game('x', 'in'), game('x', 'pre'), game('x', 'post', { stale: true }),
    game('x', 'in', { flag: 'suspended' }), game('x', 'pre', { flag: 'delayed' })]) {
    expect(recapQueue(feed, { ...live, scoreboard: [final, extra] })).toEqual([])
  }
  expect(recapQueue(feed, { ...live, scoreboard: [] })).toEqual([])
  expect(recapQueue(feed, { ...live, failed: ['nba'] })).toEqual([])
  expect(recapQueue(feed, { ...live, absent: { scoreboard_nba_yesterday: 'missing' } })).toEqual([])
  expect(recapQueue(feed, { ...live, scoreboard: [final, game('x', 'pre', { flag: 'postponed' })] })).toHaveLength(1)
})

it('orders untimed NHL goals by score within the same game', () => {
  const goal = (id: string, away: number, home: number) => clip(id, { league: 'nhl', published_at: null,
    play_score: { away, home, period: 2 } })
  expect(orderMoments([goal('a', 1, 0), goal('z', 3, 1)])[0].clip_id).toBe('z')
})

describe('a started featured game shows the game page\u2019s last pregame line', () => {
  // Dec 29: the morning edition featured Kirby Dach points 0.5, last seen Dec 28 6:04 PM CT. By
  // puck drop the game page's lead was Dach shots on goal 1.5, captured Dec 29 1:06 PM CT.
  const morning = lead('U1', { featured: { player_id: 25766, player: 'Kirby Dach', team: 'DET', market: 'points',
    market_label: 'Points', line: 0.5, provider: 'Sleeper (via RotoWire)', captured_at: '2026-12-29T00:04:00Z',
    windows: [], chart: [], last_five: [] }, images: { hero: null, mobile: { id: 'dach' } as any } })
  const card = { league: 'nfl', game_id: 'U1', header: 'U1 header', player_id: 25766, player: 'Kirby Dach', team: 'DET',
    market: 'points', market_label: 'Points', line: 0.5, provider: 'Sleeper (via RotoWire)',
    captured_at: '2026-12-29T00:04:00Z', windows: [], chart: [], history: '/old', frozen: false } as ResearchCard
  const gameLead = (id: string, player_id = 25766): GameLead => ({ league: 'nfl', game_id: id, header: `${id} header`,
    headline: 'Kirby Dach cleared 1.5 shots on goal in 2 of the last five games. Tonight\u2019s line is 1.5.', body: 'b2',
    window_title: 'w', window_text: 'wt', caveat: 'c', stakes: [], start_time: '2026-12-28T18:00:00Z', updated_at: '2026-12-29T23:05:00Z',
    featured: { player_id, player: player_id === 25766 ? 'Kirby Dach' : 'Alexis Lafreni\u00e8re', team: 'DET', market: 'shots',
      market_label: 'Shots on goal', line: 1.5, provider: 'BetMGM (via RotoWire)', captured_at: '2026-12-29T19:06:41Z',
      windows: [{ games: 5, cleared: 2, pct: 40 }], chart: [], last_five: [] },
    links: { history: '/player/25766?league=nhl&market=shots&line=1.5', props: '/game/nhl/U1#props', share: '/game/nhl/U1?story=lead' } })
  const input = { ...edition, lead: morning, discoveries: [lead('U2')], free_research: [card], trending: [],
    research: { total: 0, free: 0, leagues: [], rows: [] } } as unknown as import('./types').Edition
  const now = Date.parse('2026-12-28T19:00:00Z')
  const live = [game('U1', 'in'), game('U2', 'pre', { start_time: '2026-12-29T01:20:00Z' })]

  it('replaces the card and its chart with the game page\u2019s line once the game starts', () => {
    const e = reconcileEdition(input, live, now, [], [gameLead('U1'), gameLead('U2')])
    expect(e.lead).toMatchObject({ frozen: true, state: 'in', headline: gameLead('U1').headline,
      featured: { market: 'shots', line: 1.5, provider: 'BetMGM (via RotoWire)', captured_at: '2026-12-29T19:06:41Z' },
      links: { history: '/player/25766?league=nhl&market=shots&line=1.5', share: '/game/nfl/U1' } })
    // Same player: his photo stays.
    expect(e.lead!.images).toEqual(morning.images)
    expect(e.free_research[0]).toMatchObject({ game_id: 'U1', market: 'shots', line: 1.5, frozen: true,
      captured_at: '2026-12-29T19:06:41Z', history: '/player/25766?league=nhl&market=shots&line=1.5' })
    // A game that has not started keeps the edition's own lead.
    expect(e.discoveries[0].headline).toBe('U2 headline')
  })

  it('drops the photo when the game page features another player, and keeps the edition without a game lead', () => {
    const e = reconcileEdition(input, live, now, [], [gameLead('U1', 26089)])
    expect(e.lead!.featured.player).toBe('Alexis Lafreni\u00e8re')
    expect(e.lead!.images).toBeUndefined()
    const plain = reconcileEdition(input, live, now)
    expect(plain.lead).toMatchObject({ frozen: true, featured: { market: 'points', line: 0.5 } })
    expect(plain.free_research[0]).toMatchObject({ line: 0.5, frozen: true })
    // Before the start nothing changes, whatever the live refresh carries.
    expect(reconcileEdition(input, [game('U1', 'pre'), live[1]], now, [], [gameLead('U1')]).lead).toBe(morning)
  })
})
