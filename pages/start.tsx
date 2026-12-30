import Head from 'next/head'
import Link from 'next/link'
import { useRouter } from 'next/router'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import SportIcon from '../components/SportIcon'
import {
  activityScores, armFor, clearActivity, configureSync, flush, measure, mergeAccount, track, usePrefs, useVerified,
} from '../lib/discoveryClient'
import { sessionToken } from '../lib/session'

/* eslint-disable @typescript-eslint/no-var-requires */
const d = require('../mobile/discovery.cjs')
const { searchDirectory, schoolFor, colleges } = require('../mobile/directory.cjs')
configureSync(d)

// The website's onboarding, the same three screens as the app (docs/specifications/MOBILE-ONBOARDING.md,
// "First minute on mobile"): What do you follow? · Where are you from? · Discover something new.
// With ?manage=1, or once finished, the page also manages follows, hidden suggestions and activity.
const TITLES: Record<string, string> = { Follow: 'What do you follow?', From: 'Where are you from?', Discover: 'Discover something new' }
const ICON: Record<string, string> = { ligamx: 'soccer', pwhl: 'hockey' }
const TYPE: Record<string, string> = { athlete: 'Athlete', team: 'Team', league: 'League' }

function Progress({ index }: { index: number }) {
  return (
    <div className="flex w-36 gap-1.5" aria-label={`Step ${index + 1} of 3`}>
      {d.STEPS.map((s: string, i: number) => (
        <span key={s} className={`h-1.5 flex-1 rounded-full ${i <= index ? 'bg-lp-brand' : 'bg-lp-line'}`} />
      ))}
    </div>
  )
}

function FollowButton({ p, entity, onFollow, label }: { p: any; entity: any; onFollow: (e: any, on: boolean) => void; label?: string }) {
  const yes = d.isFollowing(p, entity)
  return (
    <button type="button" aria-pressed={yes} onClick={() => onFollow(entity, !yes)}
      className={`shrink-0 rounded-full px-4 py-2 text-sm font-bold ${yes ? 'bg-lp-sunk text-lp-accent' : 'bg-lp-accent/10 text-lp-accent'}`}>
      {yes ? 'Following' : label || '+ Follow'}
    </button>
  )
}

