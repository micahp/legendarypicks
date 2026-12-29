import { imageFailure } from '../../lib/imageFailure'
import { useEffect, useState } from 'react'
import { leagueLabel, relativeTime } from './newsLabels'

export type EditorialStory = {
  id: number
  league: string
  headline: string
  url: string
  source: string
  published: string
  summary: string
  image_url: string | null
  image_source?: string | null
  source_count: number
  sources: { source: string; url: string }[]
}

export type EditorialData = {
  leagues: string[]
  featured: EditorialStory[]
  latest: EditorialStory[]
}

export function useEditorialFeed(league: string) {
  const [result, setResult] = useState<{ league: string; data?: EditorialData; error?: string } | null>(null)
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const params = league === 'home' ? '' : '?league=' + encodeURIComponent(league)
    fetch('/api/news/editorial' + params, { signal: controller.signal })
      .then(res => {
        if (!res.ok) throw new Error('Unable to load news.')
        return res.json()
      })
      .then(data => {
        if (!Array.isArray(data.featured) || !Array.isArray(data.latest) || !Array.isArray(data.leagues)) {
          throw new Error('Invalid news response.')
        }
        if (!controller.signal.aborted) setResult({ league, data })
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ league, error: 'Unable to load news.' })
      })
    return () => controller.abort()
  }, [league, revision])
  const current = result?.league === league ? result : null
  return {
    data: current?.data,
    loading: !current,
    error: current?.error,
    retry: () => { setResult(null); setRevision(n => n + 1) },
  }
}

function StoryImage({ story, lead }: { story: EditorialStory; lead?: boolean }) {
  const [failed, setFailed] = useState(false)
  if (!story.image_url || failed) return null
  return (
    <img src={story.image_url} alt="" loading={lead ? 'eager' : 'lazy'}
      onError={() => { imageFailure('StoryImage', story.image_url); setFailed(true) }} referrerPolicy="no-referrer"
      className={lead
        ? 'aspect-[16/9] w-full bg-zinc-800 object-cover'
        : 'h-20 w-28 shrink-0 rounded-md bg-zinc-800 object-cover sm:h-24 sm:w-32'} />
  )
}

function StoryMeta({ story }: { story: EditorialStory }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-zinc-400">
      <span className="font-semibold text-emerald-400">{leagueLabel(story.league)}</span>
      <span>·</span><span>{story.source}</span>
      {story.source_count > 1 && <><span>·</span><span>{story.source_count} sources</span></>}
      {story.published && <><span>·</span><span>{relativeTime(story.published)}</span></>}
    </div>
  )
}

function StoryLink({ story, lead = false }: { story: EditorialStory; lead?: boolean }) {
  return <a href={story.url} target="_blank" rel="noopener noreferrer"
    className={lead ? 'group block overflow-hidden rounded-xl bg-zinc-900' : 'group flex gap-3 py-4'}>
    {lead && <StoryImage key={story.image_url} story={story} lead />}
    <div className={lead ? 'space-y-3 p-4 sm:p-6' : 'min-w-0 flex-1 space-y-2'}>
      <StoryMeta story={story} />
      <h3 className={lead
        ? 'text-2xl font-bold leading-tight tracking-tight text-zinc-100 group-hover:text-emerald-400 sm:text-4xl'
        : 'text-base font-semibold leading-snug text-zinc-100 group-hover:text-emerald-400'}>
        {story.headline}
      </h3>
      {story.summary && <p className={lead ? 'text-sm leading-relaxed text-zinc-300 sm:text-base' : 'line-clamp-2 text-sm text-zinc-400'}>{story.summary}</p>}
      {story.image_source && story.image_source !== story.source && <p className="text-xs text-zinc-500">Image: {story.image_source}</p>}
    </div>
    {!lead && <StoryImage key={story.image_url} story={story} />}
  </a>
}

export function EditorialSection({ feed }: { feed: ReturnType<typeof useEditorialFeed> }) {
  if (feed.loading) return <div aria-label="Loading news" className="space-y-3 animate-pulse">
    <div className="aspect-video rounded-xl bg-zinc-800" /><div className="h-24 rounded-lg bg-zinc-800" />
  </div>
  if (feed.error) return <div className="space-y-2 text-sm text-red-400">
    <p role="alert">{feed.error}</p><button onClick={feed.retry} className="text-emerald-400">Try again</button>
  </div>
  const data = feed.data
  if (!data || (!data.featured.length && !data.latest.length)) {
    return <p className="text-sm text-zinc-400">No recent publisher news available.</p>
  }
  const [lead, ...featured] = data.featured
  return <section className="space-y-8">
    {lead && <div className={`grid items-start gap-4 ${featured.length ? "lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]" : ""}`}>
      <StoryLink story={lead} lead />
      {featured.length > 0 && <div className="divide-y divide-zinc-800 rounded-xl bg-zinc-900 px-4">
        {featured.map(story => <StoryLink key={story.id} story={story} />)}
      </div>}
    </div>}
    {data.latest.length > 0 && <div>
      <h2 className="mb-2 text-lg font-bold text-zinc-100">Latest news</h2>
      <div className="divide-y divide-zinc-800">
        {data.latest.map(story => <a key={story.id} href={story.url} target="_blank" rel="noopener noreferrer"
          className="group block py-3">
          <h3 className="mb-1 text-sm font-semibold leading-snug text-zinc-100 group-hover:text-emerald-400 sm:text-base">{story.headline}</h3>
          <StoryMeta story={story} />
        </a>)}
      </div>
    </div>}
  </section>
}
