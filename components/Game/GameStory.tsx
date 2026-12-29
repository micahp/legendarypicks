import { useState, useEffect } from 'react'
import type { GameDetail, ScoringPlay } from './types'

// Module-level cache of resolved stories, keyed by league/gameId. The page renders
// <GameStory> in two layout branches and moves through loading/hydration states, so the
// component remounts a few times per view. Without this, every remount refetched and
// replayed the shimmer→content (the "flicker"). We cache only NON-null results: a null
// (story still generating) stays uncached so a later mount retries.
type StoryData = { archived: boolean; localFinal: boolean; story: string; generatedAt: string | null; pregame: { story: string; generated_at: string | null } | null }
const storyCache = new Map<string, StoryData>()

function stamp(iso: string | null | undefined) {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago' }) + ' CT'
}

function goalScorer(play?: ScoringPlay) {
  return play?.play_type === 'Goal' ? play.play_text.match(/^(.+?)\s+Goal\b/)?.[1] : undefined
}

export function NhlPostgameSummary({ detail, homeName, awayName }: {
  detail: GameDetail; homeName: string; awayName: string
}) {
  const score = detail.final_score
  const status = detail.status_detail || ''
  if (!score || /postpon|cancel|suspend|abandon/i.test(status) || score.home === score.away) return null
  const homeWon = score.home > score.away
  const winner = homeWon ? homeName : awayName
  const loser = homeWon ? awayName : homeName
  const winnerCode = homeWon ? detail.context?.home_team : detail.context?.away_team
  const loserCode = homeWon ? detail.context?.away_team : detail.context?.home_team
  const finalScore = `${Math.max(score.home, score.away)}–${Math.min(score.home, score.away)}`
  const shootout = /\bSO\b|shootout/i.test(status)
  const overtime = /\bOT\b|overtime/i.test(status)
  const plays = detail.scoring_plays || []
  const last = plays[plays.length - 1]
  const scorer = goalScorer(last)
  let summary = `${winner} beat ${loser} ${finalScore}${shootout ? ' in a shootout' : overtime ? ' in overtime' : ''}.`
  if (overtime && !shootout && scorer && last.period > 3 && last.team_abbrev === winnerCode &&
    last.home_score === score.home && last.away_score === score.away) {
    const elapsed = /^\d{1,2}:\d{2}$/.test(last.clock) ? ` ${last.clock} into overtime` : ' in overtime'
    summary = `${scorer} scored${elapsed} to give ${winner} a ${finalScore} win over ${loser}.`
    const tyingGoal = plays[plays.length - 2]
    const tiedBy = goalScorer(tyingGoal)
    const tiedAt = Math.min(score.home, score.away)
    if (tiedBy && tyingGoal.period === 3 && tyingGoal.team_abbrev === loserCode &&
      tyingGoal.home_score === tiedAt && tyingGoal.away_score === tiedAt) {
      const time = /^\d{1,2}:\d{2}$/.test(tyingGoal.clock) ? ` at ${tyingGoal.clock} of the third period` : ' in the third period'
      summary += ` ${tiedBy} tied it ${tiedAt}–${tiedAt}${time} to force overtime.`
    }
  }
  return (
    <section aria-label="Postgame summary" className="space-y-1.5">
      <h2 className="text-sm font-semibold text-zinc-100">Postgame summary</h2>
      <p className="text-sm leading-relaxed text-zinc-300">{summary}</p>
    </section>
  )
}

export default function GameStory({ league, gameId, phase, fallback, archiveOnly = false }: {
  league: string; gameId: string; phase?: string; fallback?: string[]; archiveOnly?: boolean
}) {
  const key = `${league}/${gameId}/${phase}/${archiveOnly}`
  const final = ['post', 'final', 'completed'].includes(phase?.toLowerCase() || '')
  // undefined = not loaded yet (show shimmer); string = story; null = fetched, no story.
  const [story, setStory] = useState<StoryData | null | undefined>(() => storyCache.get(key))

  useEffect(() => {
    const hit = storyCache.get(key)
    if (hit !== undefined) { setStory(hit); return }   // cached → no refetch, no flicker
    let alive = true
    fetch(`/api/game/${league}/${gameId}/story`)
      .then(r => r.json())
      .then(d => {
        // A withheld story (its facts changed and it has not been rewritten) arrives as no
        // story at all: the page shows nothing rather than claims we know are out of date.
        const localFinal = d.phase === 'recap' && !!d.generator?.startsWith('postgame-')
        const archived = process.env.NODE_ENV === 'development' && final && d.cached === true &&
          (!d.phase || d.phase === 'recap') && !localFinal
        const show = archiveOnly ? archived
          : final ? d.phase === 'recap' || archived : !(d.phase === 'preview' && phase && phase !== 'pre')
        const s: StoryData | null = d.story && show
          ? { archived, localFinal, story: d.story, generatedAt: d.generated_at || null, pregame: d.pregame || null }
          : null
        // A late box score can enrich a verified score on the next visit.
        if (s && !s.localFinal && phase !== 'pre') storyCache.set(key, s)
        if (alive) setStory(s)
      })
      .catch(() => { if (alive) setStory(null) })
    return () => { alive = false }
  }, [key, league, gameId, phase, final, archiveOnly])

  // Loading: a subdued shimmer bar that mirrors the story's own border-left accent —
  // not a generic spinner. The emerald line is already the story's signature, so we
  // keep it during loading to signal "content coming here."
  if (story === undefined) return (
    <div className="border-l-2 border-emerald-600/40 pl-3 space-y-2 animate-pulse">
      <div className="h-3 bg-zinc-800 rounded w-full" />
      <div className="h-3 bg-zinc-800 rounded w-3/4" />
    </div>
  )

  if (phase === 'pre') {
    const preview = story?.story || fallback?.join(' ')
    if (!preview) return null
    return (
      <section aria-label="Pregame preview" className="rounded-xl bg-zinc-900 p-5 space-y-2">
        <h2 className="text-lg font-bold text-zinc-100">Pregame Preview</h2>
        <p className="text-base leading-relaxed text-zinc-200">{preview}</p>
        {story?.generatedAt && <p className="text-xs text-zinc-400">Updated {stamp(story.generatedAt)}</p>}
      </section>
    )
  }
  if (!story) return null
  if (story.archived) return (
    <section aria-label="Archived write-up" className="space-y-1.5">
      <h2 className="text-sm font-semibold text-zinc-400">Archived write-up</h2>
      <p className="text-sm leading-relaxed text-zinc-300">{story.story}</p>
      {story.generatedAt && <p className="text-[11px] text-zinc-500">Written {stamp(story.generatedAt)}</p>}
    </section>
  )
  return (
    <div className="space-y-1.5">
      <p className="text-sm text-zinc-300 leading-relaxed border-l-2 border-emerald-600/60 pl-3">{story.story}</p>
      {story.generatedAt && <p className="pl-3 text-[11px] text-zinc-500">Updated {stamp(story.generatedAt)}</p>}
      {story.pregame && (
        <details className="pl-3 text-sm text-zinc-400">
          <summary className="cursor-pointer text-xs text-zinc-500">Before the game</summary>
          <p className="mt-1 leading-relaxed">{story.pregame.story}</p>
          {story.pregame.generated_at && <p className="text-[11px] text-zinc-500">Published {stamp(story.pregame.generated_at)}</p>}
        </details>
      )}
    </div>
  )
}