function Search({ label, placeholder, onPick, search }: { label: string; placeholder: string; onPick: (row: any) => void; search: (q: string) => any[] }) {
  const [q, setQ] = useState('')
  const rows = useMemo(() => (q.trim() ? search(q).slice(0, 8) : []), [q, search])
  return (
    <div className="relative">
      <input aria-label={label} value={q} onChange={(e) => setQ(e.target.value)} placeholder={placeholder}
        className="w-full rounded-xl bg-lp-sunk px-4 py-3.5 text-lg text-lp-text placeholder:text-lp-muted focus:outline-none focus:ring-2 focus:ring-lp-accent" />
      {rows.length > 0 && (
        <ul className="absolute z-30 mt-1 max-h-72 w-full overflow-auto rounded-xl border border-lp-line bg-lp-card shadow-xl">
          {rows.map((row) => (
            <li key={row.id}>
              <button type="button" onClick={() => { onPick(row); setQ('') }} className="block w-full px-4 py-2.5 text-left hover:bg-lp-sunk">
                <span className="font-semibold text-lp-text">{row.label || row.name}</span>
                {row.detail && <span className="ml-2 text-sm text-lp-muted">{row.detail}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
      {q.trim() && !rows.length && <p className="mt-2 text-sm text-lp-muted">No matches. Try a different spelling.</p>}
    </div>
  )
}

export default function Start() {
  const router = useRouter()
  const { p, save } = usePrefs(d.upgrade)
  const [arm, setArm] = useState('baseline')
  useEffect(() => { setArm(armFor(d.armFor)); mergeAccount(); flush() }, [])
  const started = useRef(Date.now())
  const manage = router.query.manage === '1'

  const revision = p ? [p.homeState, p.hometown, (p.inputs || []).map((a: any) => a.id).join('|'), (p.leagues || []).join('|')].join('/') : ''
  const verified = useVerified(p ? d.checksFor(p) : [], d.verifyPwhl)
  const activity = useMemo(() => (p ? activityScores(!!p.activityOff) : null), [p])
  const fact = p ? d.factFor(p, verified) : null
  const [kept, setKept] = useState<string[]>([]) // followed during this visit: stay on screen 3 as Following
  const ranked = useMemo(() => (p ? d.rankIntros(p, { verified, activity, arm, fact, keep: kept }) : []), [p, verified, activity, arm, fact && fact.id, revision, kept]) // eslint-disable-line react-hooks/exhaustive-deps
  const more = useMemo(() => (p ? d.moreToFollow(p, ranked[0], ranked).filter((r: any) => d.webPath(r.entity)) : []), [p, ranked])
  const step = p && p.step !== 'Home' ? p.step : null
  const index = step ? d.STEPS.indexOf(step) : -1

  useEffect(() => {
    if (p && !p.startedAt && p.step !== 'Home') { save({ startedAt: Date.now() }); measure('onboarding_start', { surface: 'web_onboarding' }) }
  }, [!!p]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (step) measure('onboarding_screen', { screen: step, surface: 'web_onboarding' }) }, [step])
  // Each screen opens at its top; the browser keeps the last screen's scroll position otherwise.
  useEffect(() => { if (step) window.scrollTo(0, 0) }, [step])
  const lastFact = useRef<string | null>(null)
  useEffect(() => {
    if (fact && lastFact.current !== fact.id) measure('fact_shown', { fact: fact.id, surface: 'web_onboarding' })
    lastFact.current = fact ? fact.id : null
  }, [fact && fact.id]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (step !== 'Discover') return
    for (const r of ranked.slice(0, 3)) measure('intro_impression', { intro: r.id, reason: r.reason.code, rank: r.rank, version: r.version, surface: 'web_onboarding', entity: d.keyOf(r.entity) })
  }, [step, ranked.map((r: any) => r.id).join(',')]) // eslint-disable-line react-hooks/exhaustive-deps

  const onFollow = useCallback((entity: any, on: boolean, intro?: any) => {
    if (!p) return
    if (on) setKept((keys) => [...keys, d.keyOf(entity)])
    save(d.setFollow(p, entity, on))
    track({ action: on ? 'follow' : 'unfollow', entity: d.keyOf(entity), sport: d.choiceById[entity.league]?.sport || null, surface: 'web_onboarding', intro }, p)
  }, [p, save])
  const searchHometown = useCallback((q: string) => d.searchHometown(q, 8), [])
  const searchSchools = useCallback((q: string) => searchDirectory('school', q, '').slice(0, 8), [])
  const searchFollowable = useCallback((q: string) => d.searchFollowable(q).filter((r: any) => d.webPath(r.entity)).map((r: any) => ({ ...r, label: r.title })), [])

  if (!p) return <p className="text-lp-muted">Loading…</p>

  const finish = (exit: string) => {
    if (!p.completedAt) measure('onboarding_complete', { exit, ms: Date.now() - (p.startedAt || started.current), follows: p.follows.length, version: ranked[0]?.version || null, surface: 'web_onboarding' })
    save({ step: 'Home', editing: false, completedAt: p.completedAt || Date.now() })
    router.push(p.editing ? '/start?manage=1' : '/')
  }
  const go = (s: string) => save({ step: s })

  if (!step || (manage && !p.editing)) return <Manage p={p} save={save} onFollow={onFollow} onEdit={(s: string) => { save({ step: s, editing: true }); router.replace('/start') }} />
  const doneEditing = () => { save({ step: 'Home', editing: false }); router.replace('/start?manage=1') }

  const lead = ranked[0]
  const schools = (p.inputs || []).filter((a: any) => a.kind === 'school')
  return (
    <>
      <Head><title>Get started · Legendary Picks</title><meta name="robots" content="noindex" /></Head>
      <div className="mx-auto flex min-h-[70vh] max-w-xl flex-col gap-6">
        <div className="flex items-center justify-between">
          {index > 0
            ? <button type="button" onClick={() => go(d.STEPS[index - 1])} className="font-semibold text-lp-accent">← Back</button>
            : <span className="text-2xl font-black italic text-lp-brand" aria-label="Legendary Picks">LP</span>}
          <Progress index={index} />
          {p.editing ? <button type="button" disabled={!p.leagues.length} onClick={doneEditing} className="font-semibold text-lp-accent disabled:opacity-40">Done</button>
            : index === 1 ? <button type="button" onClick={() => go('Discover')} className="font-semibold text-lp-accent">Skip</button>
            : index === 2 ? <button type="button" onClick={() => finish('skip')} className="font-semibold text-lp-accent">Skip</button>
            : <span className="w-10" />}
        </div>
        <h1 className="text-4xl font-black text-lp-text">{TITLES[step]}</h1>

        {step === 'Follow' && (
          <>
            <p className="text-lg text-lp-muted">Pick at least one. We’ll show these scores and picks first.</p>
            <div className="grid grid-cols-2 gap-3">
              {d.LEAGUE_CHOICES.map((c: any) => {
                const yes = p.leagues.includes(c.id)
                return (
                  <button key={c.id} type="button" role="checkbox" aria-checked={yes}
                    onClick={() => {
                      const leagues = yes ? p.leagues.filter((x: string) => x !== c.id) : [...p.leagues, c.id]
                      save({ leagues, leaguesAt: Date.now(), sports: d.sportLabels(leagues) })
                    }}
                    className={`flex min-h-[56px] items-center gap-3 rounded-2xl border-2 px-4 text-left font-bold ${yes ? 'border-lp-brand bg-lp-accent/10 text-lp-text' : 'border-lp-line bg-lp-sunk text-lp-text'}`}>
                    <SportIcon league={ICON[c.id] || c.id} className={`h-6 w-6 ${yes ? 'text-lp-accent' : 'text-lp-text'}`} />
                    <span className="flex-1">{c.label}</span>
                    {yes && <span aria-hidden className="text-lp-accent">✓</span>}
                  </button>
                )
              })}
            </div>
          </>
        )}

        {step === 'From' && (
          <>
            <p className="text-lg text-lp-muted">Find teams and athletes with ties to you.</p>
            <div className="space-y-2">
              <p className="font-bold text-lp-text">Hometown</p>
              {p.homeState ? (
                <div className="flex items-center justify-between rounded-xl bg-lp-sunk px-4 py-3.5 text-lg">
                  <span className="text-lp-text">{d.hometownLabel(p)}</span>
                  <button type="button" onClick={() => save({ homeState: '', hometown: '' })} className="text-sm font-semibold text-lp-accent">Change</button>
                </div>
              ) : (
                <Search label="Hometown" placeholder="City and state, like Las Vegas, NV" search={searchHometown}
                  onPick={(row) => save({ homeState: row.homeState, hometown: row.hometown })} />
              )}
            </div>
            <div className="space-y-2">
              <p className="font-bold text-lp-text">College or university <span className="font-normal text-lp-muted">(optional)</span></p>
              {schools.map((a: any) => (
                <div key={a.id} className="flex items-center justify-between border-t border-lp-line py-2">
                  <span className="text-lp-text">{a.name}<span className="ml-2 text-sm text-lp-muted">{[colleges[a.schoolId]?.[2], a.city, a.state].filter(Boolean).join(' · ')}</span></span>
                  <button type="button" onClick={() => save({ inputs: p.inputs.filter((x: any) => x.id !== a.id) })} className="text-sm font-semibold text-lp-accent">Remove</button>
                </div>
              ))}
              <Search label="College or university" placeholder={schools.length ? 'Add another school' : 'Search schools'} search={searchSchools}
                onPick={(row) => { if (!p.inputs.some((a: any) => a.schoolId === row.id)) save({ inputs: [...p.inputs, schoolFor(row.id)] }) }} />
            </div>
            {fact && (
              <div aria-live="polite" className="space-y-1">
                <p className="text-lg font-black text-lp-accent">Did you know?</p>
                <p className="text-lg text-lp-text">{fact.text}</p>
                <a href={fact.sources[0]} target="_blank" rel="noreferrer" className="text-sm text-lp-muted underline">Source</a>
              </div>
            )}
          </>
        )}

        {step === 'Discover' && (
          <>
            {lead ? (
              <div className="space-y-3">
                {lead.image && <img src={lead.image} alt={lead.imageLabel} className="aspect-[1.9] w-full rounded-2xl bg-lp-sunk object-cover" />}
                {lead.kicker && <p className="text-xs font-black uppercase tracking-wide text-lp-accent">{lead.kicker.join(' · ')}</p>}
                <div className="flex items-start justify-between gap-3">
                  <h2 className="text-3xl font-black text-lp-text">{lead.title}</h2>
                  {d.webPath(lead.entity) && <FollowButton p={p} entity={lead.entity} label={lead.followLabel} onFollow={(e, on) => onFollow(e, on, lead)} />}
                </div>
                {lead.body && <p className="text-lg text-lp-muted">{lead.body}</p>}
                <p className="text-sm text-lp-muted">{lead.reason.text}{lead.dated ? ` Story from ${lead.dated}.` : ''}</p>
                <div className="flex flex-wrap gap-4 text-sm font-semibold text-lp-accent">
                  <a href={lead.sources[0]} target="_blank" rel="noreferrer"
                    onClick={() => measure('intro_open', { intro: lead.id, reason: lead.reason.code, rank: lead.rank, version: lead.version, surface: 'web_onboarding', entity: d.keyOf(lead.entity) })}>
                    {lead.story ? 'Read the story ↗' : 'Source ↗'}
                  </a>
                  <button type="button" onClick={() => { save({ known: [...new Set([...(p.known || []), lead.id])] }); track({ action: 'known', entity: d.keyOf(lead.entity), surface: 'web_onboarding', intro: lead }, p) }}>Already knew them</button>
                  <button type="button" onClick={() => { save({ hideSet: d.toggle(p.hideSet, lead.id, true), hidden: [...new Set([...(p.hidden || []), lead.id])] }); track({ action: 'hide', entity: d.keyOf(lead.entity), surface: 'web_onboarding', intro: lead }, p) }}>Not for me</button>
                </div>
              </div>
            ) : <p className="text-lg text-lp-muted">Follow a few athletes, teams or leagues to fill your Home. You can skip this.</p>}
            {more.length > 0 && <h2 className="text-2xl font-black text-lp-text">More to follow</h2>}
            <ul>
              {more.map((r: any) => (
                <li key={r.id} className="flex items-center justify-between gap-3 border-t border-lp-line py-3">
                  <span><span className="block font-bold text-lp-text">{r.title}</span><span className="text-sm text-lp-muted">{r.detail || r.reason?.text}</span></span>
                  <FollowButton p={p} entity={r.entity} onFollow={(e, on) => onFollow(e, on, r)} />
                </li>
              ))}
            </ul>
            <Search label="Search athletes and teams" placeholder="Search athletes and teams" search={searchFollowable}
              onPick={(row) => onFollow(row.entity, true, row)} />
          </>
        )}

        <div className="flex-1" />
        {/* On phones the button stays above the fixed bottom menu (Layout BottomNav). */}
        <div className="sticky bottom-[calc(env(safe-area-inset-bottom)+3.75rem)] z-20 space-y-2 bg-lp-bg py-3 md:static">
          <button type="button" disabled={index === 0 && !p.leagues.length}
            onClick={() => (index === 2 ? finish('home') : go(d.STEPS[index + 1]))}
            className="w-full rounded-full bg-lp-accent py-4 text-lg font-bold text-white disabled:opacity-40">
            {index === 2 ? 'Go to Home' : 'Continue'}
          </button>
          {index === 0 && !p.leagues.length && <p className="text-center text-sm text-lp-muted">Choose at least one to continue.</p>}
        </div>
      </div>
    </>
  )
}

// Your choices on the web: the Profile section of the app.
function Manage({ p, save, onFollow, onEdit }: { p: any; save: (c: any) => void; onFollow: (e: any, on: boolean) => void; onEdit: (step: string) => void }) {
  const list = d.followed(p)
  const hidden = [...new Set([...d.onIds(p.hideSet), ...(p.known || [])])] as string[]
  const muted = d.onIds(p.muteSet) as string[]
  return (
    <>
      <Head><title>Your follows · Legendary Picks</title><meta name="robots" content="noindex" /></Head>
      <div className="mx-auto max-w-xl space-y-8">
        <h1 className="text-4xl font-black text-lp-text">Your follows</h1>
        <p className="text-lp-muted">{sessionToken() ? 'Leagues, follows and hidden suggestions are saved to your account. Hometown and schools stay in this browser.' : 'Saved in this browser. Sign in to keep your follows on every device.'}</p>
        <section className="space-y-1">
          {[['Leagues and sports', p.sports.join(' · ') || 'Choose at least one', 'Follow'],
            ['Hometown and schools', [d.hometownLabel(p), ...(p.inputs || []).filter((a: any) => a.kind === 'school').map((a: any) => a.name)].filter(Boolean).join(' · ') || 'Add your hometown or school', 'From'],
            ['Discover something new', 'See who you might follow', 'Discover']].map(([title, sub, step]) => (
            <button key={step} type="button" onClick={() => onEdit(step)} className="block w-full border-t border-lp-line py-3 text-left">
              <span className="block font-bold text-lp-text">{title}</span><span className="text-sm text-lp-muted">{sub}</span>
            </button>
          ))}
        </section>
        <section>
          <h2 className="mb-2 text-2xl font-black text-lp-text">Following</h2>
          {!list.length && <p className="text-lp-muted">Nobody yet. Follow athletes, teams and leagues to see their updates on Home.</p>}
          <ul>
            {list.map((f: any) => (
              <li key={f.key} className="flex items-center justify-between gap-3 border-t border-lp-line py-3">
                {d.webPath(f) ? <Link href={d.webPath(f)} className="font-bold text-lp-text hover:text-lp-accent">{f.name}</Link> : <span className="font-bold text-lp-text">{f.name}</span>}
                <span className="flex items-center gap-3 text-sm text-lp-muted">{[TYPE[f.type], d.choiceById[f.league]?.label].filter(Boolean).join(' · ')}
                  <button type="button" onClick={() => onFollow(f, false)} className="font-semibold text-lp-accent">Unfollow</button></span>
              </li>
            ))}
          </ul>
        </section>
        {(hidden.length > 0 || muted.length > 0) && (
          <section>
            <h2 className="mb-2 text-2xl font-black text-lp-text">Hidden suggestions</h2>
            <ul>
              {hidden.map((id) => (
                <li key={id} className="flex items-center justify-between border-t border-lp-line py-3">
                  <span className="text-lp-text">{(d.INTROS.find((i: any) => i.id === id)?.title || id).split(' · ')[0]}</span>
                  <button type="button" className="text-sm font-semibold text-lp-accent" onClick={() => save({
                    hideSet: d.toggle(p.hideSet, id, false), lessSet: d.toggle(p.lessSet, id, false),
                    hidden: (p.hidden || []).filter((x: string) => x !== id), known: (p.known || []).filter((x: string) => x !== id) })}>Suggest again</button>
                </li>
              ))}
              {muted.map((key) => (
                <li key={key} className="flex items-center justify-between border-t border-lp-line py-3">
                  <span className="text-lp-text">{key.split(':').slice(2).join(':') || key} · muted</span>
                  <button type="button" className="text-sm font-semibold text-lp-accent" onClick={() => save({ muteSet: d.toggle(p.muteSet, key, false) })}>Unmute</button>
                </li>
              ))}
            </ul>
          </section>
        )}
        <section className="space-y-3">
          <h2 className="text-2xl font-black text-lp-text">Suggestions from your activity</h2>
          <p className="text-lp-muted">When this is on, the games, players and stories you open in this browser help order suggestions. Your follows never change on their own, and places, schools, searches and pick details are never used. Older visits count less.</p>
          <div className="flex flex-wrap gap-3">
            <button type="button" aria-pressed={!p.activityOff} onClick={() => save({ activityOff: !p.activityOff })}
              className={`rounded-full px-4 py-2 font-bold ${!p.activityOff ? 'bg-lp-accent/10 text-lp-accent' : 'bg-lp-sunk text-lp-text'}`}>{!p.activityOff ? '✓ Use my activity' : 'Use my activity'}</button>
            <button type="button" onClick={() => { if (window.confirm('Clear activity history? Your follows stay.')) clearActivity() }}
              className="rounded-full bg-lp-sunk px-4 py-2 font-bold text-lp-text">Clear activity history</button>
          </div>
        </section>
        <Link href="/" className="inline-block font-semibold text-lp-accent">← Home</Link>
      </div>
    </>
  )
}
