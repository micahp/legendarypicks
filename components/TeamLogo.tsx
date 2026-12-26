import { useState } from 'react'
import { logoSrc, resolveTeamLogo, useLogoIndex, type LogoTeam } from '../lib/teamLogos'

// A team's logo from the bundled set. Logos the app marks as low contrast get a light pad in
// the dark theme and a dark pad in the light theme (styles/globals.css, .lp-team-logo).
// Renders `fallback` while the index loads or when the team has no logo.
export default function TeamLogo({ league, team, size = 20, className = '', fallback = null, onDark = false }: {
  league: string; team: LogoTeam | string; size?: number; className?: string; fallback?: React.ReactNode
  onDark?: boolean // drawn on a dark panel whatever the theme (the lead card)
}) {
  const index = useLogoIndex()
  const [failed, setFailed] = useState<string | null>(null)
  const asset = index ? resolveTeamLogo(index, league, team) : null
  if (!asset || failed === asset) return <>{fallback}</>
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={logoSrc(asset)} alt="" aria-hidden width={size} height={size} loading="lazy"
      data-contrast={index?.lowContrast[asset] || undefined} data-surface={onDark ? 'dark' : undefined} onError={() => setFailed(asset)}
      className={`lp-team-logo shrink-0 object-contain ${className}`} />
  )
}
