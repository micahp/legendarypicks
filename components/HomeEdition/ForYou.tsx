import { useEffect, useState } from 'react'
import Link from 'next/link'
import Community, { supportsCrowd } from '../Game/Community'
import { getDeviceId } from '../../lib/deviceId'
import EditorialPhoto from './EditorialPhoto'
import MatchupBand from './MatchupBand'
import type { SlateGame, StoryCard } from './types'
import { clockCT } from './format'

type PickRow = { matchKey: string; side: string; teamA?: string; teamB?: string; lockAt?: string; result?: string | null }
const keyOf = (g: SlateGame) => g.league+':'+g.game_id

export function Feed({ tabs, selected, select, children, aside, action }: {
  tabs: string[]; selected: string; select: (label: string) => void
  children: React.ReactNode; aside: React.ReactNode; action?: React.ReactNode
}) {
  return <section aria-label="For You" className="min-w-0 text-lp-text">
    <div className="flex items-center justify-between gap-2">
      <h2 className="text-3xl font-black tracking-tight md:text-4xl">For You</h2>{action}
    </div>
    {tabs.length > 1 && <div className="flex gap-5 overflow-x-auto border-b border-lp-line">
      {tabs.map(t => <button key={t} aria-pressed={t === selected} onClick={() => select(t)}
        className={'shrink-0 border-b-2 py-3 text-sm font-bold '+(t === selected ? 'border-lp-accent text-lp-accent' : 'border-transparent text-lp-muted')}>{t}</button>)}
    </div>}
    <div className="mt-4 grid items-start gap-4 md:grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)]">
      <div className="min-w-0">{children}</div>
      <aside className="min-w-0 space-y-4">{aside}</aside>
    </div>
  </section>
}

export default function ForYou({ games, stories }: { games: SlateGame[]; stories: StoryCard[] }) {
  const [picks,setPicks] = useState<PickRow[]>([])
  const [selected,select] = useState('All')
  useEffect(() => {
    const ctl = new AbortController()
    async function read() {
      try {
        const r = await fetch('/api/sports/picks/me?leagues=nfl,nba,nhl,ncaaf,mlb,mls,wc,lcup',
          { headers: { 'X-Device-Id': getDeviceId() }, signal: ctl.signal })
        if (!r.ok) return
        const data = await r.json()
        if (!ctl.signal.aborted && Array.isArray(data?.picks)) setPicks(data.picks)
      } catch { /* Anonymous games remain available if storage or picks are unavailable. */ }
    }
    read()
    return () => ctl.abort()
  },[])
  const eligible = games.filter(g => supportsCrowd(g.league))
  const mine = new Map(picks.map(p => [p.matchKey,p]))
  const tabs = ['All',...Array.from(new Set(eligible.map(g => g.league.toUpperCase())))]
  const active = tabs.includes(selected) ? selected : 'All'
  const rank = (g: SlateGame) => (mine.has(keyOf(g)) ? 0 : 3) + (g.state === 'in' ? 0 : g.state === 'pre' ? 1 : 2)
  const [game,...rest] = eligible.filter(g => active === 'All' || active === g.league.toUpperCase()).sort((a,b) => rank(a)-rank(b))
  const open = picks.filter(p => !p.result)
  const list = open.length ? <details className="rounded-xl border border-lp-line bg-lp-card p-3 text-sm">
    <summary className="cursor-pointer font-bold">Open picks ({open.length})</summary>
    {open.map(p => <div key={p.matchKey} className="mt-2 flex justify-between gap-3">
      <span>{p.side === 'A' ? p.teamA : p.side === 'B' ? p.teamB : 'Draw'}</span>
      <span className="text-lp-muted">{clockCT(p.lockAt)}</span>
    </div>)}
  </details> : null
  if (!game) return list
  const story = stories.find(s => s.league === game.league && s.game_id === game.game_id)
  const pick = mine.get(keyOf(game))
  const next = rest.find(g => g.state === 'pre' && !mine.has(keyOf(g)))
  const away = game.away.abbrev, home = game.home.abbrev
  const status = game.state === 'pre' ? clockCT(game.start_time) : game.status_detail || game.state
  return <Feed tabs={tabs} selected={active} select={select}
    action={<Link href="/compete" className="text-sm font-bold text-lp-accent">My picks →</Link>}
    aside={<><div className="rounded-2xl border border-lp-line bg-lp-card p-4">
      <p className="text-xs font-bold uppercase text-lp-muted">{game.league} · {status}</p>
      <h3 className="my-2 text-xl font-black">{away} {game.state === 'pre' || game.away.score == null || game.home.score == null ? 'at' : game.away.score+' – '+game.home.score} {home}</h3>
      {pick && <p className="mb-2 text-sm">Your pick · {pick.side === 'A' ? away : pick.side === 'B' ? home : 'Draw'} {pick.result && ' · '+pick.result}</p>}
      <Link href={game.link+'#community'} className="font-bold text-lp-accent">Game community →</Link>
      {next && <p className="mt-4 text-sm font-bold">Up next · {next.away.abbrev} at {next.home.abbrev}</p>}
      {(next || (game.state === 'pre' && !pick)) && <Link href="/predict" className="mt-3 block rounded-full bg-lp-accent p-3 text-center font-bold text-lp-on-accent">Make picks</Link>}
    </div>{list}</>}>
    {story?.image ? <Link href={story.link || game.link} className="relative mb-3 block aspect-[3/1] overflow-hidden rounded-2xl">
      <EditorialPhoto image={story.image} overlay />
      <span className="absolute inset-x-3 bottom-2 line-clamp-2 text-base font-black text-white md:text-xl">{story.title}</span>
    </Link> : <MatchupBand game={game} league={game.league} className="mb-3 rounded-2xl" />}
    <Community key={keyOf(game)} league={game.league} gameId={game.game_id} away={away} home={home} />
  </Feed>
}
