import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import GameStoryLead from './GameStoryLead'

jest.mock('next/link', () => ({ __esModule: true, default: ({ children, href }: any) => <a href={href}>{children}</a> }))

const lead = {
  league: 'nhl', game_id: '401892999', header: 'Pittsburgh Penguins at Carolina Hurricanes',
  headline: 'Kaedan Korczak has finished under 0.5 points in five straight games.',
  body: 'Korczak averaged 0.0 points over the last five games.',
  window_title: 'How far back you look matters.', window_text: 'Korczak cleared 0.5 in none of the last five.',
  featured: {
    player_id: 1, player: 'Kaedan Korczak', team: 'PIT', market: 'points', market_label: 'Points',
    line: 0.5, provider: 'DraftKings', captured_at: null,
    windows: [{ games: 5, cleared: 0, pct: 0 }], last_five: [], chart: [],
  },
  caveat: '', stakes: [], start_time: '2026-12-27T00:00:00Z',
  links: { history: '/player/1', props: '#props', share: '/game/nhl/401892999?story=lead' },
  updated_at: '2026-12-26T20:00:00Z', logs_through: null,
}

function serve(state: string) {
  const fetchMock = jest.fn().mockResolvedValue({ json: async () => ({ lead, frozen: state !== 'pre', state }) })
  ;(global as any).fetch = fetchMock
  return fetchMock
}

describe('GameStoryLead and the game clock', () => {
  it('shows the pregame story before the game and while it is live', async () => {
    for (const state of ['pre', 'in']) {
      serve(state)
      const { unmount } = render(<GameStoryLead league="nhl" gameId="401892999" />)
      await waitFor(() => expect(screen.getByText(lead.headline)).toBeTruthy())
      unmount()
    }
  })

  it('steps aside once the game is final, so the page opens on the result', async () => {
    const fetchMock = serve('post')
    const { container } = render(<GameStoryLead league="nhl" gameId="401892999" final />)
    expect(container.innerHTML).toBe('')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('hides itself when the lead endpoint says final, even before the page knows', async () => {
    serve('post')
    const { container } = render(<GameStoryLead league="nhl" gameId="401892999" />)
    await waitFor(() => expect(container.innerHTML).toBe(''))
    expect(screen.queryByText(lead.headline)).toBeNull()
  })

  it('still opens from a shared story link after the game', async () => {
    serve('post')
    Element.prototype.scrollIntoView = jest.fn()
    render(<GameStoryLead league="nhl" gameId="401892999" final focus />)
    await waitFor(() => expect(screen.getByText(lead.headline)).toBeTruthy())
  })
})
