import { hockeyDate, videosForGame, videoForPlay } from './nhlGoals'

// Philadelphia at Chicago, Dec 27. Nazar scored twice in the third.
const day = '2026-12-27'
const goal = { teamAbbrev: 'CHI', firstName: { default: 'Frank' }, lastName: { default: 'Nazar' },
  period: 3, timeInPeriod: '17:21', awayScore: 1, homeScore: 2, highlightClip: 6410225357112 }
const game = { gameDate: day, homeTeam: { abbrev: 'CHI' }, awayTeam: { abbrev: 'PHI' },
  goals: [goal, { ...goal, homeScore: 3, timeInPeriod: '19:12', highlightClip: 6410226352112 }] }
const play = { period: 3, clock: '19:12', team_abbrev: 'CHI', away_score: 1, home_score: 3,
  period_disp: '3rd', play_type: 'Goal', play_text: 'Frank Nazar Goal' }

test('scorer repeats, clock or score conflicts, and duplicate rows', () => {
  const videos = videosForGame([game], day, 'CHI', 'PHI')
  expect(videoForPlay(videos, play)?.id).toBe('6410226352112')
  expect(videoForPlay(videos, { ...play, clock: '17:21' })).toBeUndefined()
  expect(videoForPlay(videos, { ...play, team_abbrev: 'PHI' })).toBeUndefined()
  expect(videoForPlay([...videos, ...videos], play)).toBeUndefined()
})

test('only unambiguous games and published clip IDs', () => {
  expect(videosForGame([game, game], day, 'CHI', 'PHI')).toEqual([])
  expect(videosForGame([game], day, 'PHI', 'CHI')).toEqual([])
  expect(videosForGame([{ ...game, goals: [{ ...goal, highlightClip: undefined }] }], day, 'CHI', 'PHI')).toEqual([])
  expect(hockeyDate('2026-12-28T00:00Z')).toBe(day)
  // A finished day's scoreboard row carries the date alone: that is the date, not the evening before.
  expect(hockeyDate('2026-12-27')).toBe(day)
})

test('team aliases and leading zeroes in clocks', () => {
  const videos = videosForGame([{ ...game, homeTeam: { abbrev: 'NJD' },
    goals: [{ ...goal, teamAbbrev: 'NJD', timeInPeriod: '01:21' }] }], day, 'NJ', 'PHI')
  expect(videoForPlay(videos, { ...play, team_abbrev: 'NJ', clock: '1:21', home_score: 2 })?.id).toBe('6410225357112')
})

test('takes only league video paths, preferring a recap to the longer cut', () => {
  const { recapForGame } = require('./nhlGoals')
  const condensedGame = '/video/cbj-at-mtl-condensed-game-6410299913112'
  const threeMinRecap = '/video/cbj-at-mtl-recap-6410301283112'
  expect(recapForGame({ ...game, condensedGame, threeMinRecap })).toEqual({ id: '6410301283112', path: threeMinRecap })
  expect(recapForGame({ ...game, condensedGame }).id).toBe('6410299913112')
  expect(recapForGame({ ...game, threeMinRecap: 'https://other.test' + threeMinRecap })).toBeUndefined()
})
