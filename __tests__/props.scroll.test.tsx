import React from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import MarketSlateBoard from '../components/Props/MarketSlateBoard'
jest.mock('../components/Props/FightForm', () => () => null)

it('loads the next 150 lines when the end enters view, and stops at the end', async () => {
  let notify: IntersectionObserverCallback = () => {}
  const observe = jest.fn()
  const disconnect = jest.fn()
  const originalObserver = global.IntersectionObserver
  const originalFetch = global.fetch
  global.IntersectionObserver = jest.fn(function (callback: IntersectionObserverCallback) {
    notify = callback
    return { observe, disconnect, unobserve: jest.fn() }
  }) as any
  const offers = Array.from({ length: 320 }, (_, i) => ({
    id: i + 1, player_id: i + 1, player_name: `Player ${String(i).padStart(3, '0')}`,
    player_team: 'A', league: 'ufc', market: 'method_of_victory', line: 1,
    side: 'over', source: 'prizepicks', captured_at: '2026-12-12', odds: null,
    game_home: 'A', game_away: 'B', game_date: '2026-12-12',
  }))
  global.fetch = jest.fn((input: RequestInfo | URL) => {
    const url = new URL(String(input), 'http://localhost')
    const body = url.pathname === '/api/props' && url.searchParams.get('offset') === '0' ? offers : []
    return Promise.resolve({ ok: true, json: () => Promise.resolve(body) } as Response)
  }) as any
  try {
    const { container, unmount } = render(<MarketSlateBoard league="ufc" date="2026-12-12" summaryGames={[{ markets: [{ market: 'method_of_victory', count: 320 }] }] as any} />)
    await waitFor(() => expect(container.querySelectorAll('[data-market-row]')).toHaveLength(150))
    expect(screen.queryByText(/Hit rate is loaded only/)).toBeNull()
    expect(screen.queryByRole('button', { name: /show .* more/i })).toBeNull()
    await waitFor(() => expect(observe).toHaveBeenCalled())
    act(() => notify([{ isIntersecting: false } as IntersectionObserverEntry], {} as IntersectionObserver))
    expect(container.querySelectorAll('[data-market-row]')).toHaveLength(150)
    act(() => notify([{ isIntersecting: true } as IntersectionObserverEntry], {} as IntersectionObserver))
    await waitFor(() => expect(container.querySelectorAll('[data-market-row]')).toHaveLength(300))
    act(() => notify([{ isIntersecting: true } as IntersectionObserverEntry], {} as IntersectionObserver))
    await waitFor(() => expect(container.querySelectorAll('[data-market-row]')).toHaveLength(320))
    expect(screen.queryByText('Loading more lines…')).toBeNull()
    unmount()
    expect(disconnect).toHaveBeenCalled()
  } finally {
    global.IntersectionObserver = originalObserver
    global.fetch = originalFetch
  }
})
