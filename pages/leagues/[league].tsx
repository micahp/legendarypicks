import Head from 'next/head'
import { useEffect } from 'react'
import LeagueSwitcher from '../../components/Leagues/LeagueSwitcher'
import ScheduleTab from '../../components/Leagues/ScheduleTab'
import StandingsTab from '../../components/Leagues/StandingsTab'
import StatsTab from '../../components/Leagues/StatsTab'
import UfcRankingsTab from '../../components/Leagues/UfcRankingsTab'
import PredictTab from '../../components/Leagues/PredictTab'
import UfcOptimizerTab from '../../components/Leagues/UfcOptimizerTab'
import NflCampHero from '../../components/Leagues/NflCampHero'
import NflOffseasonMovers from '../../components/Leagues/NflOffseasonMovers'
import NflMockDraftCard from '../../components/Leagues/NflMockDraftCard'
import NflDraftBoardSurface from '../../components/Leagues/NflDraftBoardSurface'
import NflFantasyRankings from '../../components/Leagues/NflFantasyRankings'
import NflScheduleTab from '../../components/Leagues/NflScheduleTab'
import NflModelTab from '../../components/Leagues/NflModelTab'
import NflPlayoffOddsTab from '../../components/Leagues/NflPlayoffOddsTab'
import ComingSoonModelTab from '../../components/Leagues/ComingSoonModelTab';
import FbsModelTab from '../../components/Leagues/FbsModelTab';
import NbaModelTab from '../../components/Leagues/NbaModelTab';
import PlayoffTrackerTab from '../../components/Leagues/PlayoffTrackerTab';
import CfbPlayoffTrackerTab from '../../components/Leagues/CfbPlayoffTrackerTab';
import NhlModelTab from '../../components/Leagues/NhlModelTab';
import { useLeagueRouteState } from '../../components/Leagues/hooks/useLeagueRouteState'
import { useScheduleData } from '../../components/Leagues/hooks/useScheduleData'
import { useScheduleAutoDate } from '../../components/Leagues/hooks/useScheduleAutoDate'
import { useScheduleNavigation } from '../../components/Leagues/hooks/useScheduleNavigation'
import { useFootballScheduleWeeks } from '../../components/Leagues/hooks/useNflScheduleWeeks'
import { useStandingsData } from '../../components/Leagues/hooks/useStandingsData'
import { useStatsData } from '../../components/Leagues/hooks/useStatsData'
import { useUfcRankingsData } from '../../components/Leagues/hooks/useUfcRankingsData'
import { useUfcPredictData } from '../../components/Leagues/hooks/useUfcPredictData'
import { useNflSeasonContext } from '../../components/Leagues/hooks/useNflSeasonContext'
import { useNflTransactions } from '../../components/Leagues/hooks/useNflTransactions'
import {
  LEAGUE_NAMES,
  leagueLabel,
  localToday,
} from '../../components/Leagues/presentation'
import SportIcon from '../../components/SportIcon'
import { useCoverage } from '../../components/Leagues/hooks/useCoverage'
import NewsTab from '../../components/Leagues/NewsTab'
import { useNewsData } from '../../components/Leagues/hooks/useNewsData'
import SeasonAvailabilityNote from '../../components/Leagues/SeasonAvailabilityNote'
import { useLeagueReadiness } from '../../components/Leagues/hooks/useLeagueReadiness'
import type { HubTab } from '../../components/Leagues/types'

import NbaForYou from '../../components/Leagues/NbaForYou'

const TAB_LABELS: Record<HubTab, string> = {
  'for-you': 'For You',
  camp: 'Home',
  standings: 'Standings',
  stats: 'Stats',
  schedule: 'Schedule',
  model: 'Model',
  'playoff-odds': 'Playoff Odds',
  'playoff-tracker': 'Playoff Race',
  'cfb-playoff': 'Bracket',
  news: 'News',
  rankings: 'Rankings',
  predict: 'Predict',
  optimizer: 'Optimizer',
}

