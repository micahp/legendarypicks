import Head from 'next/head'
import { useEffect, useState } from 'react'
import { EditorialSection, useEditorialFeed } from '../components/News/EditorialFeed'
import { AiNarrativeCard } from '../components/News/LeagueSection'
import type { AiNarrative, LeagueNews } from '../components/News/LeagueSection'
import { leagueLabel } from '../components/News/newsLabels'
import SportIcon from '../components/SportIcon'
import GameStories from '../components/News/GameStories'

const LEAGUE_ORDER = ['nfl', 'mlb', 'nba', 'nhl', 'mls', 'ncaaf', 'ufc', 'tennis', 'esports']

function Analysis({ league }: { league: string }) {
  const [cards, setCards] = useState<AiNarrative[] | null>(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    const queries = league === 'home' ? [''] : league === 'tennis' ? ['atp', 'wta'] : [league]
    Promise.all(queries.map(key => fetch('/api/news' + (key ? '?league=' + key : ''), { signal: controller.signal })
      .then(res => { if (!res.ok) throw Error('Analysis unavailable'); return res.json() })))
      .then(results => {
        const all = results.flatMap(json => league === 'home'
          ? (json.conversations || []).filter((c: AiNarrative) => c.league !== 'esports')
          : (Object.values(json.leagues || {}) as LeagueNews[]).flatMap(lg => lg.conversations))
        if (!controller.signal.aborted) setCards(all)
      })
      .catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [league])
  if (error) return <p className="text-sm text-red-400">Analysis unavailable.</p>
  if (!cards) return <p className="text-sm text-zinc-400">Loading analysis…</p>
  return <div className="space-y-3">{cards.length
    ? cards.map(c => <AiNarrativeCard key={c.conv_id} ai={c} showLeague />)
    : <p className="text-sm text-zinc-400">No analysis available.</p>}</div>
}

export default function NewsPage() {
  const [active, setActive] = useState('home')
  const [available, setAvailable] = useState<string[]>([])
  const [showAnalysis, setShowAnalysis] = useState(false)
  const feed = useEditorialFeed(active)
  useEffect(() => {
    if (feed.data) setAvailable(feed.data.leagues)
  }, [feed.data])
  const leagues = LEAGUE_ORDER.filter(lg => available.includes(lg))
    .concat(available.filter(lg => !LEAGUE_ORDER.includes(lg)).sort())

  return (
    <>
      <Head><title>News · Legendary Picks</title></Head>
      <div className="mx-auto max-w-5xl space-y-6">
        <h1 className="text-2xl font-extrabold tracking-tight text-zinc-100">News</h1>
        <div className="flex items-center gap-2 overflow-x-auto border-b border-zinc-800 pb-2 text-sm [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {['home', ...leagues].map(lg => <button key={lg} onClick={() => { setActive(lg); setShowAnalysis(false) }}
            aria-pressed={active === lg}
            className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-3 py-1 transition-colors ${active === lg ? 'bg-emerald-500/15 text-emerald-400' : 'text-zinc-400 hover:text-zinc-200'}`}>
            <SportIcon league={lg} className="h-4 w-4" />{lg === 'home' ? 'Home' : leagueLabel(lg)}
          </button>)}
        </div>
        <EditorialSection feed={feed} />
        {/* Game stories load on their own, so a slow news feed never hides them. */}
        {active !== 'tennis' && active !== 'esports' && <GameStories league={active === 'home' ? undefined : active} />}
        <div className="space-y-3 border-t border-zinc-800 pt-4">
          <button onClick={() => setShowAnalysis(value => !value)} aria-expanded={showAnalysis}
            className="text-sm font-semibold text-emerald-400">{showAnalysis ? 'Hide analysis' : 'Read analysis'}</button>
          {showAnalysis && <Analysis key={active} league={active} />}
        </div>
      </div>
    </>
  )
}
