import React from 'react'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import PropsPage from '../pages/props'

const date = '2026-12-12'
const games = [
  { game_id: 1, game_ids: [1], date, league: 'nfl', away: 'BUF', home: 'KC', prop_count: 2, markets: [{ market: 'passing_yards', count: 1 }] },
  { game_id: 2, game_ids: [2], date, league: 'nfl', away: 'HOU', home: 'DAL', prop_count: 1, markets: [{ market: 'receiving_yards', count: 1 }] },
]
const offers = games.map((game, i) => ({
  id: i + 1, game_id: game.game_id, market: game.markets[0].market, line: 50.5,
  side: 'over', source: 'prizepicks', captured_at: date, odds: null, player_id: i + 10,
  player_name: i === 0 ? 'First Player' : 'Second Player', player_team: game.away,
  league: 'nfl', game_home: game.home, game_away: game.away, game_date: date,
}))
const json = (body: unknown) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) } as Response)
const originalFetch = global.fetch
beforeEach(() => {
  window.history.replaceState({}, '', '/props?date=' + date)
  global.fetch = jest.fn((input: RequestInfo | URL) => {
    const url = new URL(String(input), 'http://localhost')
    const q = url.searchParams
    if (url.pathname === '/api/navigation/sports') return json({ props: [{ league: 'nfl', sport: 'football' }] })
    if (url.pathname === '/api/props/slate') {
      if (q.get('summary')) return json(games)
      const game = games.find(g => g.game_id === Number(q.get('game_id')))
      return json(game ? [{ ...game, players: [{ id: 11, name: 'Second Player', team: 'HOU', props: [offers[1]] }] }] : [])
    }
    if (url.pathname === '/api/props') return json(Number(q.get('offset')) > 0 ? [] : offers.filter(o =>
      (!q.get('game_id') || o.game_id === Number(q.get('game_id'))) && (!q.get('market') || o.market === q.get('market'))))
    if (url.pathname === '/api/props/history') return json({ games: [] })
    return json([])
  }) as any
})
afterEach(() => { global.fetch = originalFetch; window.history.replaceState({}, '', '/props') })

it('filters market counts and player offers by game, preserves the player view, and returns to all games', async () => {
  render(<PropsPage />)
  await screen.findByRole('link', { name: 'First Player' })
  fireEvent.click(screen.getByRole('button', { name: /HOU @ DAL/ }))
  await screen.findByRole('link', { name: 'Second Player' })
  expect(screen.queryByRole('link', { name: 'First Player' })).toBeNull()
  expect(screen.queryByRole('button', { name: /Passing yards/ })).toBeNull()
  expect((global.fetch as jest.Mock).mock.calls.some(([url]) => String(url).includes('/api/props?') &&
    String(url).includes('game_id=2') && String(url).includes('market=receiving_yards'))).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'By player' }))
  await screen.findByRole('region', { name: 'Game props by player' })
  expect(screen.getByRole('link', { name: 'Second Player' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /All games/ }))
  await waitFor(() => expect(screen.getByRole('button', { name: /All games/ }).getAttribute('aria-pressed')).toBe('true'))
  await screen.findByRole('link', { name: 'First Player' })
})


it('fails closed if a backend returns another game instead of applying the selected fixture filter', async () => {
  const goodFetch = global.fetch
  global.fetch = jest.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    if (url.pathname === '/api/props' && url.searchParams.get('game_id') === '2') {
      return json(Number(url.searchParams.get('offset')) > 0 ? [] : [offers[0]])
    }
    return goodFetch(input, init)
  }) as any
  render(<PropsPage />)
  await screen.findByRole('link', { name: 'First Player' })
  fireEvent.click(screen.getByRole('button', { name: /HOU @ DAL/ }))
  await screen.findByText('The prop board could not be loaded. Try again in a moment.')
  expect(screen.queryByRole('link', { name: 'First Player' })).toBeNull()
  expect(screen.queryByRole('link', { name: 'Second Player' })).toBeNull()
  expect(screen.getByRole('button', { name: /HOU @ DAL/ }).getAttribute('aria-pressed')).toBe('true')
})
