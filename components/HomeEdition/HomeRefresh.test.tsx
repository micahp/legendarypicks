import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import edition from './fixture.json'
import fx from './for-you-fixture.json'

// The page across live refreshes: kickoffs, finals, failed reads and playback. The games copy the
// real LA at VAN row and next-goal market (for-you-fixture.json _source) with test ids and times.
jest.mock('next/head', () => ({ __esModule: true, default: () => null }))

import Home from '../../pages/index'

const NOW = Date.parse('2026-12-29T03:15:00Z')
const row: any = fx.scoreboard.find((g) => g.game_id === '401893018')
const at = (clock: string) => `2026-12-29T${clock}:00Z`
const game = (id: string, state: string, clock: string, extra: any = {}) => ({
  ...row, game_id: id, link: `/game/nhl/${id}`, state, start_time: at(clock), status: '',
  status_detail: state === 'in' ? '2nd' : state === 'post' ? 'Final' : '',
  away: { ...row.away, score: state === 'pre' ? null : 1 }, home: { ...row.home, score: state === 'pre' ? null : 2 }, ...extra,
})
const goal = (gameId: string, id: string, clock: string) => ({
  league: 'nhl', game_id: gameId, clip_id: id, provider: 'nhl', play_id: null, headline: `Goal ${id}`, poster: null,
  duration: 42, occurred_at: at(clock), published_at: at(clock), kind: 'play', playback: { kind: 'brightcove', id },
  source_url: `https://www.nhl.com/video/${id}`, play_score: null,
})
const pending = { athleteId: '4697725', athleteName: 'Alex Laferriere', team: 'LA', settledAt: null }

let board: any[], clips: any[], picks: any[], reads: string[], players: any[], liveOk: boolean, tick: number, extra: any
let market: (id: string) => any
let absent: Record<string, string>, post: () => any
const ok = (data: unknown) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(JSON.parse(JSON.stringify(data))) })
const down = (status: number) => Promise.resolve({ ok: false, status, json: () => Promise.resolve({}) })

beforeEach(() => {
  clips = []; picks = []; reads = []; players = []; liveOk = true; tick = 0; extra = {}
  market = () => fx.options
  absent = {}; post = () => down(404)
  jest.spyOn(Date, 'now').mockReturnValue(NOW)
  jest.spyOn(console, 'warn').mockImplementation(() => undefined)
  ;(window as any).bc = (el: HTMLElement) => {
    const p: any = { el, disposed: false, on: (e: string, f: () => void) => { p[e] = f }, ready: (f: () => void) => f(),
      play: () => Promise.resolve(), dispose: () => { p.disposed = true } }
    players.push(p)
    return p
  }
  ;(global as any).fetch = jest.fn((url: string) => {
    if (url === '/api/home/edition') {
      return ok({ ...edition, day: '2026-12-28', generated_at: new Date(NOW - 1e6).toISOString(), scoreboard: board, lead: null,
        discoveries: [], free_research: [], stories: [], recent_finals: [], trending: [], research: { ...edition.research, rows: [] }, ...extra })
    }
    if (url === '/api/home/live') {
      return liveOk ? ok({ day: '2026-12-28', generated_at: new Date(NOW + ++tick * 60000).toISOString(), scoreboard: board, clips, failed: [], absent }) : down(503)
    }
    if (url === '/api/sports/live-picks') return post()
    if (url.startsWith('/api/sports/picks/me')) return ok({ picks })
    if (url.startsWith('/api/collectibles/me')) return ok({ cards: [] })
    if (url.startsWith('/api/sports/live-picks/options')) {
      const id = new URLSearchParams(url.split('?')[1]).get('gameId')!
      reads.push(id)
      const m = market(id)
      return m ? ok({ ...m, gameId: id }) : down(503)
    }
    return down(404)
  })
})
afterEach(() => { jest.restoreAllMocks(); delete (window as any).bc })

