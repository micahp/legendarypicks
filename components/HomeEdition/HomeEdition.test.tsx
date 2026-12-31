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

  it('opens with live scores, props and For You before Upcoming without a second scoreboard', async () => {
    const { container } = await act(async () => render(<Home />))
    const strip = await screen.findByLabelText('Live games')
    const hero = screen.getByLabelText('Featured games')
    const flow = [strip, hero, screen.getByLabelText('For You'), container.querySelector('#phase-upcoming')!]
    flow.slice(1).forEach((el, i) => expect(flow[i].compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy())
    expect(strip.querySelectorAll('a')).toHaveLength(edition.scoreboard.filter(g => g.state === 'in').length)
    expect(container.querySelector('#phase-live')).toBeNull()
    expect(within(hero).getByText('Explore prop history')).toBeTruthy()
  })

  it.each(['in', 'pre', 'post'])('places playable clips below props and gates Watch all with last game %s', async state => {
    const game = { ...edition.scoreboard[0], league: 'nhl', game_id: 'G1', state: state === 'pre' ? 'post' : state }
    const scoreboard = state === 'pre' ? [game, { ...edition.scoreboard[2], state }] : [game]
    const clip = { league: game.league, game_id: game.game_id, provider: 'nhl', clip_id: 'goal',
      headline: 'Johnson scores', kind: 'play', playback: { kind: 'brightcove', id: 'goal' } }
    const data = { day: edition.day, generated_at: edition.generated_at, scoreboard, clips: [clip], failed: [] }
    global.fetch = jest.fn((url: string) => url === '/api/home/live'
      ? Promise.resolve({ ok: true, json: async () => data }) : respond(url)) as any
    const { container } = await act(async () => render(<Home />))
    const play = await screen.findByLabelText('Play: Johnson scores')
    expect(screen.getByLabelText('Featured games').compareDocumentPosition(play) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    if (state === 'in') {
      expect(screen.getByLabelText('For You').contains(play)).toBe(true)
      expect(screen.getByLabelText('Live games').contains(play)).toBe(false)
    } else {
      expect(screen.queryByLabelText('Live games')).toBeNull()
      expect(play.closest('section')?.getAttribute('aria-labelledby')).toBe('phase-past')
    }
    const watch = screen.queryByRole('button', { name: /Watch all/ })
    if (state === 'post') expect(watch?.closest('section')?.getAttribute('aria-labelledby')).toBe('phase-past')
    else expect(watch).toBeNull()
  })

  it('renders one tree: device picks are read once and no player loads before Play', async () => {
    await act(async () => { render(<React.StrictMode><Home /></React.StrictMode>) })
    await screen.findAllByRole('table')
    const calls = (global.fetch as jest.Mock).mock.calls.map((c) => String(c[0]))
    expect(calls.filter((u) => u.startsWith('/api/sports/picks/me'))).toHaveLength(1)
    expect(calls.filter((u) => u === '/api/home/edition')).toHaveLength(1)
    expect(calls.filter((u) => u === '/api/home/live')).toHaveLength(1)
    expect(calls.filter((u) => u === '/api/news/top')).toHaveLength(1)
    expect(calls.filter((u) => u === '/api/collectibles/me')).toHaveLength(1)
    expect(document.querySelector('script[src*="platform.twitter.com"], script[src*="brightcove"], iframe, video')).toBeNull()
  })

  it('never shows a canceled game as Final or with a score', async () => {
    const canceled = { ...edition.scoreboard[0], state: 'post', status: 'STATUS_CANCELED', status_detail: 'Canceled' }
    ;(global as any).fetch = jest.fn((url: string) => url === '/api/home/edition'
      ? Promise.resolve({ ok: true, json: () => Promise.resolve({ ...edition, scoreboard: [canceled, ...edition.scoreboard.slice(1)] }) })
      : respond(url))
    await act(async () => { render(<Home />) })
    const strip = (await screen.findByText("Today's games")).closest('section')!
    expect(within(strip).getAllByText('Canceled').length).toBeGreaterThan(0)
    expect(within(strip.querySelector(`a[href="${canceled.link}"]`) as HTMLElement).queryByText('Final')).toBeNull()
  })

  it('shows a finished NFL game\'s touchdown with the play\'s own score and the extra point apart', async () => {
    // CLE at BAL, 2026-12-27 (event 401873149): Q4 1:37 fumble-return touchdown, 13-20 to 19-20.
    const game = { ...edition.scoreboard[0], league: 'nfl', game_id: '401873149', state: 'post', status: 'STATUS_FINAL',
      status_detail: 'Final', away: { ...edition.scoreboard[0].away, abbrev: 'CLE', score: '20' },
      home: { ...edition.scoreboard[0].home, abbrev: 'BAL', score: '23' } }
    const clip = { league: 'nfl', game_id: '401873149', provider: 'nfl', clip_id: 'ward', kind: 'play',
      headline: 'Ward returns a fumble for a touchdown', source_url: 'https://www.nfl.com/videos/ward',
      playback: { kind: 'link' }, play_id: '4018731494055',
      play_score: { period: 4, clock: '1:37', away: 19, home: 20, before: { away: 13, home: 20 }, touchdown: true,
        turnover: true, conversion: { points: 1, team: 'away', away: 20, home: 20 } } }
    const data = { day: edition.day, generated_at: edition.generated_at, scoreboard: [game], clips: [clip], failed: [] }
    global.fetch = jest.fn((url: string) => url === '/api/home/live'
      ? Promise.resolve({ ok: true, json: async () => data }) : respond(url)) as any
    await act(async () => { render(<Home />) })
    const line = await screen.findByText('At the play: Q4 1:37 · CLE 19–20 BAL · extra point good, 20–20')
    expect(line.closest('section')?.getAttribute('aria-labelledby')).toBe('phase-past')
    expect(screen.queryByText(/Changed the game/)).toBeNull()
  })

  it('shows a corrected result: a win re-graded as a loss when the fan comes back to the tab', async () => {
    const g = { ...edition.scoreboard[0], state: 'post', status: 'STATUS_FINAL', status_detail: 'Final',
      away: { ...edition.scoreboard[0].away, score: '20' }, home: { ...edition.scoreboard[0].home, score: '23' } }
    const key = `${g.league}:${g.game_id}`
    let result = 'win'
    ;(global as any).fetch = jest.fn((url: string) => {
      if (url === '/api/home/edition') return Promise.resolve({ ok: true, json: () => Promise.resolve({ ...edition, scoreboard: [g] }) })
      if (url.startsWith('/api/sports/picks/me')) return Promise.resolve({ ok: true, json: () => Promise.resolve({ picks: [
        { league: g.league, matchKey: key, side: 'A', result, settledAt: Date.now() - 3600 * 1000 }] }) })
      return respond(url)
    })
    await act(async () => { render(<Home />) })
    await waitFor(() => expect(screen.getAllByText(`Your pick · ${g.away.abbrev} · win`).length).toBeGreaterThan(0))
    result = 'loss'
    await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
    await waitFor(() => expect(screen.getAllByText(`Your pick · ${g.away.abbrev} · loss`).length).toBeGreaterThan(0))
    expect(screen.queryByText(`Your pick · ${g.away.abbrev} · win`)).toBeNull()
  })

  it('says the edition could not load instead of drawing numbers', async () => {
    (global as any).fetch = jest.fn(() => Promise.reject(new Error('down')))
    await act(async () => { render(<Home />) })
    await waitFor(() => expect(screen.getByText(/could not be loaded/)).toBeTruthy())
  })
})

it('leads with the playable condensed basketball reel, followed by plays and publisher links', () => {
  const { finalClips } = require('./GameFeed')
  const play = { league: 'nba', kind: 'play', playback: { kind: 'brightcove' } }
  const reel = { ...play, kind: 'compilation', duration: 92 }
  const long = { ...reel, duration: 360 }
  const link = { ...reel, playback: { kind: 'link' } }
  expect(finalClips([link, play, long, reel])).toEqual([reel, long, play, link])
  expect(finalClips([play])).toEqual([play])
  expect(finalClips([])).toEqual([])
})
