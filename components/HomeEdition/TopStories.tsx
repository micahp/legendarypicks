import Link from 'next/link'
import { useEffect, useState } from 'react'
import { imageFailure } from '../../lib/imageFailure'
import { leagueLabel } from '../News/newsLabels'
import { ago, stampCT } from './format'
import MatchupBand from './MatchupBand'

// Top stories: the one to three biggest developments in any league, chosen by
// backend/top_stories.py from the news store. A day without one shows no section.
export interface TopStory {
  id: number; league: string; kind: string | null; headline: string; summary: string; url: string
  source: string; published: string; updated: string; image_url: string | null; image_source: string | null
  source_count: number; sources: { source: string; url: string; headline: string }[]
  game: { league: string; game_id: string; title: string; away: string | null; home: string | null; start_time: string } | null
}

const REFRESH_MS = 5 * 60000

export default function TopStories() {
  const [stories, setStories] = useState<TopStory[]>([])
  useEffect(() => {
    const ctl = new AbortController()
    const load = () => {
      if (document.hidden) return
      fetch('/api/news/top', { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then((d) => { if (Array.isArray(d?.stories)) setStories(d.stories) })
        .catch(() => { /* keep the last good stories; none yet means no section */ })
    }
    load()
    const timer = setInterval(load, REFRESH_MS)
    document.addEventListener('visibilitychange', load)
    return () => { ctl.abort(); clearInterval(timer); document.removeEventListener('visibilitychange', load) }
  }, [])
  if (!stories.length) return null
  return (
    <section aria-labelledby="top-stories" className="mb-10">
      <h2 id="top-stories" className="mb-3 text-2xl font-black tracking-tight text-lp-text">Top stories</h2>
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
    <article className="flex flex-col overflow-hidden rounded-2xl border border-lp-line bg-lp-card">
      {photo
        ? <img src={photo} alt="" referrerPolicy="no-referrer" className="aspect-video w-full bg-lp-sunk object-cover"
            onError={() => { imageFailure('TopStories', photo); setFailed(photo) }} />
        : s.game?.away && s.game.home && <MatchupBand league={s.game.league} names={[s.game.away, s.game.home]} className="md:!h-auto md:aspect-video" />}
      <div className="flex flex-1 flex-col p-4">
        <p className="mb-2 text-[11px] font-bold uppercase tracking-wider text-lp-muted">
          <span className="text-lp-accent">{leagueLabel(s.league)}</span>{s.kind && <> · {s.kind}</>}
          <span className="normal-case tracking-normal"> · {ago(s.updated)}</span>
        </p>
        <h3 className="text-2xl font-black leading-tight tracking-tight text-lp-text">
          <a href={s.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{s.headline}</a>
        </h3>
        {s.summary && <p className="mt-2 line-clamp-3 text-sm text-lp-muted">{s.summary}</p>}
        {s.game && (
          <Link href={`/game/${s.game.league}/${s.game.game_id}`} className="mt-3 block rounded-xl bg-lp-sunk p-3 hover:underline">
            <span className="block text-sm font-extrabold text-lp-text">{s.game.away} at {s.game.home} <span aria-hidden>→</span></span>
            <span className="block text-xs text-lp-muted">{s.game.title} · {stampCT(s.game.start_time)}</span>
          </Link>
        )}
        <p className="mt-auto pt-3 text-xs text-lp-muted">
          {s.source}{s.source_count > 1 && ` · ${s.source_count} outlets`}
          {photo && s.image_source && s.image_source !== s.source && ` · Image: ${s.image_source}`}
        </p>
        {s.sources.length > 0 && (
          <p className="mt-1 text-xs text-lp-muted">Also:{' '}
            {s.sources.map((x, i) => (
              <span key={x.url}>{i > 0 && ', '}<a href={x.url} title={x.headline} target="_blank" rel="noopener noreferrer" className="font-bold text-lp-text hover:underline">{x.source}</a></span>
            ))}
          </p>
        )}
      </div>
    </article>
  )
}
