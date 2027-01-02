import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import edition from './fixture.json'
import fx from './for-you-fixture.json'
import logoIndex from '../../mobile/assets/team-logos/index.json'

// The slate, stories and LA at VAN next-goal market are real LP responses read on 2026-12-29
// (for-you-fixture.json _source); the rest of the edition is the 2026-12-25 fixture. The fan's
// picks and card are test inputs, not a real fan's.
jest.mock('next/head', () => ({ __esModule: true, default: () => null }))

import Home from '../../pages/index'

const NOW = Date.parse('2026-12-29T03:15:00Z')
const nflLive = fx.scoreboard.find((g) => g.league === 'nfl' && g.state === 'in')!
const nextPre = fx.scoreboard.find((g) => g.state === 'pre')!
const card = {
  code: 'test-card', kind: 'called_it', league: 'nhl', gameId: '401893012', subject: 'athlete', name: 'Rieger Lorenz',
  team: 'MIN', teamName: 'Minnesota Wild', color: '#154734', altColor: '#ddcba4', jersey: '48', ribbon: 'Next goal scorer',
  away: 'VGK', home: 'MIN', gameDate: '2026-12-28', lockedAt: NOW - 3 * 3600e3, eventAt: NOW - 2 * 3600e3,
  rarity: { count: 8, total: 31, percent: 25.8, text: '8 of 31 fans called it' }, signature: 'LP fan', status: 'active',
  createdAt: NOW - 2 * 3600e3, photo: { url: '/media/athletes/test.jpg', credit: 'Test credit', focal: { x: 50, y: 30 } },
}

let picks: any[]
let options: any
let cardsOk: boolean
let liveOk: boolean
let posts: { url: string; body: any }[]
const ok = (data: unknown) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data) })

function respond(url: string, init?: RequestInit) {
  if (url === '/api/discovery/events') return ok({})
  if (init?.method === 'POST') {
    const body = JSON.parse(String(init.body))
    posts.push({ url, body })
    if (url === '/api/sports/picks') picks = [{ matchKey: body.matchKey, league: body.league, side: body.side, result: null }]
    if (url === '/api/sports/live-picks') {
      options = { ...options, open: false, picks: [{ athleteId: body.athleteId, athleteName: 'Alex Laferriere', team: 'LA', settledAt: null, photo: null }] }
    }
    return ok({})
  }
  if (url === '/api/home/edition') return ok({ ...edition, scoreboard: fx.scoreboard, stories: fx.stories })
  if (url === '/api/home/live') {
    return liveOk ? ok({ day: '2026-12-28', generated_at: new Date(NOW).toISOString(), scoreboard: fx.scoreboard, clips: [], failed: [] })
      : Promise.resolve({ ok: false, status: 503, json: () => Promise.resolve({}) })
  }
  if (url === '/team-logos/index.json') return ok(logoIndex)
  if (url.startsWith('/api/sports/picks/me')) return ok({ picks })
  if (url.startsWith('/api/collectibles/me')) return cardsOk ? ok({ cards: [card], packs: [] }) : Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({}) })
  if (url.startsWith('/api/sports/live-picks/options')) return ok(options)
  return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) })
}

beforeEach(() => {
  picks = [{ matchKey: `nfl:${nflLive.game_id}`, league: 'nfl', side: 'B', teamA: 'New York Giants', teamB: 'Detroit Lions', result: null }]
  options = JSON.parse(JSON.stringify(fx.options))
  cardsOk = true
  liveOk = true
  posts = []
  jest.spyOn(Date, 'now').mockReturnValue(NOW)
  ;(global as any).fetch = jest.fn((url: string, init?: RequestInit) => respond(url, init))
})
afterEach(() => jest.restoreAllMocks())

async function forYou() {
  await act(async () => { render(<Home />) })
  return within(await screen.findByRole('region', { name: 'For You' }))
}

