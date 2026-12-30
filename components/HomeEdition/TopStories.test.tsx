import React from 'react'
import { act, render, screen } from '@testing-library/react'
import TopStories from './TopStories'

const story = {
  id: 1, league: 'nba', kind: 'Trade', headline: 'City A trades Pat Vale to City B', summary: '', url: 'https://a.test/1',
  source: 'Outlet One', published: '2026-12-29T18:00:00Z', updated: '2026-12-29T19:00:00Z',
  image_url: null, image_source: null, source_count: 5,
  sources: [{ source: 'Outlet Two', url: 'https://b.test/1', headline: 'Vale moves' }], game: null,
}
const serve = (value: () => Promise<any>) => {
  (global as any).fetch = jest.fn((url: string) => (url === '/api/news/top' ? value() : Promise.resolve({ ok: false })))
}

it('shows the served stories with their outlets and game', async () => {
  const game = { league: 'ncaaf', game_id: '9', title: 'Semifinal', away: 'Aways', home: 'Homes', start_time: '2026-12-31T00:30:00Z' }
  serve(() => Promise.resolve({ ok: true, json: () => Promise.resolve({ stories: [story, { ...story, id: 2, league: 'ncaaf', game }] }) }))
  await act(async () => { render(<TopStories />) })
  expect(screen.getAllByText(story.headline)[0].getAttribute('href')).toBe(story.url)
  expect(screen.getAllByText(/Outlet One · 5 outlets/).length).toBe(2)
  expect(screen.getByText(/Aways at Homes/).closest('a')!.getAttribute('href')).toBe('/game/ncaaf/9')
})

it.each([
  ['no story clears the bar', () => Promise.resolve({ ok: true, json: () => Promise.resolve({ stories: [] }) })],
  ['the request fails', () => Promise.reject(new Error('down'))],
])('shows no section when %s', async (_name, value) => {
  serve(value)
  const { container } = render(<TopStories />)
  await act(async () => {})
  expect(container.innerHTML).toBe('')
})

it('excludes related coverage beyond the displayed outlet links', () => {
  const { otherNews } = require('./TopStories')
  const other = { url: 'https://d.test', headline: 'Other development' }
  expect(otherNews([story, story.sources[0], { url: 'https://c.test', headline: 'More on the move' }, other, other],
    [{ ...story, related_headlines: ['More on the move'] }])).toEqual([other])
})
