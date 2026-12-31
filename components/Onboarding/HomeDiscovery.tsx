// Home's Following and Discover something new on the website (docs/specifications/MOBILE-ONBOARDING.md,
// "Home layout"). The rules load after the page paints (mobile/discovery.cjs carries the city and
// school directories), so the edition never waits for them. A visitor who has not set up yet gets
// one line that opens the three-screen setup; nobody is sent there automatically.
import Link from 'next/link'
import { useEffect, useMemo, useState } from 'react'
import { activityScores, armFor, configureSync, flush, measure, mergeAccount, track, usePrefs, useVerified } from '../../lib/discoveryClient'

type Discovery = any

export function useDiscoveryRules(): Discovery | null {
  const [d, set] = useState<Discovery | null>(null)
  useEffect(() => {
    let live = true
    import('../../mobile/discovery.cjs').then((m: any) => {
      const rules = m.default || m
      configureSync(rules)
      if (live) set(rules)
      mergeAccount()
      flush()
    }).catch(() => {})
    return () => { live = false }
  }, [])
  return d
}

const TYPE: Record<string, string> = { athlete: 'Athlete', team: 'Team', league: 'League' }

export default function HomeDiscovery({ d }: { d: Discovery | null }) {
  const { p, save } = usePrefs(d ? d.upgrade : null)
  const [arm, setArm] = useState('baseline')
  const [why, setWhy] = useState(false)
  const [undo, setUndo] = useState<any>(null)
  useEffect(() => { if (d) setArm(armFor(d.armFor)) }, [d])
  const verified = useVerified(d && p ? d.checksFor(p) : [], d ? d.verifyPwhl : null)
  const activity = useMemo(() => (p ? activityScores(!!p.activityOff) : null), [p])
  const ranked = useMemo(() => (d && p ? d.rankIntros(p, { verified, activity, arm, fact: d.factFor(p, verified) }).filter((r: any) => !r.entity || d.webPath(r.entity)) : []), [d, p, verified, activity, arm])
  const intro = ranked[0]
  useEffect(() => {
    if (intro) measure('intro_impression', { intro: intro.id, reason: intro.reason.code, rank: intro.rank, version: intro.version, surface: 'web_home', entity: d.keyOf(intro.entity) })
  }, [intro && intro.id]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { measure('app_open', { surface: 'web_home', version: arm === 'activity' ? 'activity-v1' : 'baseline-v1' }) }, [arm])

  if (!d || !p) return null
  if (p.step !== 'Home' && !p.completedAt) {
    return (
      <section className="rounded-2xl border border-lp-line bg-lp-card p-5">
        <h2 className="text-xl font-black text-lp-text">Make Home yours</h2>
        <p className="mt-1 text-lp-muted">Pick your leagues, add your hometown and meet athletes with ties to you. It takes about a minute.</p>
        <Link href="/start" className="mt-3 inline-block rounded-full bg-lp-accent px-5 py-2.5 font-bold text-white">Get started</Link>
      </section>
    )
  }
  const list = d.followed(p)
  const follow = (entity: any, on: boolean, from?: any) => {
    save(d.setFollow(p, entity, on))
    track({ action: on ? 'follow' : 'unfollow', entity: d.keyOf(entity), sport: d.choiceById[entity.league]?.sport || null, surface: 'web_home', intro: from }, p)
  }
  const less = () => {
    save({ lessSet: d.toggle(p.lessSet, intro.id, true), hideSet: d.toggle(p.hideSet, intro.id, true), hidden: [...new Set([...(p.hidden || []), intro.id])] })
    track({ action: 'less', entity: d.keyOf(intro.entity), sport: (intro.sports || [])[0], surface: 'web_home', intro }, p)
    setUndo(intro)
  }
  return (
    <div className="space-y-8">
      <section>
        <div className="mb-2 flex items-baseline justify-between">
          <h2 className="text-xl font-black text-lp-text">Following</h2>
          <Link href="/start?manage=1" className="text-sm font-semibold text-lp-accent">Manage</Link>
        </div>
        {!list.length ? (
          <p className="text-lp-muted">You’re not following anyone yet. <Link href="/start?manage=1" className="font-semibold text-lp-accent">Find athletes and teams</Link></p>
        ) : (
          <ul>
            {list.map((f: any) => (
              <li key={f.key} className="border-t border-lp-line py-2.5">
                {d.webPath(f)
                  ? <Link href={d.webPath(f)} onClick={() => track({ action: 'open', entity: f.key, sport: d.choiceById[f.league]?.sport, surface: 'web_home_following' }, p)} className="font-bold text-lp-text hover:text-lp-accent">{f.name}</Link>
                  : <span className="font-bold text-lp-text">{f.name}</span>}
                <span className="ml-2 text-sm text-lp-muted">{[TYPE[f.type], d.choiceById[f.league]?.label, f.team].filter(Boolean).join(' · ')}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      {(intro || undo) && (
        <section>
          <h2 className="mb-2 text-xl font-black text-lp-text">Discover something new</h2>
          {undo && <p className="mb-2 text-sm text-lp-muted">Showing less like {undo.title.split(' · ')[0]}. <button type="button" className="font-semibold text-lp-accent" onClick={() => {
            save({ lessSet: d.toggle(p.lessSet, undo.id, false), hideSet: d.toggle(p.hideSet, undo.id, false), hidden: (p.hidden || []).filter((x: string) => x !== undo.id) })
            setUndo(null)
          }}>Undo</button></p>}
          {intro && (
            <div className="space-y-2">
              {intro.kicker && <p className="text-xs font-black uppercase tracking-wide text-lp-accent">{intro.kicker.join(' · ')}{intro.dated ? ` · Story from ${intro.dated}` : ''}</p>}
              <p className="text-lg font-black text-lp-text">{intro.title}</p>
              {(intro.body || intro.detail) && <p className="text-lp-muted">{intro.body || intro.detail}</p>}
              {why && <p className="text-sm text-lp-muted">{intro.reason.text}{intro.sources[0] ? ` Source: ${intro.sources[0].replace(/^https:\/\/(www\.)?/, '').split('/')[0]}.` : ''}</p>}
              <div className="flex flex-wrap items-center gap-4 text-sm font-semibold text-lp-accent">
                {intro.entity && d.webPath(intro.entity) && (
                  <button type="button" aria-pressed={d.isFollowing(p, intro.entity)} onClick={() => follow(intro.entity, !d.isFollowing(p, intro.entity), intro)}
                    className="rounded-full bg-lp-accent/10 px-4 py-1.5">{d.isFollowing(p, intro.entity) ? 'Following' : intro.followLabel || '+ Follow'}</button>
                )}
                {intro.sources[0] && <a href={intro.sources[0]} target="_blank" rel="noreferrer" onClick={() => {
                  measure('intro_open', { intro: intro.id, reason: intro.reason.code, rank: intro.rank, version: intro.version, surface: 'web_home', entity: d.keyOf(intro.entity) })
                  track({ action: 'read', entity: d.keyOf(intro.entity), sport: (intro.sports || [])[0], surface: 'web_home', intro }, p)
                }}>{intro.story ? 'Read ↗' : 'Source ↗'}</a>}
                <button type="button" onClick={() => setWhy(!why)}>{why ? 'Hide reason' : 'Why this?'}</button>
                <button type="button" onClick={less}>Less like this</button>
                {why && intro.entity && <button type="button" onClick={() => {
                  save({ muteSet: d.toggle(p.muteSet, d.keyOf(intro.entity), true) })
                  track({ action: 'mute', entity: d.keyOf(intro.entity), surface: 'web_home', intro }, p)
                  setWhy(false)
                }}>Don’t suggest {intro.entity.name}</button>}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  )
}

// Orders a Home list by the visitor's leagues, follows and activity without changing what is in it.
export function usePersonalized<T>(d: Discovery | null, items: T[], key: string): T[] {
  const { p } = usePrefs(d ? d.upgrade : null)
  return useMemo(() => {
    if (!d || !p || !Array.isArray(items)) return items
    const feed = d.personalizeFeed({ [key]: items }, p, activityScores(!!p.activityOff))
    return feed[key] || items
  }, [d, p, items, key])
}