export default function LeagueHubPage() {
  const route = useLeagueRouteState()
  const isNFL = route.league === 'nfl'
  const weekLeague = route.league === 'nfl' || route.league === 'ncaaf'
  const standings = useStandingsData(route.league, route.isWorldCup, route.isUFC)
  // Fetched only while the tab is open — the hub already loads standings,
  // leaders and team aggregates on mount without anyone asking for them.
  const news = useNewsData(route.league, route.activeTab === 'news')
  const stats = useStatsData({
    league: route.league,
    activeTab: route.activeTab,
    isWorldCup: route.isWorldCup,
    isUFC: route.isUFC,
    supportsTeamStats: route.supportsTeamStats,
  })
  const readiness = useLeagueReadiness(
    route.league,
    route.league === 'nhl' && route.activeTab === 'stats',
  )
  const schedule = useScheduleData(
    weekLeague ? '' : route.league,
    route.activeTab,
    route.scheduleDate,
  )

  // Auto-resolve schedule date when today is empty, intent is 'default',
  // and Schedule tab is active. resolutionKey prevents stale cross-league results.
  const autoDate = useScheduleAutoDate(
    !weekLeague && route.activeTab === 'schedule',
    route.league,
    route.scheduleDate,
    schedule.games.length,
    schedule.loading,
    schedule.error,
    route.dateIntent,
  )

  // When auto-resolve picks a date, apply it — only if still on schedule tab
  // with default intent and the resolution matches current league+anchor.
  useEffect(() => {
    const currentKey = `${route.league}:${route.scheduleDate}`
    if (
      route.activeTab === 'schedule' &&
      route.dateIntent === 'default' &&
      autoDate.resolved &&
      autoDate.resolvedDate &&
      autoDate.resolutionKey === currentKey &&
      autoDate.resolvedDate !== route.scheduleDate
    ) {
      route.resolveScheduleDate(autoDate.resolvedDate)
    }
  }, [
    route.activeTab,
    route.dateIntent,
    route.league,
    route.scheduleDate,
    autoDate.resolved,
    autoDate.resolvedDate,
    autoDate.resolutionKey,
  ])

  // Explanation only shows for auto intent, cleared on user action
  const displayExplanation = route.dateIntent === 'auto' ? autoDate.explanation : null

  const seasonContext = useNflSeasonContext(isNFL && route.activeTab === 'camp')
  const inRegularSeason = isNFL && seasonContext.data?.phase === 'regular_season'
  const transactions = useNflTransactions(isNFL && route.activeTab === 'camp' && !inRegularSeason)
  // Resolve prev/next game dates only for date-based leagues.
  const nav = useScheduleNavigation(weekLeague || route.activeTab !== 'schedule', route.league, route.scheduleDate)

  const handleGoPrev = () => {
    if (nav.prevDate) route.selectScheduleDate(nav.prevDate)
  }
  const handleGoNext = () => {
    if (nav.nextDate) route.selectScheduleDate(nav.nextDate)
  }

  // ── NFL/NCAAF weekly schedule ──
  const footballSchedule = useFootballScheduleWeeks(
    route.league === 'ncaaf' ? 'ncaaf' : 'nfl',
    weekLeague && route.activeTab === 'schedule',
    route.scheduleWeek || null,
  )

  // Canonicalize football URL when week differs from resolved selection.
  useEffect(() => {
    if (!weekLeague || route.activeTab !== 'schedule') return
    if (footballSchedule.catalogLoading) return
    if (!footballSchedule.selectedKey) return
    // Canonicalize if URL week is empty OR differs from catalog resolution
    if (route.scheduleWeek !== footballSchedule.selectedKey) {
      route.canonicalizeScheduleWeek(footballSchedule.selectedKey)
    }
  }, [weekLeague, route.activeTab, route.scheduleWeek, footballSchedule.selectedKey, footballSchedule.catalogLoading])
  const ufc = useUfcRankingsData(route.isUFC, route.league)
  const predict = useUfcPredictData(route.isUFC, route.activeTab)

  if (!route.league) return <LeagueHubSkeleton />

  const leagueName = LEAGUE_NAMES[route.league] || route.league.toUpperCase()

  return (
    <>
      <Head>
        <title>{leagueName} — Legendary Picks</title>
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@24,400,0,0&display=block&icon_names=neurology"
        />
      </Head>

      <div className="space-y-4">
        <LeagueSwitcher activeLeague={route.league} />
        <div className="flex items-center gap-3">
          <SportIcon league={route.league} className="h-6 w-6 shrink-0 text-zinc-100" />
          <h1 className="text-3xl font-extrabold tracking-tight">{leagueName}{route.activeTab === 'for-you' ? ' For You' : ''}</h1>
        </div>
        {route.league === 'ncaaf' && (
          <a href="/brackets" className="inline-block text-sm font-semibold text-emerald-400">College Football Playoff Bracket Challenge →</a>
        )}
        {!route.offerable && !route.coverageLoading ? (
          <LeagueUnavailable league={route.league} />
        ) : (
        <>
        <HubTabs
          tabs={route.validTabs}
          activeTab={route.activeTab}
          onSelect={route.selectTab}
          labels={TAB_LABELS}
        />

        {route.league === 'nba' && route.activeTab === 'for-you' && <NbaForYou />}

        {/* ── NFL Camp-mode default ── */}
        {route.activeTab === 'camp' && (
          inRegularSeason ? <NflFantasyRankings /> : <div className="space-y-6">
            <NflCampHero
              data={seasonContext.data}
              loading={seasonContext.loading}
              error={seasonContext.error}
            />
            <NflMockDraftCard />
            <NflOffseasonMovers
              data={transactions.data}
              loading={transactions.loading}
              error={transactions.error}
            />
            <NflDraftBoardSurface />
          </div>
        )}

        {route.activeTab === 'standings' && (
          <StandingsTab
            error={standings.error}
            loading={standings.loading}
            isWorldCup={route.isWorldCup}
            knockout={standings.knockout}
            groups={standings.groups}
            teams={standings.teams}
            season={standings.season}
            availableSeasons={standings.availableSeasons}
            onSelectSeason={standings.selectSeason}
            leagueName={leagueName}
            league={route.league}
          />
        )}

        {route.activeTab === 'stats' && (
          <div className="space-y-4">
            <SeasonAvailabilityNote league={route.league} readiness={readiness} />
            <StatsTab
              league={route.league}
              leagueName={leagueName}
              supportsTeamStats={route.supportsTeamStats}
              subView={stats.subView}
              mlbType={stats.mlbType}
              leaders={stats.leaders}
              playerLoading={stats.playerLoading}
              playerError={stats.playerError}
              playerFilterError={stats.playerFilterError}
              teamAggregates={stats.teamAggregates}
              teamLoading={stats.teamLoading}
              teamError={stats.teamError}
              teamCategory={stats.teamCategory}
              onSelectSubView={stats.selectSubView}
              onSelectMlbType={stats.selectMlbType}
              onSelectSeason={stats.selectSeason}
              onSelectStatCategory={stats.selectStatCategory}
              onSelectSortMetric={stats.selectSortMetric}
              onResetFilters={stats.resetStatsFilters}
              onSelectTeamCategory={stats.selectTeamCategory}
            />
          </div>
        )}

        {route.activeTab === 'schedule' && weekLeague && (
          <NflScheduleTab
            selectedKey={footballSchedule.selectedKey}
            weekEntry={footballSchedule.weekEntry}
            phaseLabel={footballSchedule.phaseLabel}
            phases={footballSchedule.catalog?.phases.map(p => ({ season_type: p.season_type, label: p.label })) || []}
            weeksInPhase={footballSchedule.catalog?.weeks || []}
            prevWeekKey={footballSchedule.prevWeekKey}
            nextWeekKey={footballSchedule.nextWeekKey}
            dateGroups={footballSchedule.dateGroups}
            games={footballSchedule.games}
            gamesLoading={footballSchedule.gamesLoading}
            gamesError={footballSchedule.gamesError}
            unreadDays={footballSchedule.unreadDays}
            catalogLoading={footballSchedule.catalogLoading}
            catalogError={footballSchedule.catalogError}
            onSelectWeek={route.selectScheduleWeek}
          />
        )}

        {route.activeTab === 'schedule' && !weekLeague && (
          <ScheduleTab
            scheduleDate={route.scheduleDate}
            formattedDate={schedule.formattedDate}
            isToday={schedule.isToday}
            isUFC={route.isUFC}
            leagueName={leagueName}
            games={schedule.games}
            groups={schedule.groups}
            loading={schedule.loading}
            error={schedule.error}
            explanation={displayExplanation}
            prevDate={nav.prevDate}
            nextDate={nav.nextDate}
            onGoPrev={handleGoPrev}
            onGoNext={handleGoNext}
            onSelectDate={route.selectScheduleDate}
            today={localToday}
          />
        )}

        {route.activeTab === 'model' && isNFL && <NflModelTab />}
        {route.activeTab === 'playoff-odds' && isNFL && <NflPlayoffOddsTab showIntro={false} />}
        {route.activeTab === 'playoff-tracker' && route.league === 'ncaaf' && <PlayoffTrackerTab />}
        {route.activeTab === 'cfb-playoff' && route.league === 'ncaaf' && <CfbPlayoffTrackerTab />}
        {route.activeTab === 'model' && route.league === 'nhl' && <NhlModelTab />}
        {route.activeTab === 'model' && route.league === 'ncaaf' && <FbsModelTab />}
        {route.activeTab === 'model' && route.league === 'nba' && <NbaModelTab />}
        {route.activeTab === 'model' && ['mlb', 'ufc'].includes(route.league) && <ComingSoonModelTab />}

        {route.activeTab === 'news' && (
          <NewsTab
            league={route.league}
            news={news.news}
            loading={news.loading}
            error={news.error}
          />
        )}

        {route.activeTab === 'rankings' && (
          <UfcRankingsTab
            rankings={ufc.rankings}
            loading={ufc.loading}
            error={ufc.error}
          />
        )}

        {route.activeTab === 'predict' && (
          <PredictTab
            league={route.league}
            fights={predict.fights}
            myPicks={predict.myPicks}
            record={predict.record}
            crowd={predict.crowd}
            loading={predict.loading}
            error={predict.error}
            actionError={predict.actionError}
            submittingKey={predict.submittingKey}
            onSubmitPick={predict.submitPick}
          />
        )}

        {route.activeTab === 'optimizer' && route.isUFC && (
          <UfcOptimizerTab />
        )}
        </>
        )}
      </div>
    </>
  )
}

