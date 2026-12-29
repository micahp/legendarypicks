import { useRouter } from 'next/router'
import { useState, useEffect, useMemo, useCallback } from 'react'
import { SportsService, isPreseasonGame } from '../../../services/sports'
import {
  GameDetail, Tab, isNBA, isNHL, isMLB, isNFL, isNCAAF, isWC, isSoccer,
  hasGameTabs, usesDetailEndpoint, usesPerTabEndpoints,
  BoxScoreData, PbPData, SoccerBoxScoreData, SoccerPbPData, GameInfoData,
} from '../../../components/Game/types'
import { NhlGoalReplays, useNhlGoals } from '../../../components/Game/NhlGoals'
import GameRadioButton, { stopGameRadio } from '../../../components/Scores/GameRadioButton'
import { audioForGame } from '../../../lib/gameAudio'
import { useRadioBlackout } from '../../../lib/useRadioBlackouts'
import ScoreStrip from '../../../components/Game/ScoreStrip'
import TabBar from '../../../components/Game/TabBar'
import { NBABoxScore, NHLBoxScore, MLBBoxScore, NFLBoxScore } from '../../../components/Game/BoxScore'
import SoccerBoxScore from '../../../components/Game/SoccerBoxScore'
import { selections } from '../../../components/Game/XHighlights'
import Highlights, { useHighlights } from '../../../components/Game/Highlights'
import PlayByPlay from '../../../components/Game/PlayByPlay'
import GameInfo from '../../../components/Game/GameInfo'
import GameProps from '../../../components/Game/GameProps'
import GameRecap, { useRecap } from '../../../components/Game/GameRecap'
import GameStory, { NhlPostgameSummary } from '../../../components/Game/GameStory'
import GameStoryLead, { isFinalState } from '../../../components/Game/GameStoryLead'
import WhatDecidedIt from '../../../components/Game/WhatDecidedIt'
import { useGameProps } from '../../../components/Game/useGameProps'
import WCContext from '../../../components/Game/WCContext'
import BoothFeed from '../../../components/Game/BoothFeed'
import ListenLive, { LCUP_PAGE } from '../../../components/ListenLive'
import { RADIO_LABELS, radioForMatchup } from '../../../lib/radio'
import { SHOW_BOOTH } from '../../../lib/featureFlags'

const TAB_DEFS: { key: Tab; label: string }[] = [
  { key: 'props', label: 'Props' },
  { key: 'boxscore', label: 'Box Score' },
  { key: 'playbyplay', label: 'Play-by-Play' },
  { key: 'info', label: 'Game Info' },
]

const LIVE_DETAIL_POLL_MS = 30_000

