import { flagOf, phaseOf } from '../HomeEdition/gameFeed'
import type { SlateGame, StoryCard } from '../HomeEdition/types'
import type { Game } from './NbaModelTab'

// The model uses NBA schedule IDs. The scoreboard uses ESPN IDs. Never join
// by date or by one team, and never guess when a game moves.
export function forecastFor(game: SlateGame, forecasts: Game[]) {
  const matches = forecasts.filter(f => f.away_team === game.away.abbrev &&
    f.home_team === game.home.abbrev && Date.parse(f.scheduled_start_utc) === Date.parse(game.start_time || ''))
  const f = matches[0]
  return matches.length === 1 && !f.result && ['preview', 'locked'].includes(f.status) ? f : null
}

export function nbaSlate(rows: SlateGame[], stories: StoryCard[], now: number, favorite: string) {
  const priority = (g: SlateGame) => Number(!!favorite && [g.home.abbrev, g.away.abbrev].includes(favorite))
  const games = rows.filter(g => g.league === 'nba' && !g.stale)
    .sort((a,b) => priority(b) - priority(a))
  const upcoming = games.filter(g => phaseOf(g) === 'upcoming' && !flagOf(g) && Date.parse(g.start_time || '') > now)
  const live = games.filter(g => phaseOf(g) === 'live')
  const finals = games.filter(g => phaseOf(g) === 'past').map(g => g.game_id)
  // Earlier recaps can survive midnight. A current score correction wins.
  const previous = stories.filter(s => s.league === 'nba' && s.kind === 'recap' &&
    !rows.some(g => g.league === 'nba' && g.game_id === s.game_id)).map(s => s.game_id)
  return { upcoming, live, finals: Array.from(new Set([...finals, ...previous])) }
}
