import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import GameStoryLead from './GameStoryLead'

jest.mock('next/link', () => ({ __esModule: true, default: 'a' }))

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
    serve('post')
    const { container } = render(<GameStoryLead league="nhl" gameId="401892999" state="post" />)
    await waitFor(() => expect(container.innerHTML).toBe(''))
  })

  it('hides itself when the lead endpoint says final, even before the page knows', async () => {
    serve('post')
    const { container } = render(<GameStoryLead league="nhl" gameId="401892999" />)
    await waitFor(() => expect(container.innerHTML).toBe(''))
    expect(screen.queryByText(lead.headline)).toBeNull()
  })

  it('sits flat in one card without the matchup line or the update footer', async () => {
    serve('pre')
    const { container } = render(<GameStoryLead league="nhl" gameId="401892999" />)
    await waitFor(() => expect(screen.getByText(lead.headline)).toBeTruthy())
    expect(screen.queryByText(lead.header)).toBeNull()
    expect(container.textContent).not.toMatch(/Story updated|Game logs through|captured/)
    expect(container.querySelectorAll('article section.border, article section .border').length).toBe(0)
    expect(screen.getByText('0/5')).toBeTruthy()
  })

  it('keeps the last team name inside a 20-game chart', async () => {
    const chart = Array.from({ length: 20 }, (_, i) => ({ date: `2026-12-${String(28 - i).padStart(2, '0')}`, opponent: i ? 'BOS' : 'WPG', value: 1, cleared: false }))
    ;(global as any).fetch = jest.fn(() => Promise.resolve({ json: () => Promise.resolve({
      lead: { ...lead, featured: { ...lead.featured, chart } }, frozen: false, state: 'pre',
    }) }))
    render(<GameStoryLead league="nhl" gameId="401892999" />)
    const last = await screen.findByText('WPG')
    expect(last.getAttribute('text-anchor')).toBe('end')
    expect(last.getAttribute('x')).toBe('320')
    expect(screen.getAllByText('BOS')[0].getAttribute('text-anchor')).toBe('middle')
  })

  it('still opens from a shared story link after the game', async () => {
    serve('post')
    Element.prototype.scrollIntoView = jest.fn()
    render(<GameStoryLead league="nhl" gameId="401892999" state="post" focus />)
    await waitFor(() => expect(screen.getByText(lead.headline)).toBeTruthy())
  })
})

it('leads with the final, keeps the zero and hides the frozen article until expanded', async () => {
  const current = { phase: 'final', scores: [2, 8], headline: 'CAR score 8 goals against PIT in 8–2 win',
    resolution: { text: 'Kaedan Korczak · Points · 0 vs 0.5 (under)' } }
  global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ lead, frozen: true, state: 'post', current }) })
  const { rerender } = render(<GameStoryLead league="nhl" gameId="401892999" state="post" tick="2-8" />)
  expect(await screen.findByText(current.headline)).toBeTruthy()
  expect(screen.getByText(current.resolution.text)).toBeTruthy()
  expect(screen.getByText(lead.headline).closest('details')?.open).toBe(false)
  rerender(<GameStoryLead league="nhl" gameId="401892999" state="post" tick="3-8" />)
  await waitFor(() => expect(screen.queryByText(current.headline)).toBeNull())
})

it('uses the surname before a suffix in the history link', async () => {
  const tracy = { ...lead, featured: { ...lead.featured, player: 'Tyrone Tracy Jr.' } }
  global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ lead: tracy }) })
  render(<GameStoryLead league="nfl" gameId="401873155" />)
  expect(await screen.findByText('Explore Tracy’s history')).toBeTruthy()
})

it('switches the headline, share target and player together and ignores vertical gestures', async () => {
  const second = { ...lead, headline: 'Second prop', featured: { ...lead.featured, player_id: 2, player: 'Another Player' },
    links: { ...lead.links, history: '/player/2' } }
  global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ lead: { ...lead, alternatives: [second] } }) })
  const writeText = jest.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  const view = render(<GameStoryLead league="nhl" gameId="401892999" />)
  fireEvent.click(await screen.findByLabelText('Next prop'))
  expect(screen.getByText('Explore Player’s history').getAttribute('href')).toBe('/player/2')
  fireEvent.click(screen.getByText('Share'))
  await screen.findByText('Link copied')
  expect(writeText).toHaveBeenCalledWith(expect.stringContaining('&card=2%3Apoints%3A0.5'))
  const article = screen.getByRole('article')
  fireEvent.touchStart(article, { touches: [{ clientX: 120, clientY: 40 }] })
  fireEvent.touchEnd(article, { changedTouches: [{ clientX: 60, clientY: 280 }] })
  expect(screen.getByText('Second prop')).toBeTruthy()
  fireEvent.touchStart(article, { touches: [{ clientX: 120, clientY: 40 }] })
  fireEvent.touchEnd(article, { changedTouches: [{ clientX: 260, clientY: 45 }] })
  expect(screen.getByText(lead.headline)).toBeTruthy()
  view.rerender(<GameStoryLead league="nhl" gameId="401892999" requestedCard="2:points:0.5" />)
  expect(await screen.findByText('Second prop')).toBeTruthy()
})
