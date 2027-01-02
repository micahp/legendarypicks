import Head from 'next/head'
import { useEffect, useMemo, useRef, useState } from 'react'
import LastNight from '../components/HomeEdition/LastNight'
import { morning } from '../mobile/homeMorning.cjs'
import ScoreStrip from '../components/HomeEdition/ScoreStrip'
import FeaturedGames from '../components/HomeEdition/FeaturedGames'
import ResearchSection from '../components/HomeEdition/ResearchSection'
import TopStories from '../components/HomeEdition/TopStories'
import GameFeedView from '../components/HomeEdition/GameFeed'
import { HomePlayerProvider, advances, usePlayer, xClips } from '../components/HomeEdition/HomePlayer'
import { buildGameFeed, pinOf, recapQueue, reconcileEdition, type Pin } from '../components/HomeEdition/gameFeed'
import { useHomeLive } from '../components/HomeEdition/useHomeLive'
import ForYou from '../components/HomeEdition/ForYou'
import HomeDiscovery, { useDiscoveryRules, usePersonalized } from '../components/Onboarding/HomeDiscovery'
import { useForYou } from '../components/HomeEdition/useForYou'
import {
  AroundTheLeagues, Discoveries, FreeResearchToday, TodayStories, TodaysGames, TrendingResearch, YourPicks,
} from '../components/HomeEdition/Sections'
import type { Edition, Load } from '../components/HomeEdition/types'

// The homepage is where the pilot's two priorities meet (docs/specifications/HOME-EDITION.md):
// pregame storytelling for acquisition and historical prop research for Legendary Pro. Every
// number comes from GET /api/home/edition; a piece that cannot be read is left out, never
// replaced by a placeholder figure.
// Stories, leads and research are published once a day: the edition is read again every few
// minutes while the tab is visible, to pick up the next one (scores and clips refresh separately, useHomeLive). A failed
// re-read keeps the edition on screen.
const EDITION_MS = 5 * 60000
function useEdition(): Load<Edition> {
  const [state, setState] = useState<Load<Edition>>({ status: 'loading' })
  useEffect(() => {
    const ctl = new AbortController()
    let loaded = false
    const load = () => {
      if (loaded && document.hidden) return
      fetch('/api/home/edition', { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then((data: Edition) => { loaded = true; setState({ status: 'ready', data }) })
        .catch((e) => { if (e?.name !== 'AbortError' && !loaded) setState({ status: 'error' }) })
    }
    load()
    const timer = setInterval(load, EDITION_MS)
    return () => { ctl.abort(); clearInterval(timer) }
  }, [])
  return state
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
      {ed.status === 'ready' && <HomePlayerProvider><EditionView e={ed.data} /></HomePlayerProvider>}
    </>
  )
}

// Game content runs Live → Upcoming → Past on phone and desktop from one ordering
// (components/HomeEdition/gameFeed.ts, docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md).
// One tree serves both layouts, so no hidden copy fetches, plays or polls a second time.
function EditionView({ e: edition }: { e: Edition }) {
  const { live, clips } = useHomeLive(edition)
  const scoreboard = live?.scoreboard || edition.scoreboard
  const e = useMemo(() => reconcileEdition(edition, scoreboard, Date.now(), live?.withdrawn), [edition, scoreboard, live?.withdrawn])
  const player = usePlayer()
  const all = useMemo(() => [...clips, ...xClips()], [clips])
  const unpinned = useMemo(() => buildGameFeed({ edition: e, scoreboard, clips: all }), [e, scoreboard, all])
  // While a clip plays, games hold their place: a refresh updates badges, never the layout.
  const pin = useRef<Pin | null>(null)
  const s = player?.session
  const playing = s && !s.done ? (s.mode === 'single' ? s.key : 'all') : null
  const previous = useRef<string | null>(null)
  if (previous.current !== playing) {
    const visible = pin.current ? buildGameFeed({ edition: e, scoreboard, clips: all, pin: pin.current }) : unpinned
    pin.current = playing ? pinOf(visible, s?.mode === 'single' ? s.key : undefined) : null
    previous.current = playing
  }
  const feed = pin.current ? buildGameFeed({ edition: e, scoreboard, clips: all, pin: pin.current }) : unpinned
  const recap = recapQueue(feed, live?.day === edition.day ? live : null).filter(advances)
  // Discard a playlist if a correction reopens the slate or the edition rolls over.
  useEffect(() => {
    if (s?.mode === 'all' && !recap.length) player?.stop()
  }, [s, player, recap.length])
  // For You (docs/specifications/HOME-FOR-YOU-COMMUNITY.md) sits below the game feed and its
  // carousel, mounted once for both layouts. Your Picks shares its picks read and leaves out the
  // picks For You shows.
  const forYou = useForYou(scoreboard, e.stories)
  // Onboarding choices order items inside sections; they never add or remove any
  // (docs/specifications/MOBILE-ONBOARDING.md, "Home layout").
  const rules = useDiscoveryRules()
  const strip = usePersonalized(rules, scoreboard, 'scoreboard')
  const stories = usePersonalized(rules, feed.unmatched.stories, 'previews')
  const discoveries = usePersonalized(rules, feed.unmatched.discoveries, 'discoveries')
  const picks = Array.isArray(forYou.picks.picks) ? forYou.picks.picks : null
  const hide = forYou.feed.shownPicks
  const [hour, setHour] = useState(() => new Date().getHours())
  useEffect(() => {
    const tick = () => setHour(new Date().getHours())
    const timer = setInterval(tick, 30000)
    document.addEventListener('visibilitychange', tick)
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', tick) }
  }, [])
  const previousFinals = usePersonalized(rules, live?.previous_finals || [], 'scoreboard')
  const model = morning(strip, previousFinals, picks, hour)
  const lastNight = <LastNight key={live?.day} model={model} packs={forYou.packs || []} wallet={forYou.wallet} setWallet={forYou.setWallet} refresh={forYou.refreshCollection} />
  return (
    <>
      <ScoreStrip games={model.strip} mixed={model.phase !== 'day' && !!model.finals.length} />
      <div className="mt-6">
        {model.phase !== 'day' && lastNight}
        <FeaturedGames edition={e} ordered={feed.slides} />
        {model.phase === 'day' && lastNight}
        <TopStories />
        <GameFeedView feed={feed} recap={recap} />
      </div>
      {(forYou.leagues.length > 0 || forYou.feed.failed.length > 0) && (
        <div className="mb-10 md:grid md:grid-cols-[65fr_35fr] md:gap-8">
          <div className="min-w-0"><ForYou state={forYou} /></div>
        </div>
      )}

      <div className="grid gap-8 md:grid-cols-[65fr_35fr]">
        <div className="min-w-0 space-y-10">
          <TodayStories stories={stories} games={scoreboard} />
          <Discoveries leads={discoveries} games={scoreboard} />
          <AroundTheLeagues items={e.around} />
        </div>
        <aside className="min-w-0 space-y-8">
          <HomeDiscovery d={rules} />
          <TodaysGames games={scoreboard} />
          <FreeResearchToday cards={feed.unmatched.free} />
          <TrendingResearch items={e.trending} />
          <YourPicks shared={picks} hide={hide} />
        </aside>
      </div>
      <div className="mt-10"><ResearchSection research={e.research} order={feed.order} games={scoreboard} withdrawn={live?.withdrawn} /></div>
    </>
  )
}
