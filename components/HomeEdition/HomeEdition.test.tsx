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
  it('leads with the story lead and its free research card', async () => {
    await act(async () => { render(<Home />) })
    await waitFor(() => expect(screen.getAllByText(edition.lead!.headline).length).toBeGreaterThan(0))
    expect(screen.getAllByText('Explore prop history').length).toBeGreaterThan(0)
    expect(screen.getAllByText('100%').length).toBeGreaterThan(0)
  })

  it('shows every board line but unlocks the windows only on free rows', async () => {
    await act(async () => { render(<Home />) })
    const table = (await screen.findAllByRole('table'))[0]
    const rows = within(table).getAllByRole('row').slice(1)
    const free = rows.filter((r) => within(r).queryByText('Free'))
    const locked = rows.filter((r) => !within(r).queryByText('Free'))
    expect(free.length).toBe(edition.research.rows.filter((r) => r.free).length)
    for (const r of locked) expect(within(r).getAllByLabelText('Pro').length).toBe(4) // EV, L5, L10, L20
    expect(screen.getAllByText('Explore Legendary Pro →')[0].closest('a')!.getAttribute('href')).toBe('/pro')
  })

  it('shows sportsbook odds and EV, and sorts the board on the server by a clicked column', async () => {
    const base = edition.research.rows[0]
    const priced = {
      ...base, free: true, windows: [{ games: 20, cleared: 8, pushes: 0, pct: 40 }],
      odds: { over: { price: -111, book: 'BetMGM' }, under: { price: -105, book: 'Caesars' }, books: 7 },
      ev: { side: 'under', value: 0.1714, pct: 17.1, games: 20, price: -105, book: 'Caesars' },
    }
    const calls: string[] = []
    ;(global as any).fetch = jest.fn((url: string) => {
      calls.push(url)
      if (url.startsWith('/api/home/research')) return Promise.resolve({ ok: true, json: () => Promise.resolve({ total: 1, rows: [priced] }) })
      return respond(url)
    })
    await act(async () => { render(<Home />) })
    const table = (await screen.findAllByRole('table'))[0]
    await act(async () => { within(table).getByRole('button', { name: /EV/ }).click() })
    await waitFor(() => expect(calls.some((u) => u.includes('sort=ev&dir=desc'))).toBe(true))
    await waitFor(() => expect(within(table).getByText('Under +17.1%')).toBeTruthy())
    expect(within(table).getByText('\u2212111')).toBeTruthy()
    expect(within(table).getByText('MGM · CZR')).toBeTruthy()
    await act(async () => { within(table).getByRole('button', { name: /EV/ }).click() })
    await waitFor(() => expect(calls.some((u) => u.includes('sort=ev&dir=asc'))).toBe(true))
  })

  it('hides Trending research until research has been opened', async () => {
    await act(async () => { render(<Home />) })
    await screen.findAllByRole('table')
    expect(screen.queryByText('Trending research')).toBeNull()
  })

  it('shows team logos on the lead, the scoreboard and the chips, never the abbreviation as a picture', async () => {
    const { container } = await act(async () => render(<Home />))
    await waitFor(() => expect(container.querySelector('article img.lp-team-logo')).toBeTruthy())
    const lead = container.querySelector('article')!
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

  it('says the edition could not load instead of drawing numbers', async () => {
    (global as any).fetch = jest.fn(() => Promise.reject(new Error('down')))
    await act(async () => { render(<Home />) })
    await waitFor(() => expect(screen.getByText(/could not be loaded/)).toBeTruthy())
  })
})