const settle = () => act(async () => {})
const open = async () => { await act(async () => { render(<Home />) }); await settle() }
const refresh = async () => { await act(async () => { document.dispatchEvent(new Event('visibilitychange')) }); await settle() }
const play = async (id: string) => { fireEvent.click(screen.getByLabelText(`Play: Goal ${id}`)); await settle() }
const replace = (g: any) => { board = board.map((x) => (x.game_id === g.game_id ? g : x)) }

describe('playback across refreshes', () => {
  it('keeps the third card’s player when an earlier-listed game kicks off', async () => {
    board = [game('L1', 'in', '01:00'), game('L2', 'in', '01:10'), game('L3', 'in', '01:20'), game('U1', 'pre', '03:20')]
    clips = [goal('L3', 'c3', '02:00'), goal('L1', 'c1', '02:20'), goal('L2', 'c2', '02:10')]
    await open(); await play('c3')
    replace(game('U1', 'in', '03:20')); await refresh()
    expect(players).toHaveLength(1)
    expect(players[0].disposed).toBe(false)
    expect(document.contains(players[0].el)).toBe(true)
  })

  it('keeps the third final’s player when a live game ends', async () => {
    board = [game('L1', 'in', '01:00'), game('P1', 'post', '00:30'), game('P2', 'post', '00:20'), game('P3', 'post', '00:10')]
    clips = [goal('P3', 'p3', '02:00')]
    await open(); await play('p3')
    replace(game('L1', 'post', '01:00')); await refresh()
    expect(players).toHaveLength(1)
    expect(document.contains(players[0].el)).toBe(true)
  })

  it.each([
    ['a newer clip arrived', () => { clips = [goal('L1', 'new', '02:30'), ...clips] }],
    ['the game went final', () => replace(game('L1', 'post', '01:00'))],
  ])('does not start again at the end when %s', async (_, change) => {
    board = [game('L1', 'in', '01:00')]
    clips = [goal('L1', 'old', '02:00')]
    await open(); await play('old')
    change(); await refresh()
    expect(document.contains(players[0].el)).toBe(true)
    await act(async () => { players[0].ended() })
    expect(players).toHaveLength(1)
    expect(players[0].disposed).toBe(true)
    await play('old') // the poster is back and plays on request
    expect(players).toHaveLength(2)
  })
})

describe('the next-goal market across refreshes', () => {
  const pick = () => screen.queryByText(/Your pick to score next/)
  const question = () => screen.queryByText('Who scores next?')

  it('keeps the saved pick through a failed read and never asks from old data', async () => {
    board = [game('L1', 'in', '01:00')]
    market = () => ({ ...fx.options, open: false, picks: [pending] })
    await open()
    expect(pick()).toBeTruthy()
    market = () => null; await refresh()
    expect(pick()).toBeTruthy()
    expect(question()).toBeNull()
    market = () => ({ ...fx.options, open: true, picks: [{ ...pending, settledAt: NOW }] }); await refresh()
    expect(pick()).toBeNull()
    expect(question()).toBeTruthy()
  })

  it('closes an open question while its market cannot be read', async () => {
    board = [game('L1', 'in', '01:00')]
    await open()
    expect(question()).toBeTruthy()
    replace(game('L1', 'in', '01:00', { home: { ...row.home, score: 3 } })); market = () => null; await refresh()
    expect(question()).toBeNull()
    market = () => fx.options; await refresh()
    expect(question()).toBeTruthy()
  })

  it('keeps reading the game with an unsettled pick when a picked game starts', async () => {
    board = [game('A', 'in', '01:00'), game('B', 'in', '01:30'), game('C', 'pre', '03:16')]
    picks = [{ matchKey: 'nhl:C', league: 'nhl', side: 'B', result: null }]
    market = (id) => ({ ...fx.options, open: false, picks: id === 'B' ? [pending] : [] })
    await open()
    replace(game('C', 'in', '03:16')); await refresh()
    market = (id) => ({ ...fx.options, open: false, picks: id === 'B' ? [{ ...pending, settledAt: NOW }] : [] }); await refresh()
    expect(pick()).toBeNull()
  })

  it('reads a market again that was closed at puck drop, and an open one only once', async () => {
    board = [game('L1', 'in', '03:10')]
    market = () => ({ ...fx.options, open: false, picks: [] })
    await open()
    market = () => ({ ...fx.options, picks: [] }); await refresh()
    expect(question()).toBeTruthy()
    const count = reads.length
    await refresh(); await refresh()
    expect(reads).toHaveLength(count)
  })
})

