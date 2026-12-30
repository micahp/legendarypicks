import React from 'react'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import edition from './fixture.json'
import logoIndex from '../../mobile/assets/team-logos/index.json'

// Fixture: the real edition the branch built on 2026-12-25 from production data, trimmed.
jest.mock('next/head', () => ({ __esModule: true, default: () => null }))

import Home from '../../pages/index'

function respond(url: string) {
  if (url === '/api/home/edition') return Promise.resolve({ ok: true, json: () => Promise.resolve(edition) })
  if (url === '/team-logos/index.json') return Promise.resolve({ ok: true, json: () => Promise.resolve(logoIndex) })
  if (url.startsWith('/api/sports/picks/me')) return Promise.resolve({ ok: true, json: () => Promise.resolve({ picks: [] }) })
  return Promise.resolve({ ok: false, json: () => Promise.resolve({}) })
}

beforeEach(() => { (global as any).fetch = jest.fn((url: string) => respond(url)) })

describe('homepage edition', () => {
  // The fixture's day: its games have not all been played yet.
  beforeEach(() => { jest.spyOn(Date, 'now').mockReturnValue(Date.parse(edition.generated_at)) })
  afterEach(() => { jest.restoreAllMocks() })
  it('leads with the story lead and its free research card', async () => {
    await act(async () => { render(<Home />) })
    await waitFor(() => expect(screen.getAllByText(edition.lead!.headline).length).toBeGreaterThan(0))
    expect(screen.getAllByText('Explore prop history').length).toBeGreaterThan(0)
    expect(screen.getAllByText('100%').length).toBeGreaterThan(0)
  })

  it('shows every board line but unlocks the windows only on free rows', async () => {
    await act(async () => { render(<Home />) })
    const table = (await screen.findAllByRole('table'))[0]
    // Player rows only: the default view adds one heading row per game.
    const rows = within(table).getAllByRole('row').slice(1).filter((r) => within(r).queryAllByRole('cell').length)
    const free = rows.filter((r) => within(r).queryByText('Free'))
    const locked = rows.filter((r) => !within(r).queryByText('Free'))
    expect(free.length).toBe(edition.research.rows.filter((r) => r.free).length)
    for (const r of locked) expect(within(r).getAllByLabelText('Pro').length).toBe(3)
    expect(screen.getAllByText('Explore Legendary Pro →')[0].closest('a')!.getAttribute('href')).toBe('/pro')
  })

  it('hides Trending research until research has been opened', async () => {
    await act(async () => { render(<Home />) })
    await screen.findAllByRole('table')
    expect(screen.queryByText('Trending research')).toBeNull()
  })

  it('shows team logos on the lead, the scoreboard and the chips, never the abbreviation as a picture', async () => {
    const { container } = await act(async () => render(<Home />))
    await waitFor(() => expect(container.querySelector('article img.lp-team-logo')).toBeTruthy())
    const lead = screen.getByLabelText('Featured games').querySelector('article')!
    const leadTeam = edition.lead!.featured.team
    expect(lead.querySelector('img.lp-team-logo')!.getAttribute('src')).toMatch(/^\/team-logos\/nfl\/\d+\.webp$/)
    expect(within(lead as HTMLElement).queryByText(leadTeam)).toBeNull()
    for (const g of edition.scoreboard.slice(0, 3)) {
      for (const t of [g.away, g.home]) {
        const cell = screen.getAllByText(t.abbrev)[0].parentElement!
        expect(cell.querySelector('img.lp-team-logo')).toBeTruthy()
      }
    }
  })

  it('runs the live strip, the prop carousel, then Upcoming, in page and keyboard order (December 30 order)', async () => {
    const { container } = await act(async () => render(<Home />))
    await screen.findByRole('heading', { name: 'Upcoming' })
    // Live games are the strip at the top, not a section below the props.
    expect(screen.queryByRole('heading', { name: 'Live' })).toBeNull()
    const headings = Array.from(container.querySelectorAll('h2[id^="phase-"]')).map((h) => h.id)
    expect(headings).toEqual(['phase-upcoming'])
    const strip = screen.getByLabelText("Today's games")
    expect(strip.querySelectorAll('a').length).toBe(edition.scoreboard.filter((g) => g.state === 'in').length)
    const hero = screen.getByLabelText('Featured games')
    expect(strip.compareDocumentPosition(hero) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(hero.compareDocumentPosition(container.querySelector('#phase-upcoming')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(within(hero).getByText('Explore prop history')).toBeTruthy()
  })

  it.each(['in', 'pre', 'post'])("puts a live play in For You and a final's play in Completed Games, gating Watch all with last game %s", async state => {
    const game = { ...edition.scoreboard[0], league: 'nhl', game_id: 'G1', state: state === 'pre' ? 'post' : state }
    const scoreboard = state === 'pre' ? [game, { ...edition.scoreboard[1], state }] : [game]
    const clip = { league: game.league, game_id: game.game_id, provider: 'nhl', clip_id: 'goal',
      headline: 'Johnson scores', kind: 'play', playback: { kind: 'brightcove', id: 'goal' } }
    const data = { day: edition.day, generated_at: edition.generated_at, scoreboard, clips: [clip], failed: [] }
    global.fetch = jest.fn((url: string) => url === '/api/home/live'
      ? Promise.resolve({ ok: true, json: async () => data }) : respond(url)) as any
    await act(async () => render(<Home />))
    const play = (await screen.findAllByLabelText('Play: Johnson scores'))[0]
    expect(screen.getByLabelText('Featured games').compareDocumentPosition(play) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    if (state === 'in') expect(play.closest('section')?.getAttribute('aria-label')).toBe('For You')
    else expect(play.closest('section[aria-labelledby="phase-past"]')).toBeTruthy()
    const watch = screen.queryByRole('button', { name: /Watch all/ })
    if (state === 'post') expect(watch?.closest('section')?.getAttribute('aria-labelledby')).toBe('day-recap')
    else expect(watch).toBeNull()
  })

  it('renders one tree: device picks are read once and no player loads before Play', async () => {
    await act(async () => { render(<Home />) })
    await screen.findAllByRole('table')
    const calls = (global.fetch as jest.Mock).mock.calls.map((c) => String(c[0]))
    expect(calls.filter((u) => u.startsWith('/api/sports/picks/me'))).toHaveLength(1)
    expect(calls.filter((u) => u === '/api/home/edition')).toHaveLength(1)
    expect(calls.filter((u) => u === '/api/home/live')).toHaveLength(1)
    expect(calls.filter((u) => u.startsWith('/api/news/editorial'))).toHaveLength(1)
    expect(document.querySelector('script[src*="platform.twitter.com"], script[src*="brightcove"], iframe, video')).toBeNull()
  })

  it('never shows a canceled game as Final or with a score', async () => {
    const canceled = { ...edition.scoreboard[0], state: 'post', status: 'STATUS_CANCELED', status_detail: 'Canceled' }
    ;(global as any).fetch = jest.fn((url: string) => url === '/api/home/edition'
      ? Promise.resolve({ ok: true, json: () => Promise.resolve({ ...edition, scoreboard: [canceled, ...edition.scoreboard.slice(1)] }) })
      : respond(url))
    await act(async () => { render(<Home />) })
    // A called-off game is never in the live strip; the schedule (Today's games) names its status.
    const schedule = (await screen.findByRole('heading', { name: "Today's games" })).closest('section') as HTMLElement
    expect(within(schedule).getAllByText('Canceled').length).toBeGreaterThan(0)
    expect(within(schedule.querySelector(`a[href="${canceled.link}"]`) as HTMLElement).queryByText('Final')).toBeNull()
    expect(screen.getByLabelText("Today's games").querySelector(`a[href="${canceled.link}"]`)).toBeNull()
  })

  it('says the edition could not load instead of drawing numbers', async () => {
    (global as any).fetch = jest.fn(() => Promise.reject(new Error('down')))
    await act(async () => { render(<Home />) })
    await waitFor(() => expect(screen.getByText(/could not be loaded/)).toBeTruthy())
  })
})