// ── Loading skeletons ──
function BoxScoreSkeleton({ league }: { league: string }) {
  const isMLBLeague = league === 'mlb'
  const isNFLLeague = league === 'nfl' || league === 'ncaaf'
  const isWCLeague = league === 'wc'
  const isUS = isMLBLeague || isNFLLeague

  return (
    <div className="animate-pulse">
      {isUS && (
        <div className={isMLBLeague ? 'border-l-2 border-amber-500/40 pl-3' : 'border-t-2 border-amber-400/40 pt-3'}>
          <div className="h-4 bg-zinc-800 rounded w-1/2 mb-4" />
          {isMLBLeague ? (
            <>
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="h-3 bg-zinc-800 rounded w-full mb-3" />
              ))}
              <div className="mt-8">
                <div className="h-4 bg-zinc-800 rounded w-2/5 mb-4" />
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="h-3 bg-zinc-800 rounded w-full mb-3" />
                ))}
              </div>
            </>
          ) : (
            <>
              <div className="grid grid-cols-3 gap-4">
                {Array.from({ length: 3 }).map((_, ci) => (
                  <div key={ci}>
                    <div className="h-3 bg-zinc-800 rounded w-full mb-3" />
                    {Array.from({ length: 5 }).map((_, ri) => (
                      <div key={ri} className="h-3 bg-zinc-800 rounded w-full mb-2" />
                    ))}
                  </div>
                ))}
              </div>
              <div className="mt-8">
                <div className="h-4 bg-zinc-800 rounded w-1/3 mb-4" />
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="h-3 bg-zinc-800 rounded w-full mb-2" />
                ))}
              </div>
            </>
          )}
        </div>
      )}
      {isWCLeague && (
        <div className="border-l-2 border-emerald-500/40 pl-3">
          <div className="grid grid-cols-[1fr_280px] gap-6">
            <div>
              <div className="h-4 bg-zinc-800 rounded w-1/3 mb-4" />
              {Array.from({ length: 8 }).map((_, i) => (
                <div key={i} className="h-3 bg-zinc-800 rounded w-full mb-3" />
              ))}
            </div>
            <div>
              <div className="h-4 bg-zinc-800 rounded w-2/3 mb-4" />
              <div className="bg-zinc-800/50 border border-zinc-800 rounded-lg p-3 mb-3">
                {Array.from({ length: 11 }).map((_, i) => (
                  <div key={i} className="h-3 bg-zinc-800 rounded w-full mb-2" />
                ))}
              </div>
              <div className="bg-zinc-800/50 border border-zinc-800 rounded-lg p-3">
                {Array.from({ length: 11 }).map((_, i) => (
                  <div key={i} className="h-3 bg-zinc-800 rounded w-full mb-2" />
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function PbPSkeleton({ league }: { league: string }) {
  const isWCLeague = league === 'wc'
  return (
    <div className="animate-pulse">
      {!isWCLeague ? (
        <div>
          <div className="h-5 bg-zinc-800 rounded w-1/3 mb-4" />
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="flex gap-2 mb-3">
              <div className="h-3 bg-zinc-800 rounded w-10 shrink-0" />
              <div className="h-3 bg-zinc-800 rounded flex-1" />
              <div className="h-3 bg-zinc-800 rounded w-12 shrink-0" />
            </div>
          ))}
        </div>
      ) : (
        <div className="border-l border-zinc-700 pl-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="flex items-start gap-3 py-2">
              <div className="w-14 shrink-0 flex flex-col items-center">
                <div className="h-4 w-4 bg-zinc-800 rounded-full" />
                <div className="h-2 bg-zinc-800 rounded w-8 mt-1" />
              </div>
              <div className="flex-1">
                <div className="h-3 bg-zinc-800 rounded w-3/4" />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function InfoSkeleton() {
  return (
    <div className="space-y-5 animate-pulse">
      <div className="space-y-3">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="flex justify-between">
            <div className="h-3 bg-zinc-800 rounded w-1/4" />
            <div className="h-3 bg-zinc-800 rounded w-1/2" />
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-3">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="bg-zinc-800/50 border border-zinc-800 rounded-lg px-4 py-3 min-w-[100px]">
            <div className="h-2 bg-zinc-800 rounded w-12 mb-2" />
            <div className="h-4 bg-zinc-800 rounded w-16" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-4">
        {Array.from({ length: 2 }).map((_, i) => (
          <div key={i} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
            <div className="h-3 bg-zinc-800 rounded w-1/4 mb-2" />
            <div className="h-4 bg-zinc-800 rounded w-1/2 mb-2" />
            <div className="h-3 bg-zinc-800 rounded w-1/3" />
          </div>
        ))}
      </div>
    </div>
  )
}

// ── Per-tab data fetching hooks ──
function useTabData(league: string | undefined, gameId: string | undefined, active: boolean) {
  const [boxscore, setBoxscore] = useState<BoxScoreData | null>(null)
  const [soccerBoxscore, setSoccerBoxscore] = useState<SoccerBoxScoreData | null>(null)
  const [pbp, setPbp] = useState<PbPData | null>(null)
  const [soccerPbp, setSoccerPbp] = useState<SoccerPbPData | null>(null)
  const [gameInfo, setGameInfo] = useState<GameInfoData | null>(null)
  const [loadingBoxscore, setLoadingBoxscore] = useState(false)
  const [loadingPbp, setLoadingPbp] = useState(false)
  const [loadingInfo, setLoadingInfo] = useState(false)
  // Two defects fixed here on 2026-08-25, both of which render a tab permanently
  // EMPTY rather than raising anything:
  //
  // 1. The latch was keyed on the tab alone. Next.js reuses this component across
  //    `/game/[league]/[gameId]` navigations, so moving from one game to another
  //    kept the previous game's `{boxscore: true}` and the new game never fetched.
  //    The key now carries the game identity, so a different game is a different
  //    latch and old entries simply stop matching.
  // 2. The latch was set BEFORE the await resolved and nothing caught a rejection,
  //    so one failed request marked the tab loaded forever. It now un-latches on
  //    failure, which makes leaving the tab and returning a real retry.
  const [tabLoaded, setTabLoaded] = useState<Record<string, boolean>>({})

  const fetchTab = useCallback(async (tab: Tab) => {
    if (!league || !gameId) return
    const key = `${league.toLowerCase()}:${gameId}:${tab}`
    if (tabLoaded[key]) return

    setTabLoaded(prev => ({ ...prev, [key]: true }))
    const unlatch = () => setTabLoaded(prev => {
      const next = { ...prev }
      delete next[key]
      return next
    })
    const lg = league.toLowerCase()

    if (tab === 'boxscore') {
      setLoadingBoxscore(true)
      try {
        const d = await SportsService.getBoxscore(league, gameId)
        if (isSoccer(lg)) {
          setSoccerBoxscore(d as SoccerBoxScoreData)
        } else {
          setBoxscore(d as BoxScoreData)
        }
      } catch {
        unlatch()
      } finally {
        setLoadingBoxscore(false)
      }
    } else if (tab === 'playbyplay') {
      setLoadingPbp(true)
      try {
        const d = await SportsService.getPlayByPlay(league, gameId)
        if (isSoccer(lg)) {
          setSoccerPbp(d as SoccerPbPData)
        } else {
          setPbp(d as PbPData)
        }
      } catch {
        unlatch()
      } finally {
        setLoadingPbp(false)
      }
    } else if (tab === 'info') {
      setLoadingInfo(true)
      try {
        const d = await SportsService.getGameInfo(league, gameId)
        setGameInfo(d as GameInfoData)
      } catch {
        unlatch()
      } finally {
        setLoadingInfo(false)
      }
    }
  }, [league, gameId, tabLoaded])

  return { boxscore, soccerBoxscore, pbp, soccerPbp, gameInfo,
           loadingBoxscore, loadingPbp, loadingInfo, fetchTab }
}

export default function GameDetailPage() {
  const router = useRouter()
  const { league, gameId } = router.query as { league?: string; gameId?: string }
  const [detail, setDetail] = useState<GameDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState<Tab>('props')

  useEffect(() => {
    setTab('props')
  }, [league, gameId])

  const lg = (league || '').toLowerCase()
  const showTabs = hasGameTabs(lg)
  // WC and Leagues Cup get an extra "From the Booth" tab for the live broadcast
  // reads — dev only, behind SHOW_BOOTH. Production does not run the broadcast
  // capture the tab reads from, so there it would open onto nothing.
  const showBooth = SHOW_BOOTH && (lg === 'wc' || lg === 'lcup')
  const recap = useRecap(lg === 'nfl' && isFinalState(detail?.state) ? gameId : undefined)
  const feed = useHighlights(lg === 'nfl' && (recap || tab === 'highlights' || tab === 'playbyplay') ? gameId : undefined,
    detail?.state === 'in')
  const clipCount = (feed?.clips.length || 0) + (selections[gameId]?.length || 0)
  const tabDefs = lg === 'nfl'
    ? [...TAB_DEFS.slice(0, 3), { key: 'highlights' as Tab, label: clipCount ? `Highlights (${clipCount})` : 'Highlights' }, ...TAB_DEFS.slice(3)]
    : showBooth ? [...TAB_DEFS, { key: 'booth' as Tab, label: 'From the Booth' }] : TAB_DEFS
  const usesDetail = usesDetailEndpoint(lg)
  const usesPerTab = usesPerTabEndpoints(lg)

  // Per-tab data
  const tabData = useTabData(league, gameId, !usesDetail)

  // ONE props fetch for the page. Both the "What decided it" panel and the Props tab
  // are views over the same response — fetching per component downloaded it twice.
  const [previewContext, setPreviewContext] = useState<{ key: string; lines: string[] }>()
  const phase = (detail?.state || '').toLowerCase()
  const gameProps = useGameProps(loading ? undefined : league, gameId, isFinalState(phase))

  // Fetch detail (NBA/NHL path) or minimal context (other leagues)
  useEffect(() => {
    if (!league || !gameId) return
    let active = true
    setDetail(null)
    ;(async () => {
      setLoading(true)
      if (usesDetail) {
        const d = await SportsService.getGameDetail(league, gameId)
        if (active) setDetail(d)
      } else {
        // For per-tab leagues, just get minimal context from detail endpoint (strength records)
        const d = await SportsService.getGameDetail(league, gameId)
        if (active) setDetail(d)
      }
      if (active) setLoading(false)
    })()
    return () => { active = false }
  }, [league, gameId])

  // Keep the detail header current across scheduled → live → final. A page
  // opened before kickoff must keep checking so it can begin showing the
  // period, then stop once the publisher says the game is over.
  useEffect(() => {
    const state = (detail?.state || '').toLowerCase()
    if (!league || !gameId || !detail || ['post', 'final', 'completed'].includes(state)) return
    let alive = true
    const refresh = async () => {
      const next = await SportsService.getGameDetail(league, gameId)
      if (alive && next) setDetail(next)
    }
    const timer = setInterval(refresh, LIVE_DETAIL_POLL_MS)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [league, gameId, detail?.state, detail?.start_time])

  // Lazy-fetch tab data on first open for per-tab leagues
  useEffect(() => {
    if (usesPerTab && showTabs) {
      tabData.fetchTab(tab)
    }
  }, [tab, usesPerTab, showTabs, tabData.fetchTab])

  // Show the final score when the game is over, the live score while in progress.
  const displayScore = useMemo(() => detail?.final_score ?? detail?.live_score ?? null, [detail])
  const gameState = detail?.state ?? null
  const ctx = detail?.context
  // Snapshot context can contain full names instead of team codes.
  const teamCode = (team?: string) => team && (detail?.strength?.[team]?.abbrev || team)
  const radio = phase === 'in' || phase === 'pre'
    ? audioForGame(lg, teamCode(ctx?.home_team), teamCode(ctx?.away_team))[0] : undefined
  const blackout = useRadioBlackout(gameId, !!radio && phase === 'in' && (lg === 'nba' || lg === 'mlb'))
  const videos = useNhlGoals(isNHL(lg) && detail?.game_id === gameId && (phase === 'in' || isFinalState(phase))
    ? detail.start_time : undefined, teamCode(ctx?.home_team), teamCode(ctx?.away_team), phase === 'in')
  const goals = isNHL(lg) && process.env.NODE_ENV !== 'development' ? detail?.goal_clips : undefined

  useEffect(() => {
    if (loading || !detail || window.location.hash !== '#props') return
    const target = document.getElementById('props')
    if (!target) return
    const scroll = () => target.scrollIntoView({ block: 'start' })
    scroll()
    // The async lead and recap can shift the anchor after Next's initial scroll.
    const observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(scroll) : null
    if (target.parentElement) observer?.observe(target.parentElement)
    const stop = () => observer?.disconnect()
    const timer = window.setTimeout(stop, 4000)
    const events = ['wheel', 'touchstart', 'pointerdown', 'keydown']
    events.forEach(e => window.addEventListener(e, stop, { once: true }))
    return () => {
      stop()
      window.clearTimeout(timer)
      events.forEach(e => window.removeEventListener(e, stop))
    }
  }, [loading, league, gameId, showTabs, !!detail])

  // No page-level wrapper: Layout provides bg-ink-900 + max-w-6xl main + padding
  if (loading) return <div className="max-w-4xl mx-auto animate-pulse space-y-3"><div className="h-28 bg-zinc-800 rounded-2xl"/><div className="h-64 bg-zinc-800 rounded-xl"/></div>

  // League not supported at all
  if (!detail && !loading) {
    return (
      <div className="max-w-4xl mx-auto space-y-5">
        <div className="flex items-center gap-3">
          <button onClick={() => router.back()} className="text-zinc-500 hover:text-white transition-colors text-sm">← Back</button>
          <span className="text-[10px] uppercase tracking-widest text-zinc-500 bg-zinc-900 px-2 py-0.5 rounded">{lg.toUpperCase()}</span>
        </div>
        <p className="text-zinc-500 text-center py-8">Game data not available.</p>
      </div>
    )
  }

  // Which club (if either) has a verified English radio stream — null hides the player.
  // TEAM_RADIO is an MLS-only map keyed by bare abbreviation ("TOR", "MIA", "CHI",
  // "DC", "COL", "SD", "SEA", ...), and those codes collide with other leagues'
  // team abbreviations. Calling this unconditionally sent an NBA Raptors or NHL
  // Maple Leafs page to Toronto FC's soccer radio stream, and a Heat/Marlins/Dolphins
  // page to Inter Miami's — found 2026-08-30 sweeping NBA/NHL game pages. Scope the
  // lookup to the leagues the map actually covers (mls, lcup — see lib/radio.ts).
  const radioMatch = isSoccer(lg) ? radioForMatchup(ctx?.home_team, ctx?.away_team) : null
  const sHome = detail?.strength ? detail.strength[ctx?.home_team || ''] : undefined
  const sAway = detail?.strength ? detail.strength[ctx?.away_team || ''] : undefined
  const homeRecord = sHome ? `${sHome.wins}-${sHome.losses}` : ''
  const awayRecord = sAway ? `${sAway.wins}-${sAway.losses}` : ''
  const nhlFinal = isNHL(lg) && detail?.game_id === gameId && ctx && detail.final_score && isFinalState(phase)
    ? detail : null

  // A finished NFL game opens on its recap, so the settled lines move into the Props tab and
  // the written story goes below the tabs.
  const story = league && gameId && (lg === 'wc'
    ? <WCContext gameId={gameId} />
    : <GameStory key={lg + gameId + phase} league={league} gameId={gameId} phase={phase} archiveOnly={!!nhlFinal}
        fallback={previewContext?.key === `${league}/${gameId}` ? previewContext.lines : undefined} />)
  const sharedLead = router.query.story === 'lead' && !router.asPath.endsWith('#props')
  const decided = league && gameId && isFinalState(phase) && (
    <WhatDecidedIt leaders={gameProps.leaders} settledLines={gameProps.settledLines} />
  )

  return (
    <div className={`${recap ? 'max-w-6xl' : 'max-w-4xl'} mx-auto space-y-5`}>

      {/* Back + league badge */}
      <div className="flex items-center gap-3">
        <button onClick={() => router.back()} className="text-zinc-500 hover:text-white transition-colors text-sm">← Back</button>
        <span className="text-[10px] uppercase tracking-widest text-zinc-500 bg-zinc-900 px-2 py-0.5 rounded">{detail?.league || lg.toUpperCase()}</span>
      </div>

      {/* Score strip */}
      <ScoreStrip
        ctx={ctx || null} score={displayScore} state={gameState}
        league={detail?.league || lg} period={detail?.period} clock={detail?.clock}
        statusDetail={detail?.status_detail} startTime={detail?.start_time}
        isPreseason={isPreseasonGame(detail)}
        homeName={sHome?.name || ctx?.home_team || ''}
        awayName={sAway?.name || ctx?.away_team || ''}
        homeRecord={homeRecord} awayRecord={awayRecord}
      />

      {radio && (
        <div id="game-radio" className="flex justify-center">
          <GameRadioButton key={gameId + ':' + radio.stream} src={radio.stream} team={radio.team}
            station={radio.display} live={phase === 'in'} blackout={blackout} />
        </div>
      )}
      {/* Live audio: per-team English radio, sourced from data/radio-mls.json
          (verified streams only) and relayed to MP3 by /api/stream/<key>.
          Renders only when one of the two clubs has a verified station —
          an unverified stream is never offered. */}
      {lg === 'wc' ? <ListenLive /> : lg === 'lcup' && radioMatch ? (
        <ListenLive streamUrl={radioMatch.streamUrl} streamPageUrl={LCUP_PAGE} label={RADIO_LABELS[radioMatch.key] || 'English radio (free)'} />
      ) : null}
      {/* The pregame story lead: one verified comparison beside one featured prop
          (docs/STRATEGY-pregame-stories.md). Self-hides when no verified lead exists;
          ?story=lead (the shared link) scrolls to it. A finished NFL game opens on its recap
          instead, so there only the shared link shows it, above the recap. */}
      {league && gameId && (recap === null || sharedLead) && (
        <GameStoryLead key={lg + gameId} league={league} gameId={gameId} state={phase}
          tick={displayScore ? String(displayScore.away) + '-' + displayScore.home : ''}
          requestedCard={sharedLead && typeof router.query.card === 'string' ? router.query.card : undefined}
          focus={sharedLead} onContext={setPreviewContext} />
      )}
      {recap === undefined && <div className="aspect-[1.85] animate-pulse rounded-xl bg-zinc-800 lg:w-2/3" />}
      {recap && (
        <GameRecap gameId={gameId} recap={recap} props={gameProps} clips={feed?.clips || []}
          posts={selections[gameId] || []} onAllClips={() => {
            setTab('highlights')
            document.getElementById('props')?.scrollIntoView()
          }} />
      )}
      {lg === 'nfl' && gameId === '401873155' && (
        <section aria-label="Playing Hurt collectible" className="mx-auto w-full max-w-lg overflow-hidden rounded-xl bg-zinc-950 text-white">
          <div className="p-4">
            <p className="text-xs font-bold uppercase tracking-widest text-sky-400">Playing Hurt / 001</p>
            <h2 className="mt-1 text-2xl font-bold italic">The Broken Rib Game</h2>
            <p className="mt-2 text-sm">Amon-Ra St. Brown was listed as questionable with a broken rib. He was active for Monday night against the Giants.</p>
          </div>
          <img src="/collectibles/playing-hurt/001/pregame.webp" width="610" height="432" className="block h-auto w-full"
            alt="Amon-Ra St. Brown with an illustrated X-ray effect and a locked collectible preview" />
          <details className="p-4">
            <summary className="cursor-pointer py-2 font-semibold text-sky-400">Preview collectible</summary>
            <img src="/collectibles/playing-hurt/001/card.webp" width="556" height="790" loading="lazy" className="mt-3 block h-auto w-full"
              alt="Playing Hurt 001, Amon-Ra St. Brown, Giants at Lions, December 28, 2026" />
          </details>
          <p className="px-4 pb-4 text-xs text-zinc-400">Concept art. The X-ray illustrates the injury. The exact fracture location is unconfirmed.</p>
        </section>
      )}
      {nhlFinal && (process.env.NODE_ENV === 'development' ? story
        : <NhlPostgameSummary detail={nhlFinal} homeName={sHome?.name || ctx.home_team} awayName={sAway?.name || ctx.away_team} />)}
      <NhlGoalReplays key={gameId} videos={videos} />
      {!!goals?.length && (
        <section aria-label="NHL goal videos" className="flex gap-3 overflow-x-auto pb-1">
          {goals.map(clip => (
            <a key={clip.id} href={clip.url} target="_blank" rel="noopener noreferrer" onClick={stopGameRadio}
              className="flex shrink-0 items-center gap-3 w-64 max-w-full text-sm font-semibold hover:text-emerald-400">
              <span aria-hidden className="rounded-full bg-zinc-800 px-3 py-2 text-emerald-400">▶</span>
              <span>{clip.title}<span className="block text-xs text-zinc-400">Watch on ESPN ↗</span></span>
            </a>
          ))}
        </section>
      )}
      {/* Game context: WC gets the broadcast+market+form summary; others the AI matchup story */}
      {recap === null && !nhlFinal && story}

      {/* The settled lines that moved furthest past their own number — the "leaders"
          slot on a finished game, self-hides until anything has settled. */}
      {recap === null && decided}

      {/* Tab gating: supported leagues get tabs; others get "not available" */}
      {showTabs ? (
        <>
          <div id="props" className="scroll-mt-20"><TabBar active={tab} onChange={setTab} tabs={tabDefs} /></div>

          {/* Tab content card */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 sm:p-6">
            {lg === 'nfl' && tab === 'highlights' && <Highlights feed={feed} />}
            {tab === 'boxscore' && (
              usesDetail ? (
                // NBA/NHL: existing detail path
                isNBA(lg) ? <NBABoxScore stats={detail?.team_stats || []} />
                : isNHL(lg) ? <NHLBoxScore stats={detail?.team_stats || []} />
                : <p className="text-zinc-500 text-sm">No box score data.</p>
              ) : usesPerTab ? (
                tabData.loadingBoxscore ? (
                  <BoxScoreSkeleton league={lg} />
                ) : isSoccer(lg) ? (
                  tabData.soccerBoxscore ? (
                    <SoccerBoxScore data={tabData.soccerBoxscore} />
                  ) : (
                    <div className="text-zinc-500 text-sm text-center py-12">Box score available at kickoff.</div>
                  )
                ) : tabData.boxscore ? (
                  isMLB(lg) ? <MLBBoxScore data={tabData.boxscore} />
                  : (isNFL(lg) || isNCAAF(lg)) ? <NFLBoxScore data={tabData.boxscore} />
                  : <p className="text-zinc-500 text-sm">No box score data.</p>
                ) : (
                  <p className="text-zinc-500 text-sm">No box score data.</p>
                )
              ) : (
                <p className="text-zinc-500 text-sm">No box score data.</p>
              )
            )}

            {tab === 'playbyplay' && (
              usesDetail ? (
                // NBA/NHL: legacy detail path
                <PlayByPlay
                  legacyPlays={detail?.scoring_plays || []} clips={goals} videos={videos}
                  homeTeam={ctx?.home_team || ''}
                  awayTeam={ctx?.away_team || ''}
                />
              ) : usesPerTab ? (
                tabData.loadingPbp ? (
                  <PbPSkeleton league={lg} />
                ) : isSoccer(lg) ? (
                  <PlayByPlay soccerData={tabData.soccerPbp || undefined} />
                ) : (
                  <PlayByPlay data={tabData.pbp || undefined} clips={feed?.clips} />
                )
              ) : (
                <p className="text-zinc-500 text-sm">No play-by-play data.</p>
              )
            )}

            {tab === 'info' && (
              usesDetail ? (
                // NBA/NHL: existing info
                <GameInfo ctx={ctx || null} homeStrength={sHome} awayStrength={sAway} />
              ) : usesPerTab ? (
                tabData.loadingInfo ? (
                  <InfoSkeleton />
                ) : (
                  <GameInfo ctx={ctx || null} homeStrength={sHome} awayStrength={sAway} extraInfo={tabData.gameInfo} />
                )
              ) : (
                <GameInfo ctx={ctx || null} homeStrength={sHome} awayStrength={sAway} />
              )
            )}

            {tab === 'props' && recap && decided}
            {tab === 'props' && league && gameId && (
              <GameProps
                league={league} players={gameProps.players}
                settledLines={gameProps.settledLines} edgeLabel={gameProps.edgeLabel}
                loading={gameProps.loading} inTab
              />
            )}

            {/* Gated on showBooth too, not just the tab list: hiding a tab does
                not unreach it — `tab` is state, and a stale value or a restored
                one would render the feed with no tab visible above it. */}
            {showBooth && tab === 'booth' && gameId && (
              <BoothFeed
                gameId={gameId}
                contextLeague={lg === 'lcup' ? 'lcup' : 'wc'}
                streamUrl={lg === 'lcup' ? '/api/stream/lcup' : undefined}
                streamPageUrl={lg === 'lcup' ? LCUP_PAGE : undefined}
                streamLabel={lg === 'lcup' ? 'ESPN 106.3 West Palm · English radio (free)' : undefined}
              />
            )}
          </div>
          {recap && story}
        </>
      ) : (
        <>
          {/* Leagues without detail tabs retain the existing standalone props surface. */}
          {league && gameId && (
            <div id="props" className="scroll-mt-20"><GameProps
              league={league} players={gameProps.players}
              settledLines={gameProps.settledLines} edgeLabel={gameProps.edgeLabel}
              loading={gameProps.loading}
            /></div>
          )}
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-12 text-center">
            <p className="text-zinc-500 text-sm">Detailed stats aren&apos;t available for this sport yet.</p>
            <p className="text-zinc-600 text-xs mt-2">Check back for future updates.</p>
          </div>
        </>
      )}
    </div>
  )
}