describe('a next-goal pick being saved', () => {
  const pick = () => screen.queryByText(/Your pick to score next/)
  const choose = async () => { fireEvent.click(screen.getByLabelText(/Pick Alex Laferriere/)); await settle() }

  it('keeps the pick when a later read of the same market fails', async () => {
    board = [game('L1', 'in', '01:00')]
    await open()
    let answer: (v: any) => void
    const readback = new Promise((r) => { answer = r })
    post = () => ok({})
    market = () => ({ ...fx.options, open: false, picks: [pending] })
    const fetched = global.fetch as jest.Mock
    const serve = fetched.getMockImplementation()!
    let hold = true
    fetched.mockImplementation((url: string) => {
      if (hold && url.startsWith('/api/sports/live-picks/options')) { hold = false; return readback }
      return serve(url)
    })
    await choose()
    const good = await ok({ ...market('L1'), gameId: 'L1' })
    replace(game('L1', 'in', '01:00', { home: { ...row.home, score: 3 } })); market = () => null
    let fail: (v: any) => void
    const later = new Promise((r) => { fail = r })
    hold = true
    fetched.mockImplementation((url: string) => (url.startsWith('/api/sports/live-picks/options') ? later : serve(url)))
    await refresh()
    await act(async () => { answer(good) })
    expect(pick()).toBeTruthy()
    await act(async () => { fail(await down(503)) })
    expect(pick()).toBeTruthy()
  })

  it('says so when the pick was sent but cannot be read back, then shows it', async () => {
    board = [game('L1', 'in', '01:00')]
    await open()
    post = () => ok({}); market = () => null
    await choose()
    expect(screen.getByText(/The pick was sent, but it did not show/)).toBeTruthy()
    market = () => ({ ...fx.options, open: false, picks: [pending] }); await refresh()
    expect(pick()).toBeTruthy()
  })
})

it('keeps a carried live game when only yesterday’s slate fails, and reads again', async () => {
  board = [game('L1', 'in', '01:00')]
  await open()
  board = []; absent = { scoreboard_nhl_yesterday: 'scoreboard read failed: TimeoutError' }; await refresh()
  expect(screen.getAllByText('Score not refreshed').length).toBeGreaterThan(0)
  absent = {}; board = [game('L1', 'in', '01:00')]; await refresh()
  expect(screen.queryAllByText('Score not refreshed')).toHaveLength(0)
})

it('takes a postponed game’s prop line down and keeps it down after the game leaves the slate', async () => {
  const line = { ...edition.research.rows[0], league: 'nhl', game_id: 'U2', player: 'Line Probe', start_time: at('05:00') }
  board = [game('U2', 'pre', '05:00'), game('U3', 'pre', '05:30')]
  extra = { research: { ...edition.research, rows: [line] } }
  await open()
  expect(screen.queryAllByText('Line Probe').length).toBeGreaterThan(0)
  replace(game('U2', 'pre', '05:00', { flag: 'postponed' })); await refresh()
  expect(screen.queryAllByText('Line Probe')).toHaveLength(0)
  board = board.filter((g) => g.game_id !== 'U2'); await refresh()
  expect(screen.queryAllByText('Line Probe')).toHaveLength(0)
})

