/**
 * The News page's own league rendering, moved here unchanged so the league hub's
 * News tab is the same component rather than a second design of the same thing.
 *
 * Everything below is lifted verbatim from pages/news.tsx — the flat
 * newest-first list with no layer tags (Micah, 2026-08-08), the conversation
 * cards above it, and the relative-time format. pages/news.tsx now imports from
 * here, so the two surfaces cannot drift.
 */
import { leagueLabel, relativeTime } from './newsLabels'
import { EditorialSection, useEditorialFeed } from './EditorialFeed'
export { LEAGUE_LABELS, leagueLabel, relativeTime } from './newsLabels'

export type NewsItem = {
  id: number
  league: string
  headline: string
  url: string
  source: string
  published: string
  layer: string
  key_player: string | null
}

export type AiNarrative = {
  conv_id: string
  league: string
  title: string
  narrative: string
  fan_voice: string
  paragraph: string
  sources: { headline: string; url: string; source: string; published?: string }[]
  generated_at: string
  // When the card's STORY last moved (newest cited publish time), not when the
  // writer last ran. Dating cards by generation time re-stamped days-old stories
  // on every scheduled run. Falls back to generated_at server-side.
  story_time: string
  source_count: number
}


export type LeagueNews = {
  conversations: AiNarrative[]
  narratives: NewsItem[]
  granular: NewsItem[]
  other: number
}


function uniqueBy<T>(items: T[], key: (item: T) => string | number): T[] {
  const seen = new Set<string | number>()
  return items.filter(item => {
    const value = key(item)
    if (seen.has(value)) return false
    seen.add(value)
    return true
  })
}


// ATP and WTA are classified as separate leagues (see backend/news_classifier.py —
// player-name term lists can't be shared without one tour's headlines winning the
// other's ambiguous matches), but the product surfaces them as one Tennis tab. This
// merges the two feeds so callers with both a `tennis` tab and per-item league tags
// (via `showLeague`) can render one combined, deduped, newest-first feed.
export function combineTennisNews(atp: LeagueNews | null, wta: LeagueNews | null): LeagueNews | null {
  if (!atp && !wta) return null
  const feeds = [atp, wta].filter((feed): feed is LeagueNews => Boolean(feed))
  return {
    conversations: uniqueBy(feeds.flatMap(feed => feed.conversations), item => item.conv_id)
      .sort((a, b) => new Date(b.story_time || b.generated_at).getTime() - new Date(a.story_time || a.generated_at).getTime()),
    narratives: uniqueBy(feeds.flatMap(feed => feed.narratives), item => item.id),
    granular: uniqueBy(feeds.flatMap(feed => feed.granular), item => item.id),
    other: feeds.reduce((total, feed) => total + feed.other, 0),
  }
}


export function NewsCard({ item, showLeague }: { item: NewsItem; showLeague?: boolean }) {
  return (
    <a
      href={item.url}
      target="_blank"
      rel="noopener noreferrer"
      className="block rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2.5 hover:border-zinc-700 hover:bg-zinc-800/60 transition-colors"
    >
      <div className="flex items-start justify-between gap-3">
        <span className="text-sm leading-snug text-zinc-100">
          {showLeague && (
            <span className="mr-2 whitespace-nowrap text-zinc-500">
              {leagueLabel(item.league)}
            </span>
          )}
          {item.headline}
        </span>
      </div>
      <div className="mt-1 flex items-center gap-2 text-[11px] text-zinc-500">
        <span>{item.source}</span>
        {item.key_player && <span className="text-emerald-400/90">★ {item.key_player}</span>}
        {item.published && <span className="truncate">{relativeTime(item.published)}</span>}
      </div>
    </a>
  )
}


export function AiNarrativeCard({ ai, showLeague }: { ai: AiNarrative; showLeague?: boolean }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3">
      <p className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
        {showLeague && ai.league ? `${leagueLabel(ai.league)} · ` : ''}{ai.title || "What everyone's talking about"}
      </p>
      <p className="mt-1 text-[15px] font-semibold leading-snug text-zinc-100">{ai.narrative}</p>
      <p className="mt-1.5 text-sm leading-relaxed text-zinc-400">
        {ai.paragraph}
      </p>
      <div className="mt-2.5 flex items-center gap-2 text-xs text-zinc-500">
        <span className="truncate">{relativeTime(ai.story_time || ai.generated_at)}</span>
        {ai.sources.slice(0, 2).map((s, i) => (
          <span key={i}>
            {i > 0 && <span className="mx-1.5 text-zinc-700">·</span>}
            <a
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-zinc-400 hover:text-emerald-400"
            >
              {s.source}
            </a>
          </span>
        ))}
        {ai.source_count > 2 && (
          <span className="ml-1.5 text-zinc-600">and more</span>
        )}
      </div>
    </div>
  )
}


export function LeagueSection({ league, data, showLeague = false }: {
  league: string
  data: LeagueNews
  showLeague?: boolean
}) {
  const editorial = useEditorialFeed(league)
  return (
    <section className="space-y-6">
      <h2 className="text-lg font-bold text-zinc-100">{leagueLabel(league)}</h2>
      <EditorialSection feed={editorial} />
      {data.conversations.length > 0 && <div className="space-y-3">
        <h3 className="text-lg font-bold text-zinc-100">Analysis</h3>
        {data.conversations.map(c => <AiNarrativeCard key={c.conv_id} ai={c} showLeague={showLeague} />)}
      </div>}
    </section>
  )
}
