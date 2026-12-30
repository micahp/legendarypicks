import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import FeaturedGames from './FeaturedGames'
import type { Edition } from './types'
import fixture from './fixture.json'
import { setLogoIndex } from '../../lib/teamLogos'

jest.mock('next/link', () => ({ __esModule: true, default: 'a' }))

const edition = fixture as unknown as Edition
const first = edition.lead!
const second = edition.discoveries[0]
beforeEach(() => setLogoIndex({ aliases: {}, lowContrast: {} }))
afterEach(() => setLogoIndex(null))

it('keeps the chart, headline, history and share target on the selected matchup', () => {
  const share = jest.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'share', { configurable: true, value: share })
  render(<FeaturedGames edition={{ ...edition, discoveries: [first, second] }} />)
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(first.headline)
  fireEvent.click(screen.getByLabelText('Next game'))
  expect(screen.getByText(second.headline).closest('a')?.getAttribute('href')).toBe(second.links.share)
  expect(screen.getByRole('heading', { level: 3 }).textContent).toBe(second.featured.player)
  expect(screen.getByText(/Explore prop history/).getAttribute('href')).toBe(second.links.history)
  fireEvent.click(screen.getByLabelText('Share'))
  expect(share).toHaveBeenCalledWith({ title: second.headline, url: window.location.origin + second.links.share })
  fireEvent.click(screen.getByLabelText('Next game'))
  expect(screen.getByText(first.headline)).toBeTruthy()
  const area = screen.getByLabelText('Featured games')
  fireEvent.touchStart(area, { touches: [{ clientX: 250, clientY: 100 }] })
  fireEvent.touchEnd(area, { changedTouches: [{ clientX: 50, clientY: 120 }] })
  expect(screen.getByText(second.headline)).toBeTruthy()
  fireEvent.click(screen.getByLabelText('Show ' + first.header))
  expect(screen.getByText(first.headline)).toBeTruthy()
})

it('hides controls for a single game and never substitutes another line or matchup', () => {
  const chart = edition.free_research[0]
  const single = { lead: first, discoveries: [], free_research: [
    { ...chart, line: chart.line + 1 }, { ...chart, game_id: 'other' },
  ] }
  const view = render(<FeaturedGames edition={single} />)
  expect(screen.queryByLabelText('Next game')).toBeNull()
  expect(screen.queryByText(/Explore prop history/)).toBeNull()
  view.rerender(<FeaturedGames edition={{ lead: null, discoveries: [], free_research: [] }} />)
  expect(view.container.innerHTML).toBe('')
})

it('labels a started game as its pregame story and never offers its line as today\u2019s', () => {
  const chart = edition.free_research.find(c => c.game_id === first.game_id && c.player_id === first.featured.player_id)!
  const started = { lead: { ...first, frozen: true, state: 'in' }, discoveries: [], free_research: [{ ...chart, frozen: true }] }
  const view = render(<FeaturedGames edition={started} />)
  expect(screen.getByText(/PREGAME STORY · GAME UNDER WAY/)).toBeTruthy()
  expect(view.container.textContent).not.toMatch(/LIVE · BEFORE THE GAME/)
  expect(screen.getByText(/against the pregame line of/)).toBeTruthy()
  expect(view.container.textContent).not.toMatch(/against today/)
  // Before the start the same card still reads against today's line.
  view.rerender(<FeaturedGames edition={{ lead: first, discoveries: [], free_research: [chart] }} />)
  expect(screen.getByText(/against today/)).toBeTruthy()
})
