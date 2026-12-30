import type { ScoringPlay } from '../components/Game/types'

const aliases: Record<string, string> = { LA: 'LAK', SJ: 'SJS', NJ: 'NJD', TB: 'TBL', UTAH: 'UTA' }
export const nhlCode = (team: string) => aliases[team] || team

export type GoalVideo = {
  id: string; team: string; scorer: string; period: number; clock: string
  home: number; away: number; thumbnail?: string; duration?: number
}

type ScoreGame = {
  threeMinRecap?: string; condensedGame?: string
  id?: number; gameDate: string; homeTeam: { abbrev: string }; awayTeam: { abbrev: string }
  goals?: Array<{
    highlightClip?: number; teamAbbrev: string; period: number; timeInPeriod: string
    firstName?: { default: string }; lastName?: { default: string }
    homeScore: number; awayScore: number
  }>
}

// NHL schedules use the Eastern date even when puck drop is the next UTC day.
export function hockeyDate(start?: string | null) {
  if (!start || !Number.isFinite(Date.parse(start))) return ''
  // A finished day's rows carry the schedule date alone ("2026-12-28"). Date.parse reads that as
  // UTC midnight, which is the evening before in New York: use the date as written.
  if (/^\d{4}-\d\d-\d\d$/.test(start)) return start
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'America/New_York' }).format(new Date(start))
}

export function findScoreGame(games: ScoreGame[], day: string, home: string, away: string): ScoreGame | undefined {
  const matches = games.filter(g => g.gameDate === day &&
    g.homeTeam.abbrev === nhlCode(home) && g.awayTeam.abbrev === nhlCode(away))
  return matches.length === 1 ? matches[0] : undefined
}

export function videosForGame(games: ScoreGame[], day: string, home: string, away: string): GoalVideo[] {
  const videos: GoalVideo[] = []
  for (const g of findScoreGame(games, day, home, away)?.goals || []) {
    if (!/^\d{10,16}$/.test(String(g.highlightClip)) || !/^\d{1,2}:\d{2}$/.test(g.timeInPeriod)) continue
    const scorer = [g.firstName?.default, g.lastName?.default].filter(Boolean).join(' ')
    videos.push({ id: String(g.highlightClip), scorer: scorer || g.teamAbbrev,
      period: g.period, clock: g.timeInPeriod, team: g.teamAbbrev, home: g.homeScore, away: g.awayScore })
  }
  return videos
}

export function videoForPlay(videos: GoalVideo[], p: ScoringPlay) {
  const matches = videos.filter(v => v.period === p.period && v.team === nhlCode(p.team_abbrev)
    && v.home === p.home_score && v.away === p.away_score
    && v.clock.padStart(5, '0') === p.clock?.padStart(5, '0'))
  return matches.length === 1 ? matches[0] : undefined
}

export interface NhlRecap { id: string; path: string; thumbnail?: string; duration?: number }

export function recapForGame(game: ScoreGame): NhlRecap | undefined {
  for (const path of [game.threeMinRecap, game.condensedGame]) {
    const match = /^\/video\/[a-z0-9-]+-(\d{10,16})$/.exec(path || '')
    if (match && path) return { id: match[1], path }
  }
}
