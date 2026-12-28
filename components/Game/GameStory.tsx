import { useState, useEffect } from 'react'

// Module-level cache of resolved stories, keyed by league/gameId. The page renders
// <GameStory> in two layout branches and moves through loading/hydration states, so the
// component remounts a few times per view. Without this, every remount refetched and
// replayed the shimmer→content (the "flicker"). We cache only NON-null results: a null
// (story still generating) stays uncached so a later mount retries.
type StoryData = { localFinal: boolean; story: string; generatedAt: string | null; pregame: { story: string; generated_at: string | null } | null }
const storyCache = new Map<string, StoryData>()

function stamp(iso: string | null | undefined) {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago' }) + ' CT'
}

export default function GameStory({ league, gameId, phase, fallback }: { league: string; gameId: string; phase?: string; fallback?: string[] }) {
  const key = `${league}/${gameId}/${phase}`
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
        const s: StoryData | null = d.story && !(d.phase === "preview" && phase && phase !== "pre")
          ? { localFinal: d.phase === 'recap' && !!d.generator?.startsWith('postgame-'), story: d.story, generatedAt: d.generated_at || null, pregame: d.pregame || null }
          : null
        // A late box score can enrich a verified score on the next visit.
        if (s && !s.localFinal && phase !== 'pre') storyCache.set(key, s)
        if (alive) setStory(s)
      })
      .catch(() => { if (alive) setStory(null) })
    return () => { alive = false }
  }, [key, league, gameId, phase])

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
  const content = (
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
  if (!story.localFinal && ['post', 'final', 'completed'].includes(phase || '')) return (
    <details>
      <summary className="cursor-pointer text-sm text-zinc-400">Archived game write-up</summary>
      {content}
    </details>
  )
  return content
}
