import ForYou from '../components/HomeEdition/ForYou'
import Head from 'next/head'
import { useEffect, useState } from 'react'
import ScoreStrip from '../components/HomeEdition/ScoreStrip'
import LeadStory from '../components/HomeEdition/LeadStory'
import ResearchChartCard from '../components/HomeEdition/ResearchChart'
import ResearchSection from '../components/HomeEdition/ResearchSection'
import {
  AroundTheLeagues, Discoveries, FreeResearchToday, TodayStories, TodaysGames, TrendingResearch,
} from '../components/HomeEdition/Sections'
import type { Edition, Load, ResearchCard } from '../components/HomeEdition/types'

// The homepage is where the pilot's two priorities meet (docs/specifications/HOME-EDITION.md):
// pregame storytelling for acquisition and historical prop research for Legendary Pro. Every
// number comes from GET /api/home/edition; a piece that cannot be read is left out, never
// replaced by a placeholder figure.
function useEdition(): Load<Edition> {
  const [state, setState] = useState<Load<Edition>>({ status: 'loading' })
  useEffect(() => {
    const ctl = new AbortController()
    fetch('/api/home/edition', { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data: Edition) => setState({ status: 'ready', data }))
      .catch((e) => { if (e?.name !== 'AbortError') setState({ status: 'error' }) })
    return () => ctl.abort()
  }, [])
  return state
}

function leadCard(e: Edition): ResearchCard | null {
  if (!e.lead) return e.free_research[0] || null
  return e.free_research.find((c) => c.player_id === e.lead!.featured.player_id && c.market === e.lead!.featured.market) || null
}

function Skeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading today's edition">
      <div className="h-16 animate-pulse rounded-xl bg-lp-sunk" />
      <div className="grid gap-4 md:grid-cols-[1.75fr_1fr]">
        <div className="h-[420px] animate-pulse rounded-2xl bg-lp-sunk" />
        <div className="h-[420px] animate-pulse rounded-2xl bg-lp-sunk" />
      </div>
    </div>
  )
}

const TITLE = 'Legendary Picks: pregame stories and prop history'
const DESCRIPTION = "Today's most interesting statistical finding, the line on the board and how often each player cleared it over the last 5, 10 and 20 games."

export default function Home() {
  const ed = useEdition()
  return (
    <>
      <Head>
        <title>{TITLE}</title>
        <meta name="description" content={DESCRIPTION} />
        <link rel="canonical" href="https://legendarypicks.xyz/" />
        <meta property="og:title" content={TITLE} />
        <meta property="og:description" content={DESCRIPTION} />
        <meta property="og:image" content="https://legendarypicks.xyz/og-image.png" />
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta property="og:url" content="https://legendarypicks.xyz/" />
        <meta property="og:type" content="website" />
        <meta property="og:site_name" content="Legendary Picks" />
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:title" content={TITLE} />
        <meta name="twitter:description" content={DESCRIPTION} />
        <meta name="twitter:image" content="https://legendarypicks.xyz/og-image.png" />
      </Head>
      {ed.status === 'loading' && <Skeleton />}
      {ed.status === 'error' && (
        <p className="rounded-2xl border border-lp-line bg-lp-card p-6 text-lp-muted">
          Today&apos;s edition could not be loaded. Scores and props are still on their own pages.
        </p>
      )}
      {ed.status === 'ready' && <EditionView e={ed.data} />}
    </>
  )
}

function EditionView({ e }: { e: Edition }) {
  const card = leadCard(e)
  const previews = e.stories.filter((s) => s.kind !== 'recap')
  const recaps = e.stories.filter((s) => s.kind === 'recap')
  const live = e.scoreboard.filter((g) => g.state !== 'post')
  return (
    <>
      <ScoreStrip games={e.scoreboard} />
      <div className="my-6"><ForYou games={e.scoreboard} stories={e.stories} /></div>

      {/* Desktop: lead beside the free research card, then 65/35, then research. */}
      <div className="hidden space-y-10 md:block">
        {e.lead && (
          <div className="grid items-stretch gap-5 md:grid-cols-[1.75fr_1fr]">
            <LeadStory lead={e.lead} />
            {card && <ResearchChartCard {...card} />}
          </div>
        )}
        <div className="grid gap-8 md:grid-cols-[65fr_35fr]">
          <div className="min-w-0 space-y-10">
            <TodayStories stories={e.stories} games={e.scoreboard} />
            <Discoveries leads={e.discoveries} games={e.scoreboard} />
            <AroundTheLeagues items={e.around} />
          </div>
          <aside className="min-w-0 space-y-8">
            <TodaysGames games={e.scoreboard} />
            <FreeResearchToday cards={e.free_research} />
            <TrendingResearch items={e.trending} />
          </aside>
        </div>
        <ResearchSection research={e.research} />
      </div>

      {/* Phone: one editorial feed, in the spec's order. */}
      <div className="space-y-8 md:hidden">
        {e.lead && <LeadStory lead={e.lead} />}
        {card && <ResearchChartCard {...card} />}
        <FreeResearchToday cards={e.free_research} />
        <ResearchSection research={e.research} />
        <TodayStories stories={previews} games={e.scoreboard} />
        <Discoveries leads={e.discoveries} games={e.scoreboard} />
        <TrendingResearch items={e.trending} />
        <TodaysGames games={live} />
        <AroundTheLeagues items={e.around} />
        <TodayStories stories={recaps} games={e.scoreboard} title="Final scores" />
      </div>
    </>
  )
}
