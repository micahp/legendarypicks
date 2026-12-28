import React from 'react'
import { render, screen } from '@testing-library/react'
import GameStory from './GameStory'

it('shows one preview and uses scoreboard context only if the story is absent', async () => {
  global.fetch = jest.fn()
    .mockResolvedValueOnce({ json: async () => ({ phase: 'preview', story: 'Detroit hosts New York.' }) })
    .mockResolvedValueOnce({ json: async () => ({ story: null }) })
  const preview = <GameStory league="nfl" gameId="401873155" phase="pre" fallback={['New York enters at 8-5-1.']} />
  const first = render(preview)
  expect(await screen.findByText('Detroit hosts New York.')).toBeTruthy()
  expect(screen.queryByText('New York enters at 8-5-1.')).toBeNull()
  first.unmount()
  render(preview)
  expect(await screen.findByText('New York enters at 8-5-1.')).toBeTruthy()
})
