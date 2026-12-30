import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import NbaForYou from './NbaForYou'

const start = new Date(Date.now() + 3600000).toISOString()
const game = { league:'nba', game_id:'10', start_time:start, state:'pre',
  home:{ abbrev:'LAL', name:'Lakers' }, away:{ abbrev:'HOU', name:'Rockets' } }
const lead = { ...game, header:'Houston at LA', headline:'Assists comparison', links:{ share:'/game/nba/10', history:'/player/12' },
  featured:{ player_id:12, team:'HOU', market:'assists', market_label:'Assists', line:3.5,
    chart:[{ date:'2026-12-27', opponent:'OKC', value:3, cleared:false }], windows:[] } }
const before = global.fetch
afterEach(() => { global.fetch = before })

it('keeps the feed usable when projections fail, rejects a stale recap and hides gated research', async () => {
  global.fetch = jest.fn(async (url: string) => {
    const body = url === '/api/home/live' ? { day:start.slice(0,10), scoreboard:[game] }
      : url.endsWith('/lead') ? { lead, frozen:false }
      : url.endsWith('/story') ? { ...game, phase:'recap', story:'Stale final' }
      : url.includes('/history?') ? { ...lead.featured, league:'nba', locked:true, projection:123.45 }
      : {}
    return { ok: !url.includes('/model/'), json:async () => body }
  }) as any
  await act(async () => { render(<NbaForYou />) })
  await screen.findByText('Assists comparison')
  await screen.findByText(/Unable to refresh model/)
  expect(screen.queryByText('123.45')).toBeNull()
  expect(screen.queryByText('Stale final')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name:'Stories' }))
  expect(screen.queryByText('Assists comparison')).toBeNull()
  expect(screen.getByText(/More NBA news/)).toBeTruthy()
})
