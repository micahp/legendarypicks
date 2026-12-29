import React from 'react'
import { render, screen } from '@testing-library/react'
import GameInfo from './GameInfo'

// NCAAF 401874425, Oklahoma State at Clemson (Dec 29 2026). These are the
// strength rows the detail endpoint served while the page showed "1-null".
const ctx = {
  venue_name: '', venue_city: '', attendance: 0, officials: [],
  home_team: 'Clemson Tigers', away_team: 'Oklahoma State Cowboys',
}
const served = {
  home: { abbrev: 'CLEM', name: 'Clemson Tigers', wins: 1, losses: null, win_pct: 1, differential: '-59', streak: 'W2' },
  away: { abbrev: 'OKST', name: 'Oklahoma State Cowboys', wins: 1, losses: null, win_pct: 1, differential: '-20', streak: 'W2' },
}

describe('GameInfo season records', () => {
  it('never prints a missing loss count as null', () => {
    const { container } = render(<GameInfo ctx={ctx} homeStrength={served.home} awayStrength={served.away} />)
    expect(container.textContent).not.toMatch(/null/)
  })

  it('shows the published record for both teams', () => {
    render(<GameInfo ctx={ctx}
      homeStrength={{ ...served.home, wins: 8, losses: 4 }}
      awayStrength={{ ...served.away, wins: 8, losses: 4 }} />)
    expect(screen.getAllByText('8-4')).toHaveLength(2)
  })
})
