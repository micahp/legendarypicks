import React from 'react'
import { render, screen } from '@testing-library/react'
import GameStory from './GameStory'

const originalFetch = global.fetch
afterEach(() => { global.fetch = originalFetch })

it('shows the audited final directly, with the preview folded underneath', async () => {
  const json = async () => ({
    phase: 'recap', generator: 'postgame-v0.3', story: 'Houston won 34-31.',
    pregame: { story: 'Pregame evidence.' },
  })
  global.fetch = jest.fn().mockResolvedValue({ json })
  const { unmount } = render(<GameStory league="nfl" gameId="1" phase="post" />)
  expect((await screen.findByText('Houston won 34-31.')).closest('details')).toBeNull()
  expect(screen.getByText('Pregame evidence.').closest('details')?.open).toBe(false)
  unmount()
  render(<GameStory league="nfl" gameId="1" phase="post" />)
  expect(global.fetch).toHaveBeenCalledTimes(2)
})

it('keeps other leagues’ archived final text collapsed', async () => {
  global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ phase: 'recap', story: 'Earlier recap.' }) })
  render(<GameStory league="nhl" gameId="2" phase="post" />)
  expect((await screen.findByText('Earlier recap.')).closest('details')?.open).toBe(false)
})