function LeagueHubSkeleton() {
  return (
    <div className="space-y-3 animate-pulse">
      <div className="h-8 bg-zinc-800 rounded w-48" />
      <div className="h-10 bg-zinc-800 rounded" />
    </div>
  )
}

/**
 * What a league we cannot vouch for renders instead of a hub full of numbers.
 *
 * Deliberately quiet. Per honest-data-ui §4 and contract §2, our own gap is not
 * information about the sport, and the amber accent belongs to player absence — the
 * thing the product exists to show. Dressing our gaps in the same colour trains people
 * to discount the accent that carries the thesis.
 */
// There was a `SeasonInProgressNote` here that printed
// `2026 season in progress — checked through 2026-08-02 · 1682 games`.
// It is gone on purpose. Coverage still GATES what the hub offers — `useCoverage`
// and `LeagueUnavailable` below are untouched — but how thoroughly we checked our
// own ingest is our problem, not a line of copy above a leaderboard.

function LeagueUnavailable({ league }: { league: string }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/40 px-4 py-8 text-center">
      <p className="text-sm text-zinc-400">
        {leagueLabel(league)} isn&apos;t available yet.
      </p>
      <p className="mt-1 text-xs text-zinc-600">
        We only show a season once every game in it has been checked against the source.
      </p>
    </div>
  )
}

