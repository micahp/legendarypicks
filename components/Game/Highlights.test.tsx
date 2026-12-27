import { fireEvent, render, screen } from '@testing-library/react'
import Highlights from './Highlights'
import { USPlayByPlay } from './PlayByPlay'

const clip = { id: 'a', title: 'Interception', url: 'https://www.nfl.com/videos/a', playId: '101' }
const play = { playId: '101', text: 'Interception', clock: '0:14', scoreAway: 22, scoreHome: 21, scoringPlay: false }

it('links a non-scoring play only by ID and hides a corrected play', () => {
  const data = { available: true, periods: [{ label: 'Q4', plays: [
    play, { ...play, playId: '102' }, { ...play, playId: '103', text: 'Interception - No Play' },
  ] }] }
  render(<USPlayByPlay data={data} clips={[clip, { ...clip, id: 'b', playId: '103' }]} />)
  fireEvent.click(screen.getByText('Video (1)'))
  expect(screen.getAllByRole('link')).toHaveLength(1)
  expect(screen.getByRole('link').getAttribute('href')).toBe(clip.url)
  fireEvent.click(screen.getByText('All (3)'))
  expect(screen.getAllByRole('link')).toHaveLength(1)
})

it('distinguishes missing and empty snapshots and keeps game-only clips', () => {
  const feed = { gameId: '1', clips: [], checkedAt: null }
  const { rerender } = render(<Highlights feed={feed} />)
  expect(screen.getByText(/unavailable/)).toBeTruthy()
  const checked = { ...feed, checkedAt: '2026-12-20T21:30:00Z' }
  rerender(<Highlights feed={checked} />)
  expect(screen.getByText(/No clips/)).toBeTruthy()
  rerender(<Highlights feed={{ ...checked, clips: [{ ...clip, playId: null }] }} />)
  expect(screen.getByRole('link').getAttribute('target')).toBe('_blank')
})
