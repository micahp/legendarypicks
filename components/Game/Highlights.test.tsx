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

it('loads only the selected official post, with a usable fallback and no cross-game leak', () => {
  const feed = { gameId: '401873154', clips: [], checkedAt: null }
  const { rerender } = render(<Highlights feed={feed} />)
  expect(screen.getAllByRole('button')).toHaveLength(8)
  const scripts = () => document.querySelectorAll('script[src="https://platform.twitter.com/widgets.js"]')
  expect(scripts()).toHaveLength(0)
  fireEvent.click(screen.getByRole('button', { name: /Abdullah/ }))
  expect(screen.getByRole('link').getAttribute('href')).toBe('https://x.com/NFL/status/2137398701606006959')
  expect(document.querySelector('blockquote.twitter-tweet')?.getAttribute('data-dnt')).toBe('true')
  fireEvent.click(screen.getByRole('button', { name: /Tuten/ }))
  expect(scripts()).toHaveLength(1)
  expect(screen.getByRole('link').getAttribute('href')).toBe('https://x.com/Jaguars/status/2137361786441552229')
  rerender(<Highlights feed={{ ...feed, gameId: '401873155' }} />)
  expect(screen.queryByRole('link')).toBeNull()
  scripts()[0].remove()
})