function HubTabs({
  tabs,
  activeTab,
  onSelect,
  labels,
}: {
  tabs: HubTab[]
  activeTab: HubTab
  onSelect: (tab: HubTab) => void
  labels: Record<HubTab, string>
}) {
  const orderedTabs: HubTab[] = tabs.includes('model') && !tabs.includes('for-you')
    ? ['model', ...tabs.filter(tab => tab !== 'model')]
    : tabs

  return (
    // `overflow-x-auto` alone makes the box scrollable on BOTH axes, and the buttons'
    // `-mb-px` against a `border-b-2` leaves it about a pixel of vertical overflow —
    // enough that the strip drags up and down under a thumb. Pin the y axis.
    <div className="flex gap-0 overflow-x-auto overflow-y-hidden border-b border-zinc-800 -mx-4 px-4 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {orderedTabs.map(tab => (
        <button
          key={tab}
          type="button"
          onClick={() => onSelect(tab)}
          className={`px-4 py-3 text-sm font-medium whitespace-nowrap transition-colors border-b-2 -mb-px ${
            activeTab === tab
              ? 'border-emerald-500 text-white'
              : 'border-transparent text-zinc-500 hover:text-zinc-300'
          }`}
        >
          {labels[tab]}
        </button>
      ))}
    </div>
  )
}
