import React from 'react'
import { act, render, screen } from '@testing-library/react'
import Community from './Community'

// Counts shaped like GET /api/sports/crowd and GET /api/sports/live-picks/crowd. The next-goal numbers
// are the ones backend/test_collectibles_api.py builds from the real VGK at MIN game: two picks graded
// against Rieger Lorenz's goal, one naming him, and one pick still open.
const NO_WINNER = { countA: 0, countB: 0, countDraw: 0, total: 0 }
const NEXT_GOAL = { goals: [{ playId: 'p1', at: 1798488982000, scorer: 'Rieger Lorenz', picked: 1, total: 2 }],
  open: [{ athleteId: '5545', name: 'Kirill Kaprizov', count: 1 }], openTotal: 1 }
const EMPTY_GOAL = { goals: [], open: [], openTotal: 0 }

function serve(winner: unknown, goal: unknown) {
  ;(global as any).fetch = jest.fn((url: string) => {
    const data = url.startsWith('/api/sports/crowd') ? winner : url.startsWith('/api/sports/live-picks/crowd') ? goal : null
    return data === 'fail' || data === null ? Promise.resolve({ ok: false, json: () => Promise.resolve({}) }) : Promise.resolve({ ok: true, json: () => Promise.resolve(data) })
  })
}

describe('game Community tab', () => {
  it('shows next-goal picks for an NHL game with no winner picks, with the card’s numbers', async () => {
    serve(NO_WINNER, NEXT_GOAL)
    await act(async () => { render(<Community league="nhl" gameId="401893012" away="VGK" home="MIN" />) })
    expect(await screen.findByText(/1 of 2 fans picked Rieger Lorenz to score that goal/)).toBeTruthy()
    expect(screen.getByText(/1 open pick: Kirill Kaprizov \(1\)/)).toBeTruthy()
    expect(screen.getByText('No winner picks for this game.')).toBeTruthy()
    expect(screen.queryByText('No picks recorded for this game.')).toBeNull()
  })

  it('says no picks only when neither kind has any', async () => {
    serve(NO_WINNER, EMPTY_GOAL)
    await act(async () => { render(<Community league="nhl" gameId="401893012" away="VGK" home="MIN" />) })
    expect(await screen.findByText('No picks recorded for this game.')).toBeTruthy()
  })

  it('keeps a failed next-goal read apart from an empty one', async () => {
    serve(NO_WINNER, 'fail')
    await act(async () => { render(<Community league="nhl" gameId="401893012" away="VGK" home="MIN" />) })
    expect(await screen.findByText('Next-goal picks unavailable.')).toBeTruthy()
  })

  it('asks only for winner picks outside the NHL', async () => {
    serve(NO_WINNER, NEXT_GOAL)
    await act(async () => { render(<Community league="nba" gameId="1" away="BOS" home="NY" />) })
    expect(await screen.findByText('No picks recorded for this game.')).toBeTruthy()
    expect((global as any).fetch.mock.calls.map((c: string[]) => c[0]).some((u: string) => u.includes('live-picks'))).toBe(false)
  })
})
