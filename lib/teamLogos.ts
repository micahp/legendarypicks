import { useEffect, useState } from 'react'

// Team logos on the website, from the same bundle as the mobile app
// (mobile/assets/team-logos, copied to public/team-logos by scripts/sync-team-logos.mjs).
// The lookup mirrors mobile/teamLogos.cjs so a team gets the same file on both.
export interface LogoIndex {
  aliases: Record<string, Record<string, string>>
  lowContrast: Record<string, 'dark' | 'light'>
}
export interface LogoTeam { abbrev?: string | null; name?: string | null; nickname?: string | null }

const GROUPS: Record<string, string[]> = {
  wc: ['national'], unl: ['national'], friendlies: ['national'],
  lcup: ['mls', 'ligamx'], cod: ['cdl', 'esports'], 'call-of-duty': ['cdl', 'esports'],
}

export function logoKey(value: unknown): string {
  return typeof value === 'string' ? value.normalize('NFKD').toLowerCase().replace(/[^a-z0-9]/g, '') : ''
}

// The logo file for a team, or null when the bundle has none or the name is ambiguous.
export function resolveTeamLogo(index: LogoIndex, league: string, team: LogoTeam | string): string | null {
  const groups = GROUPS[league] || [league]
  if (!groups.some((g) => Object.prototype.hasOwnProperty.call(index.aliases, g))) return null
  const t = typeof team === 'string' ? { abbrev: team } : team
  for (const value of [t.name, t.abbrev, t.nickname]) {
    const key = logoKey(value)
    if (!key) continue
    const matches = new Set(groups.flatMap((g) => {
      const names = index.aliases[g]
      return names && Object.prototype.hasOwnProperty.call(names, key) ? [names[key]] : []
    }))
    if (matches.size === 1) return matches.values().next().value as string
    if (matches.size > 1) break
  }
  return null
}

export const logoSrc = (asset: string) => `/team-logos/${asset}.webp`

let loaded: LogoIndex | null = null
let pending: Promise<LogoIndex | null> | null = null
export function loadLogoIndex(): Promise<LogoIndex | null> {
  if (loaded) return Promise.resolve(loaded)
  if (!pending) {
    pending = fetch('/team-logos/index.json')
      .then((res) => (res.ok ? res.json() : null))
      .then((index: LogoIndex | null) => { loaded = index; return index })
      .catch(() => { pending = null; return null })
  }
  return pending
}
// For tests and server rendering: use this index without a fetch.
export function setLogoIndex(index: LogoIndex | null) { loaded = index; pending = null }

export function useLogoIndex(): LogoIndex | null {
  const [index, setIndex] = useState<LogoIndex | null>(loaded)
  useEffect(() => {
    if (index) return
    let live = true
    loadLogoIndex().then((i) => { if (live && i) setIndex(i) })
    return () => { live = false }
  }, [index])
  return index
}

// The logo file for one team once the index has loaded (null until then, or when none).
export function useTeamLogo(league: string, team: LogoTeam | string): string | null {
  const index = useLogoIndex()
  return index ? resolveTeamLogo(index, league, team) : null
}
