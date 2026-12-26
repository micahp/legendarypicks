import type { SlateGame, StoryCard } from './types'
import { teamColor } from '../../lib/teamColors'
import TeamLogo from '../TeamLogo'
import { useLogoIndex, resolveTeamLogo } from '../../lib/teamLogos'

// The picture for a story or discovery card that has no approved library image: the two
// teams' logos, on their colors when the game is on today's slate. A story about another
// day's game names its teams in the title ("Jacksonville Jaguars vs. Dallas Cowboys").
export function storyTeams(story: StoryCard): [string, string] | null {
  const parts = story.title.replace(/:.*$/, '').split(/ vs\. | defeats | at /)
  return parts.length === 2 ? [parts[0].trim(), parts[1].trim()] : null
}

export default function MatchupBand({ league, game, names, className = '' }: {
  league: string; game?: SlateGame; names?: [string, string] | null; className?: string
}) {
  const index = useLogoIndex()
  const teams = game ? [game.away, game.home] : names ? names.map((name) => ({ name })) : null
  // Only drawn when both logos exist: never a bare color block.
  if (!teams || !index || teams.some((t) => !resolveTeamLogo(index, league, t))) return null
  const background = game
    ? `linear-gradient(110deg, ${teamColor(league, game.away.abbrev)} 0%, ${teamColor(league, game.away.abbrev)} 46%, ${teamColor(league, game.home.abbrev)} 54%, ${teamColor(league, game.home.abbrev)} 100%)`
    : undefined
  return (
    <div aria-hidden className={`flex h-28 items-center justify-center gap-6 sm:h-32 ${game ? '' : 'bg-lp-sunk'} ${className}`} style={{ background }}>
      <TeamLogo league={league} team={teams[0]} size={64} onDark={!!game} className="drop-shadow-[0_4px_12px_rgba(0,0,0,0.35)]" />
      <span className={`text-sm font-black uppercase tracking-wider ${game ? 'text-white/80' : 'text-lp-muted'}`}>{game && game.state !== 'pre' ? 'vs' : 'at'}</span>
      <TeamLogo league={league} team={teams[1]} size={64} onDark={!!game} className="drop-shadow-[0_4px_12px_rgba(0,0,0,0.35)]" />
    </div>
  )
}
