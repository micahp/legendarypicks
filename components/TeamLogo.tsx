import { useState } from 'react'
import { logoBackground, resolveTeamLogo } from '../lib/teamLogos.cjs'

export type LogoTeam = {
  name?: string
  abbrev?: string
  logo?: string | null
  pending?: boolean
  unavailable?: boolean
  participant?: { state?: string; clubName?: string }
}

export default function TeamLogo({ league, team, size = 24, className = '', fallback = null, alt = '' }: {
  league?: string | null
  team?: LogoTeam | null
  size?: number
  className?: string
  fallback?: React.ReactNode
  alt?: string
}) {
  const [failed, setFailed] = useState<string | null>(null)
  const logo = resolveTeamLogo(league, team)
  const src = logo?.asset ? `/team-logos/${logo.asset}.webp` : logo?.uri
  if (!src || failed === src) return <>{fallback}</>

  const background = logoBackground(logo.asset, true)
  // Small static images already have their display dimensions and optimized WebP encoding.
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt={alt} width={size} height={size}
    loading="lazy" decoding="async" referrerPolicy="no-referrer"
    onError={() => setFailed(src)}
    className={`inline-block shrink-0 rounded object-contain ${className}`}
    style={background ? { backgroundColor: background, padding: 2 } : undefined} />
}
