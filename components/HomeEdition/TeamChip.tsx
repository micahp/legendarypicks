import TeamLogo from '../TeamLogo'
import { teamColor } from '../../lib/teamColors'
import { useTeamLogo } from '../../lib/teamLogos'

// A team as the homepage shows it: its logo and abbreviation. Only a team the logo bundle
// does not have keeps the colored abbreviation chip.
export default function TeamChip({ league, team, size = 16, className = '' }: { league: string; team: string; size?: number; className?: string }) {
  const chip = (
    <span className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-black text-white ring-1 ring-inset ring-white/20 ${className}`} style={{ background: teamColor(league, team) }}>{team}</span>
  )
  if (!useTeamLogo(league, team)) return chip
  return (
    <span className={`inline-flex items-center gap-1 align-middle text-[11px] font-black text-lp-text ${className}`}>
      <TeamLogo league={league} team={team} size={size} fallback={null} />{team}
    </span>
  )
}
