import { fireEvent, render, screen } from '@testing-library/react'
import GameRecap, { Recap } from './GameRecap'

const recap: Recap = { headline: 'Jaguars beat Cowboys, 30-24', image: null, winner: { team: 'JAX', color: '#007487' }, play: null }
const settled = { market: 'receiving_yards', side: 'over', line: 37.5, result: { actual: 41, hit: true, settled_at: '', cashed: 'over' } }
const props = { players: [{ player_id: 7, name: 'Jakobi Meyers', team: 'JAX', props: [settled] }],
  leaders: [{ player_id: 9, name: 'Trevor Lawrence', team: 'JAX', market: 'passing_yards', line: 229.5, actual: 141, cashed: 'under', margin: 88.5 }],
  settledLines: 2, edgeLabel: false, loading: false }
const lead = { featured: { player_id: 7, player: 'Jakobi Meyers', team: 'JAX', market: 'receiving_yards', market_label: 'Receiving yards',
  line: 47.5, provider: 'PrizePicks', windows: [{ games: 5, cleared: 4, pct: 80 }] } }
const clip = { id: 'espn-1', title: 'Go-ahead TD', url: 'https://www.espn.com/video/clip/_/id/1', playId: null, duration: 71, source: 'ESPN' }
const serve = (body: unknown) => { global.fetch = jest.fn().mockResolvedValue({ json: async () => body }) as any }
const show = (extra = {}) => render(<GameRecap gameId="1" recap={recap} props={props} clips={[]} posts={[]} onAllClips={() => {}} {...extra} />)

it('grades the featured prop against its published line, not the line another book settled', async () => {
  serve({ lead })
  show()
  expect(await screen.findByText('Jakobi Meyers')).toBeTruthy()
  expect(screen.getByText('line 47.5')).toBeTruthy()
  expect(screen.getByText('-6.5')).toBeTruthy()
  expect(screen.getByText('under the line')).toBeTruthy()
  expect(screen.queryByText('line 37.5')).toBeNull()
})

it('shows the furthest settled line under its own name when the featured prop has no result', async () => {
  serve({ lead: { featured: { ...lead.featured, player_id: 8 } } })
  show()
  expect(await screen.findByText('Furthest from its line')).toBeTruthy()
  expect(screen.getByText('Trevor Lawrence')).toBeTruthy()
  expect(screen.queryByText('Featured prop')).toBeNull()
})

it('names the clip source, and offers the posts when no clip is available', async () => {
  serve({ lead: null })
  const all = jest.fn()
  const { rerender } = show({ clips: [clip] })
  const link = screen.getByRole('link', { name: /Go-ahead TD/ })
  expect(link.getAttribute('href')).toBe(clip.url)
  expect(link.textContent).toContain('ESPN')
  expect(link.textContent).toContain('1:11')
  rerender(<GameRecap gameId="1" recap={recap} props={props} clips={[]} posts={[{ id: 'x', label: 'Q4 score' }]} onAllClips={all} />)
  fireEvent.click(screen.getByRole('button', { name: /Q4 score/ }))
  expect(all).toHaveBeenCalled()
  await screen.findByText('Furthest from its line')
})

it('draws no photo without an approved image, and credits one that has it', async () => {
  serve({ lead: null })
  const { rerender } = show()
  expect(screen.queryByRole('img')).toBeNull()
  const image = { id: 'a', url: '/editorial/a.jpg', focal: { x: 50, y: 30 }, credit: 'Photographer, CC BY-SA 2.0',
    license: 'https://creativecommons.org/licenses/by-sa/2.0/', source: 'https://example.org/a', kind: 'photo',
    disclosure: 'File photo', test_only: true, alt: 'Trevor Lawrence' }
  rerender(<GameRecap gameId="1" recap={{ ...recap, image }} props={props} clips={[]} posts={[]} onAllClips={() => {}} />)
  expect(screen.getByRole('img', { name: 'Trevor Lawrence' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'license' }).getAttribute('href')).toBe(image.license)
  expect(screen.getByText(/Test only\. File photo\./)).toBeTruthy()
  await screen.findByText('Furthest from its line')
})

it('credits the desktop and phone photos separately, each at its own breakpoint', async () => {
  serve({ lead: null })
  const photo = (id: string, credit: string) => ({ id, url: `/api/editorial/recap-nfl-${id}.jpg`, focal: { x: 50, y: 30 },
    credit, license: 'https://creativecommons.org/licenses/by/2.0', license_name: 'CC BY 2.0', source: `https://commons.wikimedia.org/wiki/File:${id}.jpg`,
    kind: 'photo', disclosure: null, test_only: false, alt: 'Justice Hill', tier: 2, archive_caption: 'File photo · Nov 7, 2024' })
  const fallback = { kind: 'score' as const, league: 'nfl', winner: 'home' as const, stat: null,
    away: { abbrev: 'CLE', name: 'Browns', score: 20 }, home: { abbrev: 'BAL', name: 'Ravens', score: 23 } }
  show({ recap: { ...recap, image: photo('d1', 'Desktop Photographer'), image_mobile: photo('m1', 'Phone Photographer'), fallback } })
  expect(screen.getByTestId('credit-desktop').textContent).toContain('Desktop Photographer')
  expect(screen.getByTestId('credit-desktop').textContent).not.toContain('Phone Photographer')
  expect(screen.getByTestId('credit-phone').textContent).toContain('Phone Photographer')
  expect(screen.getByTestId('credit-phone').textContent).not.toContain('Desktop Photographer')
  show({ recap: { ...recap, image: photo('d2', 'Desktop Only'), image_mobile: null, fallback } })
  expect(screen.getAllByTestId('credit-phone').length).toBe(1)  // only the first render's phone credit
  await screen.findAllByText('Furthest from its line')
})
