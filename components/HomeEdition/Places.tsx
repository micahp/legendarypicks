import { useEffect, useState } from 'react'
import type { SlateGame } from './types'

export type Place = { id: string; label: string; teams: string[]; people?: { league: string | number; team: string | number; name: string | number }[]; school?: string }
type Profile = { state: string; town: string; school: string }
const key = 'lp.forYou.places'
const empty = { state: '', town: '', school: '' }

// Keep the mobile school and athlete directory out of the initial Home bundle.
async function directory() {
  const [d, feed] = await Promise.all([import('../../mobile/directory.cjs'), import('../../mobile/homeFeed.cjs')])
  return { ...d.default, ...feed.default }
}
export function belongs(g: SlateGame, p: Place) {
  return [g.home, g.away].some(t => t.name && (p.teams.includes(t.name) ||
    p.people?.some(a => a.league === g.league && a.team === t.name)))
}
export function usePlaces() {
  const [profile, set] = useState<Profile>(empty)
  const [places, show] = useState<Place[]>([])
  useEffect(() => {
    try {
      const p = JSON.parse(localStorage.getItem(key) || 'null')
      if (p && Object.keys(empty).every(k => typeof p[k] === 'string')) set(p)
    } catch { /* No saved preferences. */ }
  }, [])
  useEffect(() => {
    if (!profile.state && !profile.school) { show([]); return }
    let active = true
    directory().then(d => {
      if (!active) return
      const inputs = d.schools[profile.school] ? [d.schoolFor(profile.school)] : []
      show(d.areas(d.preferences({ sports: [], inputs, homeState: profile.state, hometown: profile.town })))
    }).catch(() => { if (active) show([]) })
    return () => { active = false }
  }, [profile])
  function save(next: Profile) {
    set(next)
    try { localStorage.setItem(key, JSON.stringify(next)) } catch { /* session only */ }
  }
  return { places, profile, save }
}

export function PlaceEditor({ profile, save }: ReturnType<typeof usePlaces>) {
  const [data, ready] = useState<Awaited<ReturnType<typeof directory>>>()
  const [query, search] = useState('')
  useEffect(() => { directory().then(d => ready(d)).catch(() => {}) }, [])
  if (!data) return null
  const field = 'rounded-lg bg-lp-sunk p-2 text-sm text-lp-text w-full'
  const matches = query.trim().length >= 2 ? data.searchDirectory('school', query, profile.state).slice(0, 6) : []
  return <fieldset className="mt-4 grid gap-2">
    <legend className="mb-2 text-sm text-lp-muted">Your communities on this device</legend>
    <select aria-label="Home state" className={field} value={profile.state} onChange={e => save({ ...profile, state: e.target.value, town: '' })}>
      <option value="">Home state</option>
      {Object.entries(data.states).map(([code, name]) => <option key={code} value={code}>{String(name)}</option>)}
    </select>
    {profile.state && <input className={field} placeholder="Hometown" aria-label="Hometown" value={profile.town}
      onChange={e => save({ ...profile, town: e.target.value })} />}
    {profile.school && data.schools[profile.school] && <button className="text-left" onClick={() => save({ ...profile, school: '' })}>{data.schools[profile.school][0]} ×</button>}
    <input className={field} placeholder="Find a college" aria-label="Find a college" value={query} onChange={e => search(e.target.value)} />
    {matches.map((m: {id: string; name: string; detail: string}) => <button key={m.id} className="text-left text-sm"
      onClick={() => { save({ ...profile, school: m.id }); search('') }}>{m.name} · {m.detail}</button>)}
  </fieldset>
}
