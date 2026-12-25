import React from 'react'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import edition from './fixture.json'

// Fixture: the real edition the branch built on 2026-12-25 from production data, trimmed.
jest.mock('next/head', () => ({ __esModule: true, default: () => null }))

import Home from '../../pages/index'

function respond(url: string) {
  if (url === '/api/home/edition') return Promise.resolve({ ok: true, json: () => Promise.resolve(edition) })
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
    for (const r of locked) expect(within(r).getAllByLabelText('Pro').length).toBe(3)
    expect(screen.getAllByText('Explore Legendary Pro →')[0].closest('a')!.getAttribute('href')).toBe('/pro')
  })

  it('hides Trending research until research has been opened', async () => {
    await act(async () => { render(<Home />) })
    await screen.findAllByRole('table')
    expect(screen.queryByText('Trending research')).toBeNull()
  })

  it('says the edition could not load instead of drawing numbers', async () => {
    (global as any).fetch = jest.fn(() => Promise.reject(new Error('down')))
    await act(async () => { render(<Home />) })
    await waitFor(() => expect(screen.getByText(/could not be loaded/)).toBeTruthy())
  })
})