it('withdraws a started game’s offer when the live read fails, and keeps a later game’s', async () => {
  board = [game('U1', 'pre', '03:16'), game('U2', 'pre', '05:00')]
  const lead = (id: string, start: string) => ({ ...edition.lead, league: 'nhl', game_id: id, headline: `Lead ${id}`, start_time: at(start), frozen: false, state: 'pre', current: undefined })
  extra = { lead: lead('U1', '03:16'), discoveries: [lead('U2', '05:00')] }
  await open()
  expect(screen.queryAllByText('Lead U1').length).toBeGreaterThan(0)
  liveOk = false
  ;(Date.now as jest.Mock).mockReturnValue(Date.parse(at('03:17')))
  await refresh()
  expect(screen.queryAllByText('Lead U1')).toHaveLength(0)
  expect(screen.queryAllByText('Lead U2').length).toBeGreaterThan(0)
  expect(screen.getAllByText('Score not refreshed')).toHaveLength(1)
})

it('refreshes a settled winner after a final, including late grading', async () => {
  board = [game('G', 'in', '02:00')]
  picks = [{ matchKey: 'nhl:G', league: 'nhl', side: 'B', result: null }]
  await open()
  replace(game('G', 'post', '02:00'))
  await refresh()
  expect(screen.getByText(/Your pick.*Result pending/)).toBeTruthy()
  picks = [{ ...picks[0], result: 'won' }]
  await refresh()
  expect(screen.getByText(/Your pick.*won/)).toBeTruthy()
})

it('adds a delayed official NBA reel above the ESPN link, only loading it on Play', async () => {
  board = [game('91', 'post', '02:00', { league: 'nba', link: '/game/nba/91' })]
  const link = { ...goal('91', '5', '03:00'), league: 'nba', provider: 'espn', kind: 'compilation',
    headline: 'Publisher cut', duration: 91, source_url: 'https://www.espn.com/video/clip/_/id/5', playback: { kind: 'link' } }
  clips = [link]
  await open()
  expect(screen.getByText('Publisher cut').closest('a')?.target).toBe('_blank')
  expect(screen.queryByLabelText(/Play:/)).toBeNull()
  const id = 'abcdefghijk'
  clips.push({ ...link, headline: 'Official reel', clip_id: id, provider: 'youtube', duration: null,
    source_url: 'https://www.youtube.com/watch?v=' + id, playback: { kind: 'youtube', id } })
  await refresh()
  const mount = jest.fn().mockImplementation(() => ({ destroy: jest.fn() }))
  ;(window as any).YT = { Player: mount }
  try {
    const button = screen.getByLabelText('Play: Official reel')
    expect(mount).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /Watch all/ })).toBeTruthy()
    fireEvent.click(button)
    await settle()
    expect(mount.mock.calls[0][1].videoId).toBe(id)
    await act(async () => mount.mock.calls[0][1].events.onError())
    expect(screen.getByText('Retry')).toBeTruthy()
    expect(screen.getByText('Publisher cut')).toBeTruthy()
  } finally { delete (window as any).YT }
})

it('applies a saved hometown to live moments before the visible limit', async () => {
  localStorage.setItem('lp.forYou.places', JSON.stringify({ state: 'TX', town: 'Alief', school: '' }))
  try {
    board = ['one', 'two', 'three', 'four', 'hou'].map(id => game(id, 'in', '02:00', {
      league: 'nba', home: { ...row.home, name: id === 'hou' ? 'Houston Rockets' : 'Boston Celtics' },
    }))
    clips = board.map((g, i) => ({ ...goal(g.game_id, g.game_id, '02:0' + (5-i)), league: 'nba' }))
    await open()
    fireEvent.click(await screen.findByRole('button', { name: 'Alief' }))
    expect(screen.getByLabelText('Play: Goal hou')).toBeTruthy()
    expect(screen.queryByLabelText('Play: Goal one')).toBeNull()
  } finally { localStorage.removeItem('lp.forYou.places') }
})
