import { teamRecord } from './teamRecord'

// The strength rows /api/ncaaf/game/401874425/detail returned on Dec 29 2026
// (Oklahoma State at Clemson): the publisher's bare `wins` stat with no losses.
const CLEMSON_AS_SERVED = {
  abbrev: 'CLEM', name: 'Clemson Tigers', wins: 1, losses: null,
  win_pct: 1.0, differential: -59.0, streak: 'W2', last10: null, games_played: null,
}

describe('teamRecord', () => {
  it('shows nothing when the loss count is missing, never "1-null"', () => {
    expect(teamRecord(CLEMSON_AS_SERVED)).toBe('')
  })

  it('shows the published record once both halves are present', () => {
    // Clemson's overall record in our NCAAF conference standings: 8-4.
    expect(teamRecord({ ...CLEMSON_AS_SERVED, wins: 8, losses: 4 })).toBe('8-4')
  })

  it('keeps a winless or lossless record as a real 0', () => {
    expect(teamRecord({ wins: 0, losses: 12 })).toBe('0-12')
    expect(teamRecord({ wins: 12, losses: 0 })).toBe('12-0')
  })

  it('shows nothing when there is no row', () => {
    expect(teamRecord(undefined)).toBe('')
    expect(teamRecord(null)).toBe('')
  })
})
