import { imageFailure } from '../lib/imageFailure'
import { useState } from 'react'
import { logoSrc, remoteTeamLogo, resolveTeamLogo, useLogoIndex, type LogoTeam } from '../lib/teamLogos'

// A team's logo from the bundled set. Logos the app marks as low contrast get a light pad in
// the dark theme and a dark pad in the light theme (styles/globals.css, .lp-team-logo).
// Renders `fallback` while the index loads or when the team has no logo.
export default function TeamLogo({ league, team, size = 20, className = '', fallback = null, onDark = false, alt = '' }: {
  league?: string | null; team?: LogoTeam | string | null; size?: number; className?: string; fallback?: React.ReactNode; alt?: string
  onDark?: boolean // drawn on a dark panel whatever the theme (the lead card)
}) {
  const index = useLogoIndex()
  const [failed, setFailed] = useState<string | null>(null)
  const asset = index ? resolveTeamLogo(index, league, team) : null
  const src = asset ? logoSrc(asset) : index ? remoteTeamLogo(index, league, team) : null
  if (!src || failed === src) return <>{fallback}</>
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt={alt} aria-hidden={!alt || undefined} width={size} height={size} loading="lazy"
      decoding="async" referrerPolicy="no-referrer"
      data-contrast={asset ? index?.lowContrast[asset] : undefined} data-surface={onDark ? 'dark' : undefined} onError={() => { imageFailure('TeamLogo', src); setFailed(src) }}
      className={`lp-team-logo aspect-square inline-block shrink-0 object-contain ${className}`} />
  )
}
