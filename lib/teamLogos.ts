import { useEffect, useState } from 'react'

// Team logos on the website, from the same bundle as the mobile app
// (mobile/assets/team-logos, copied to public/team-logos by scripts/sync-team-logos.mjs).
// The lookup mirrors mobile/teamLogos.cjs so a team gets the same file on both.
export interface LogoIndex {
  aliases: Record<string, Record<string, string>>
  urls?: Record<string, string>
  lowContrast: Record<string, 'dark' | 'light'>
}
export interface LogoTeam {
  abbrev?: string | null
  name?: string | null
  nickname?: string | null
  logo?: string | null
  pending?: boolean
  unavailable?: boolean
  participant?: { state?: string; clubName?: string }
}

type Team = LogoTeam | string | null | undefined

const GROUPS: Record<string, string[]> = {
  wc: ['national'], unl: ['national'], friendlies: ['national'],
  lcup: ['mls', 'ligamx'], cdl: ['cdl', 'esports'], cod: ['cdl', 'esports'], 'call-of-duty': ['cdl', 'esports'],
}

export function logoKey(value: unknown): string {
  return typeof value === 'string' ? value.normalize('NFKD').toLowerCase().replace(/[^a-z0-9]/g, '') : ''
}

function logoGroups(index: LogoIndex, league: string | null | undefined) {
  const key = (league || '').toLowerCase()
  const groups = Object.hasOwn(GROUPS, key) ? GROUPS[key] : [key]
  return groups.filter(group => Object.hasOwn(index.aliases, group))
}

function namedTeam(team: Team): LogoTeam | null {
  if (typeof team === 'string') return { abbrev: team }
  if (!team || team.pending || team.unavailable) return null
  if (team.participant?.state && team.participant.state !== 'named') return null
  return team
}

function providerLogo(team: LogoTeam | null): string | null {
  const url = team?.logo
  return typeof url === 'string' && /^https:\/\/[^\s]+$/i.test(url) ? url : null
}

export function esportsLogoLeague(title: string | null | undefined): string {
  return /^(?:call[- ]of[- ]duty(?:$|:|[- ])|cod$)/i.test(title || '') ? 'cdl' : 'esports'
}

// The logo file for a team, or null when the bundle has none or the name is ambiguous.
export function resolveTeamLogo(index: LogoIndex, league: string | null | undefined, team: Team): string | null {
  const groups = logoGroups(index, league)
  const t = namedTeam(team)
  if (!t || !groups.length) return null
  const url = providerLogo(t)
  if (url && index.urls && Object.hasOwn(index.urls, url)) return index.urls[url]
  for (const value of [t.participant?.clubName, t.name, t.abbrev, t.nickname]) {
    const key = logoKey(value)
    if (!key) continue
    if (groups[0] === 'cdl' && Object.hasOwn(index.aliases.cdl, key)) return index.aliases.cdl[key]
    const matches = new Set(groups.flatMap((g) => {
      const names = index.aliases[g]
      return names && Object.prototype.hasOwnProperty.call(names, key) ? [names[key]] : []
    }))
    if (matches.size === 1) return matches.values().next().value as string
    if (matches.size > 1) break
  }
  return null
}

export function remoteTeamLogo(index: LogoIndex, league: string | null | undefined, team: Team): string | null {
  return logoGroups(index, league).length ? providerLogo(namedTeam(team)) : null
}

export const logoSrc = (asset: string) => `/team-logos/${asset}.webp`

let loaded: LogoIndex | null = null
let pending: Promise<LogoIndex | null> | null = null
export function loadLogoIndex(): Promise<LogoIndex | null> {
  if (loaded) return Promise.resolve(loaded)
  if (typeof fetch !== 'function') return Promise.resolve(null)
  if (!pending) {
    pending = Promise.resolve().then(() => fetch('/team-logos/index.json'))
      .then((res) => (res.ok ? res.json() : null))
      .then((index: LogoIndex | null) => {
        if (!index?.aliases || !index?.lowContrast) { pending = null; return null }
        loaded = index
        return index
      })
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
