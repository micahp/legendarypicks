import Link from 'next/link'
import { useEffect, useState } from 'react'
import { imageFailure } from '../../lib/imageFailure'
import { leagueLabel } from '../News/newsLabels'
import { ago, stampCT } from './format'
import type { AroundItem } from './types'

// Top stories: the one to three biggest developments in any league, chosen by
// backend/top_stories.py from the news store. A day without one shows no section.
export interface TopStory {
  id: number; league: string; kind: string | null; headline: string; summary: string; url: string
  source: string; published: string; updated: string; image_url: string | null; image_source: string | null
  related_headlines?: string[]; source_count: number; sources: { source: string; url: string; headline: string }[]
  game: { league: string; game_id: string; title: string; away: string | null; home: string | null; start_time: string } | null
}

const REFRESH_MS = 5 * 60000

export default function TopStories({ onStories }: { onStories?: (stories: TopStory[]) => void }) {
  const [stories, setStories] = useState<TopStory[]>([])
  useEffect(() => {
    const ctl = new AbortController()
    const load = () => {
      if (document.hidden) return
      fetch('/api/news/top', { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then((d) => { if (Array.isArray(d?.stories) && !ctl.signal.aborted) { setStories(d.stories); onStories?.(d.stories) } })
        .catch(() => { /* keep the last good stories; none yet means no section */ })
    }
    // Let Strict Mode discard its probe mount before starting a request.
    queueMicrotask(() => { if (!ctl.signal.aborted) load() })
    const timer = setInterval(load, REFRESH_MS)
    document.addEventListener('visibilitychange', load)
    return () => { ctl.abort(); clearInterval(timer); document.removeEventListener('visibilitychange', load) }
  }, [onStories])
  if (!stories.length) return null
  return (
    <section aria-labelledby="top-stories">
      <h2 id="top-stories" className="mb-3 text-2xl font-black tracking-tight text-lp-text">Top Stories</h2>
      <div className={`grid gap-4 ${stories.length > 1 ? 'md:grid-cols-2' : ''} ${stories.length > 2 ? 'lg:grid-cols-3' : ''}`}>
        {stories.map((s) => <Story key={s.id} s={s} />)}
      </div>
    </section>
  )
}

function Story({ s }: { s: TopStory }) {
  const [failed, setFailed] = useState<string | null>(null)
  const photo = s.image_url && failed !== s.image_url ? s.image_url : null
  return (
    <article className="flex items-start gap-3">
      {photo && <img src={photo} alt="" loading="lazy" referrerPolicy="no-referrer"
        className="aspect-[7/5] w-[30%] max-w-32 rounded-lg object-cover"
        onError={() => { imageFailure('TopStories', photo); setFailed(photo) }} />}
      <div className="min-w-0">
        <h3 className="font-extrabold leading-tight tracking-tight text-lp-text">
          <a href={s.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{s.headline}</a>
        </h3>
        <p className="mt-1 text-xs text-lp-muted">{leagueLabel(s.league)} · {ago(s.updated)}</p>
        <details className="text-xs text-lp-muted">
          <summary className="cursor-pointer">{s.source}{s.source_count > 1 && ` · ${s.source_count} outlets`}</summary>
          {s.summary && <p className="my-2">{s.summary}</p>}
          {s.sources.map(x => <a key={x.url} href={x.url} target="_blank" rel="noopener noreferrer" className="mr-2 underline">{x.source}</a>)}
        </details>
        {photo && s.image_source && s.image_source !== s.source && <p className="text-xs text-lp-muted">Image: {s.image_source}</p>}
        {s.game && <Link href={`/game/${s.game.league}/${s.game.game_id}`} title={stampCT(s.game.start_time)}
          className="text-xs font-bold text-lp-accent hover:underline">{s.game.away} at {s.game.home} →</Link>}
      </div>
    </article>
  )
}

export function otherNews(items: AroundItem[], top: TopStory[]) {
  const seen = new Set(top.flatMap(s => [s, ...s.sources].flatMap(r => [r.url, r.headline.toLowerCase()])))
  for (const s of top) for (const h of s.related_headlines || []) seen.add(h.toLowerCase())
  return items.filter(i => {
    const title = i.headline.toLowerCase()
    if (seen.has(i.url) || seen.has(title)) return false
    seen.add(i.url)
    seen.add(title)
    return true
  })
}
