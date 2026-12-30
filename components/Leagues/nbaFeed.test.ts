import { forecastFor, nbaSlate } from './nbaFeed'
import type { SlateGame, StoryCard } from '../HomeEdition/types'
import type { Game } from './NbaModelTab'

const tip = '2026-12-30T03:30Z'
const now = Date.parse(tip) - 1
const game = { league: 'nba', game_id: 'espn', away: { abbrev: 'HOU' }, home: { abbrev: 'LAL' },
  state: 'pre', start_time: tip } as SlateGame
const model = { game_id: 'nba', away_team: 'HOU', home_team: 'LAL',
  scheduled_start_utc: '2026-12-30T03:30:00+00:00', status: 'locked' } as Game

it('matches both teams and the instant across ID systems, declining ambiguity and corrections', () => {
  expect(forecastFor(game, [model])).toBe(model)
  for (const rows of [[model,model], [{ ...model, away_team: 'ATL' }], [{ ...model, home_team: 'BOS' }],
    [{ ...model, scheduled_start_utc: '2026-12-30T04:00Z' }], [{ ...model, result: { home_score: 1, away_score: 0 } }]]) {
    expect(forecastFor(game, rows)).toBeNull()
  }
})

it('removes previews at tip even when the scoreboard is late and suppresses called-off games', () => {
  expect(nbaSlate([game], [], now, '').upcoming).toEqual([game])
  expect(nbaSlate([game], [], now + 1, '').upcoming).toEqual([])
  expect(nbaSlate([{ ...game, league: 'nhl' }, { ...game, flag: 'postponed' },
    { ...game, stale: true }, { ...game, status: 'Delayed' }], [], now, '').upcoming).toEqual([])
})

it('keeps earlier finals but suppresses a recap when a live correction reopens that game', () => {
  const stories = ['espn','old'].map(game_id => ({ game_id, league:'nba', kind:'recap' } as StoryCard))
  const d = nbaSlate([{ ...game, state:'in' }], stories, now, '')
  expect(d.live).toHaveLength(1)
  expect(d.finals).toEqual(['old'])
})

it('moves a preferred team first without hiding other games', () => {
  const other = { ...game, game_id: 'other', away: { ...game.away, abbrev: 'CHI' } }
  expect(nbaSlate([other,game], [], now, 'HOU').upcoming).toEqual([game,other])
})