describe('For You on Home', () => {
  it('draws the v3 groups: earned card, live, then upcoming, split by bands', async () => {
    const fy = await forYou()
    await fy.findByText('You called Lorenz’s goal')
    expect(fy.getByRole('heading', { name: 'For You' })).toBeTruthy()
    expect(fy.getByRole('button', { name: 'Personalize' })).toBeTruthy()
    expect(fy.getAllByRole('button', { pressed: true }).map((b) => b.textContent)).toEqual(['All'])
    expect(fy.getByText('VGK 3 – 4 MIN')).toBeTruthy()
    expect(fy.getByText('Final/OT')).toBeTruthy()
    expect(fy.getByText('Game community').closest('a')!.getAttribute('href')).toBe('/game/nhl/401893012#community')
    expect(fy.getByText('8 of 31 fans picked Lorenz to score that goal.')).toBeTruthy()
    expect(fy.getByText('Your pick to win · leading')).toBeTruthy()
    await fy.findByText('Who scores next?')
    expect(fy.getByRole('button', { name: 'Pick Alex Laferriere (LA) to score next' })).toBeTruthy()
    expect(fy.getByText('Who wins tonight?')).toBeTruthy()
    expect(fy.getAllByTestId('for-you-band')).toHaveLength(2)
    // No outlined boxes in the feed: only the collectible has card styling.
    expect(document.querySelector('section[aria-label="For You"] .border')).toBeNull()
  })

  it('leaves the pick For You shows out of Your Picks', async () => {
    const fy = await forYou()
    await fy.findByText('Detroit Lions')
    expect(screen.getAllByText('Your open picks are in For You.').length).toBeGreaterThan(0)
  })

  it('filters by league and keeps the selected pill pressed', async () => {
    const fy = await forYou()
    await fy.findByText('You called Lorenz’s goal')
    fireEvent.click(fy.getByRole('button', { name: 'NBA' }))
    expect(fy.getByRole('button', { name: 'NBA' }).getAttribute('aria-pressed')).toBe('true')
    expect(fy.queryByText('You called Lorenz’s goal')).toBeNull()
    expect(fy.getByText('Who wins tonight?')).toBeTruthy()
  })

  it('saves a winner pick and confirms it only after reading it back', async () => {
    const fy = await forYou()
    const home = nextPre.home.nickname || nextPre.home.name
    await act(async () => { fireEvent.click(await fy.findByRole('button', { name: home })) })
    expect(posts).toEqual([{ url: '/api/sports/picks', body: { league: nextPre.league, matchKey: `${nextPre.league}:${nextPre.game_id}`, side: 'B' } }])
    // The saved pick stays on screen with the server's confirmation until the fan moves on.
    await waitFor(() => expect(fy.getByText(new RegExp(`Saved: ${home} to win\\. It locks at`))).toBeTruthy())
    expect(fy.getByRole('button', { pressed: true, name: new RegExp(home!) })).toBeTruthy()
    fireEvent.click(fy.getByRole('button', { name: 'Next game' }))
    expect(fy.queryByText(/Saved: /)).toBeNull()
  })

  it('saves a next-goal pick, then shows it as the fan’s live pick', async () => {
    const fy = await forYou()
    await act(async () => { fireEvent.click(await fy.findByRole('button', { name: 'Pick Alex Laferriere (LA) to score next' })) })
    expect(posts[0]).toEqual({ url: '/api/sports/live-picks', body: { league: 'nhl', gameId: '401893018', athleteId: '4697725' } })
    await waitFor(() => expect(fy.getByText('Your pick to score next · 1 shot')).toBeTruthy())
    expect(fy.getByText('Saved. The server has your pick.')).toBeTruthy()
    expect(fy.queryByText('Who scores next?')).toBeNull()
  })

  it('asks no next-goal question while the scores cannot be read', async () => {
    liveOk = false
    const fy = await forYou()
    await fy.findByText('Who wins tonight?')
    expect(fy.queryByText('Who scores next?')).toBeNull()
  })

  it('says the cards could not load instead of showing nothing', async () => {
    cardsOk = false
    const fy = await forYou()
    await fy.findByText('Your cards could not load right now.')
    expect(fy.queryByText('Card earned')).toBeNull()
  })
})

it('reopens the next-goal question when settlement follows the scoreboard change', async () => {
  const changed = fx.scoreboard.map(g => g.game_id === '401893018'
    ? { ...g, home: { ...g.home, score: Number(g.home.score) + 1 } } : g)
  options = { ...options, open: false, picks: [{ athleteId: '4697725', athleteName: 'Alex Laferriere', settledAt: null }] }
  let tick = 0
  ;(global as any).fetch = jest.fn((url: string, init?: RequestInit) => {
    if (url !== '/api/home/live') return respond(url, init)
    tick++
    return ok({ day: '2026-12-28', generated_at: new Date(NOW + tick * 60000).toISOString(),
      scoreboard: JSON.parse(JSON.stringify(tick === 1 ? fx.scoreboard : changed)), clips: [], failed: [] })
  })
  const fy = await forYou()
  await fy.findByText('Your pick to score next · 1 shot')
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
  expect(fy.queryByText('Who scores next?')).toBeNull()
  options = { ...options, open: true, picks: [{ ...options.picks[0], settledAt: NOW + 300000 }] }
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
  await fy.findByText('Who scores next?')
  expect(fy.queryByText('Your pick to score next · 1 shot')).toBeNull()
})
