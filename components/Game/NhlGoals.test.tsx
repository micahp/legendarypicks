import { StrictMode } from 'react'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { NhlGoalReplays } from './NhlGoals'
import { LegacyPlayByPlay } from './PlayByPlay'

jest.mock('next/script', () => function PlayerScript({ onReady }: { onReady: () => void }) {
  const { useEffect } = require('react')
  useEffect(onReady, [onReady])
  return null
})

const first = {
  id: '6410226028112', scorer: 'Tyler Bertuzzi', team: 'CHI', period: 3, clock: '06:12',
  away: 0, home: 1, thumbnail: 'https://media.d3.nhle.com/image/private/t_ratio16_9-size20/prd/mwbxpja95ulo84rlck1g',
}
const middle = {
  ...first, id: '6410225357112', scorer: 'Frank Nazar', clock: '17:21', away: 1, home: 2,
}
const last = { ...middle, id: '6410226352112', clock: '19:12', home: 3 }

let endPlayback: () => void
const mockPlayer = {
  ready: (callback: () => void) => callback(),
  on: (_: 'ended', callback: () => void) => { endPlayback = callback },
  dispose: jest.fn(),
  catalog: {
    getVideo: jest.fn((id: string, callback: (error: null, media: object) => void) => callback(null, { id })),
    load: jest.fn(),
  },
}
const mockBc = jest.fn(() => mockPlayer)
const playerWindow = window as typeof window & { bc?: typeof mockBc }

beforeEach(() => {
  jest.clearAllMocks()
  playerWindow.bc = mockBc
})

afterEach(() => {
  delete playerWindow.bc
})

it('shows newest goals first and plays the remaining thumbnails in display order', () => {
  render(<NhlGoalReplays videos={[middle, first, last]} />)
  const section = screen.getByRole('region', { name: 'NHL goal videos' })
  const thumbnails = within(section).getAllByRole('button', { name: /Watch goal:/ })
  expect(thumbnails.map(button => button.getAttribute('aria-label'))).toEqual([
    expect.stringContaining('P3 19:12'),
    expect.stringContaining('P3 17:21'),
    expect.stringContaining('P3 06:12'),
  ])
  const trigger = within(section).getByRole('button', { name: /Watch goal: Frank Nazar · P3 17:21/ })
  expect(trigger.querySelector('img')).toBeTruthy()
  expect(mockBc).not.toHaveBeenCalled()

  fireEvent.click(trigger)
  const player = within(section).getByRole('region', { name: 'NHL goal replay' })
  expect(trigger.getAttribute('aria-controls')).toBe(player.id)
  expect(player.querySelector('video-js')?.getAttribute('data-video-id')).toBe(middle.id)
  expect(mockBc).toHaveBeenCalledWith(expect.any(HTMLElement), { autoplay: true, playsinline: true })
  expect(section.querySelector('dialog')).toBeNull()

  act(() => endPlayback())
  expect(mockPlayer.catalog.load).toHaveBeenCalledWith({ id: first.id })
  expect(within(player).getByText(/06:12/)).toBeTruthy()
  act(() => endPlayback())
  expect(mockPlayer.catalog.load).toHaveBeenCalledTimes(1)
  expect(mockBc).toHaveBeenCalledTimes(1)

  fireEvent.click(trigger)
  expect(within(section).queryByRole('region', { name: 'NHL goal replay' })).toBeNull()
  expect(mockPlayer.dispose).toHaveBeenCalledTimes(1)
  act(() => endPlayback())
  expect(mockPlayer.catalog.load).toHaveBeenCalledTimes(1)
})

it('continues through the scoring rows in their displayed order', () => {
  const played = [first, middle, last]
  render(<LegacyPlayByPlay homeTeam="CHI" awayTeam="PHI" videos={[last, first, middle]}
    allPlays={played.map(video => ({
      clock: video.clock, period: video.period, team_abbrev: video.team,
      away_score: video.away, home_score: video.home, play_text: video.scorer + ' Goal',
      period_disp: '3rd', play_type: 'Goal',
    }))} />)
  fireEvent.click(screen.getByRole('button', { name: /Watch goal: Tyler Bertuzzi/ }))
  act(() => endPlayback())
  expect(mockPlayer.catalog.load).toHaveBeenLastCalledWith({ id: middle.id })
  act(() => endPlayback())
  expect(mockPlayer.catalog.load).toHaveBeenLastCalledWith({ id: last.id })
})

it('keeps one live player under a double mount, as React strict mode does in development', () => {
  const players: { disposed: boolean }[] = []
  playerWindow.bc = jest.fn(() => {
    const p = { ...mockPlayer, disposed: false, dispose: () => { p.disposed = true } }
    players.push(p)
    return p
  }) as unknown as typeof mockBc
  render(<StrictMode><NhlGoalReplays videos={[middle, first, last]} /></StrictMode>)
  fireEvent.click(screen.getByRole('button', { name: /Watch goal: Frank Nazar · P3 17:21/ }))
  const region = screen.getByRole('region', { name: 'NHL goal replay' })
  expect(players.filter(p => !p.disposed)).toHaveLength(1)
  expect(region.querySelectorAll('video-js')).toHaveLength(1)
  // The live player is the one that advances the queue.
  act(() => endPlayback())
  expect(mockPlayer.catalog.load).toHaveBeenCalledWith({ id: first.id })
})

it('moves the playing highlight to the goal in the player as the queue advances', () => {
  render(<NhlGoalReplays videos={[middle, first, last]} />)
  const section = screen.getByRole('region', { name: 'NHL goal videos' })
  fireEvent.click(within(section).getByRole('button', { name: /Watch goal: Frank Nazar · P3 17:21/ }))
  const current = () => within(section).getAllByRole('button').filter(b => b.getAttribute('aria-current') === 'true')
  expect(current().map(b => b.getAttribute('aria-label'))).toEqual([expect.stringContaining('17:21')])
  act(() => endPlayback())
  expect(current().map(b => b.getAttribute('aria-label'))).toEqual([expect.stringContaining('06:12')])
})
