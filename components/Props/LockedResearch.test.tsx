import { render, screen } from '@testing-library/react'
import PropChart, { PropHistory } from './PropChart'

jest.mock('next/router', () => ({ useRouter: () => ({ asPath: '/player/15007?league=nfl&market=rushing_yards&line=72.5' }) }))

// The Pro gate's locked payload (backend/routers/props.py locked_history): no games, no rates,
// and what research exists. It must read as a subscription restriction, never as "no data".
const locked: PropHistory = {
  player_id: 15007, player: 'Locked Player', team: 'AAA', league: 'nfl', market: 'rushing_yards',
  line: 72.5, side: 'over', projection: null, hit_rate: { l5: null, l10: null, l20: null, season: null },
  games: [], locked: true, games_available: 31, first_game: '2025-09-07', latest_game: '2026-12-21',
}

describe('locked prop history', () => {
  it('shows what Pro unlocks and links back to the same research after checkout', () => {
    render(<PropChart data={locked} />)
    expect(screen.getByText('Full history is part of Legendary Pro')).toBeTruthy()
    expect(screen.getByText(/31 games of history/)).toBeTruthy()
    const link = screen.getByText('Unlock with Pro').closest('a')!
    expect(link.getAttribute('href')).toBe('/pro?return_to=' + encodeURIComponent('/player/15007?league=nfl&market=rushing_yards&line=72.5'))
    expect(screen.queryByText(/No history/i)).toBeNull()
  })
})
