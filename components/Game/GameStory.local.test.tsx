import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import GameStory, { NhlPostgameSummary } from './GameStory'
import type { GameDetail } from './types'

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

it('shows a published NHL recap inline', async () => {
  global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ phase: 'recap', story: 'Chicago won 3–1.' }) })
  render(<GameStory league="nhl" gameId="2" phase="post" />)
  expect((await screen.findByText('Chicago won 3–1.')).closest('details')).toBeNull()
})

it('omits unclassified cached text after a final', async () => {
  global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ cached: true, story: 'Cached write-up.' }) })
  const { container } = render(<GameStory league="nhl" gameId="3" phase="post" />)
  await waitFor(() => expect(container.firstChild).toBeNull())
  expect(screen.queryByText('Cached write-up.')).toBeNull()
})

it('shows old cached final text inline as an archive in development', async () => {
  const env = jest.replaceProperty(process, 'env', { ...process.env, NODE_ENV: 'development' })
  try {
    global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ cached: true, story: 'Old Minnesota write-up.' }) })
    render(<GameStory league="nhl" gameId="4" phase="post" archiveOnly />)
    expect((await screen.findByText('Old Minnesota write-up.')).closest('[aria-label="Archived write-up"]')).toBeTruthy()
    expect(screen.getByText('Old Minnesota write-up.').closest('details')).toBeNull()
  } finally {
    env.restore()
  }
})

it('shows an inline NHL overtime recap from the final score and scoring plays', () => {
  const detail: GameDetail = {
    game_id: '401893012', league: 'NHL', team_stats: [], strength: {},
    state: 'post', status_detail: 'Final/OT', final_score: { home: 4, away: 3 },
    context: { home_team: 'MIN', away_team: 'VGK', venue_name: '', venue_city: '', attendance: 0, officials: [] },
    scoring_plays: [
      { period: 3, period_disp: '3rd', clock: '16:20', team_abbrev: 'VGK', home_score: 3, away_score: 3,
        play_type: 'Goal', play_text: 'Braeden Bowman Goal (7) Backhand' },
      { period: 4, period_disp: 'OT', clock: '0:32', team_abbrev: 'MIN', home_score: 4, away_score: 3,
        play_type: 'Goal', play_text: 'Matt Boldy Goal (19) Snap Shot' },
    ],
  }
  const { rerender } = render(<NhlPostgameSummary detail={detail} homeName="Minnesota Wild" awayName="Vegas Golden Knights" />)
  expect(screen.getByText(/Matt Boldy scored 0:32 into overtime.*Braeden Bowman tied it 3–3/).closest('details')).toBeNull()

  rerender(<NhlPostgameSummary detail={{ ...detail, scoring_plays: detail.scoring_plays.slice(0, 1) }}
    homeName="Minnesota Wild" awayName="Vegas Golden Knights" />)
  expect(screen.getByText('Minnesota Wild beat Vegas Golden Knights 4–3 in overtime.')).toBeTruthy()
  expect(screen.queryByText(/Matt Boldy/)).toBeNull()
})
