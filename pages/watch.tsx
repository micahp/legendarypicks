import Head from 'next/head'
import { useEffect, useRef, useState } from 'react'

type BroadcastStatus = 'live' | 'upcoming' | 'ended'

type WatchBroadcast = {
  id: string
  sourceId: string
  title: string
  competition: string
  videoId: string
  status: BroadcastStatus
  checkedAt: string
  startsAt?: string | null
  publisher?: string
}

type BroadcastPayload = {
  broadcasts: WatchBroadcast[]
  publicationRule: string
}

const STATUS_COPY: Record<BroadcastStatus, string> = {
  live: 'Live now',
  upcoming: 'Upcoming',
  ended: 'Replay',
}

function startLabel(startsAt: string) {
  return new Date(startsAt).toLocaleString([], { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short' })
}

function YouTubePlayer({ broadcast }: { broadcast: WatchBroadcast }) {
  const [origin, setOrigin] = useState('')
  useEffect(() => setOrigin(window.location.origin), [])
  const suffix = origin ? `?rel=0&origin=${encodeURIComponent(origin)}` : '?rel=0'

  return (
    <div className="aspect-video bg-black">
      <iframe
        className="block h-full w-full border-0"
        src={`https://www.youtube.com/embed/${broadcast.videoId}${suffix}`}
        title={`${broadcast.title}, ${broadcast.competition}`}
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
        allowFullScreen
      />
    </div>
  )
}

export default function WatchPage() {
  const player = useRef<HTMLElement>(null)
  const [selected, select] = useState<string>()
  const [attempt, retry] = useState(0)
  const [data, setData] = useState<BroadcastPayload | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    setError(false)
    let active = true
    fetch('/api/watch/broadcasts', { cache: 'no-store' })
      .then((response) => response.ok ? response.json() : Promise.reject(new Error('watch broadcasts unavailable')))
      .then((payload: BroadcastPayload) => { if (active) setData(payload) })
      .catch(() => { if (active) setError(true) })
    return () => { active = false }
  }, [attempt])

  const broadcasts = data?.broadcasts ?? []
  const current = broadcasts.find(row => row.id === selected) ?? broadcasts[0]

  return (
    <>
      <Head><title>Watch | Legendary Picks</title></Head>
      <div className={broadcasts.length > 1 ? '' : 'mx-auto max-w-4xl'}>
        <h1 className="mb-4 text-3xl font-black tracking-tight">Watch</h1>
        {error ? (
          <div role="alert" className="rounded-xl bg-lp-card p-5">
            Broadcasts couldn’t load.
            <button className="ml-3 font-bold text-lp-accent" onClick={() => retry(attempt + 1)}>Retry</button>
          </div>
        ) : !data ? (
          <div role="status" className="aspect-video animate-pulse rounded-xl bg-lp-sunk"><span className="sr-only">Loading broadcasts</span></div>
        ) : !current ? (
          <p className="rounded-xl bg-lp-card p-5 text-lp-muted">No broadcasts available right now.</p>
        ) : (
          <div className={broadcasts.length > 1 ? 'grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_21rem]' : ''}>
            <article ref={player} className="min-w-0 overflow-hidden rounded-xl bg-lp-card">
              <YouTubePlayer broadcast={current} />
              <div className="break-words p-4 sm:p-5" aria-live="polite">
                <BroadcastLine row={current} />
                <h2 className="mt-1 text-xl font-black tracking-tight sm:text-3xl">{current.title}</h2>
                <p className="mt-2 text-xs text-lp-muted">
                  {current.publisher || (current.sourceId === 'fiba-youtube' ? 'FIBA' : 'YouTube')}
                  {' · Last verified '}<time dateTime={current.checkedAt}>{new Date(current.checkedAt).toLocaleString()}</time>
                </p>
              </div>
            </article>
            {broadcasts.length > 1 && (
              <section className="min-w-0 rounded-xl bg-lp-card p-4">
                <h2 className="mb-2 text-lg font-black tracking-tight">Broadcasts</h2>
                <div className="max-h-[65vh] overflow-y-auto">
                  {broadcasts.map(row => (
                    <button key={row.id} aria-pressed={row.id === current.id}
                      className="flex w-full items-center gap-3 rounded-lg p-2 text-left hover:bg-lp-sunk focus-visible:outline-offset-[-2px] aria-pressed:bg-lp-sunk"
                      onClick={() => {
                        select(row.id)
                        player.current?.scrollIntoView({ block: 'nearest' })
                      }}>
                      <img loading="lazy" alt="" className="aspect-video w-24 shrink-0 rounded-md bg-black object-cover"
                        src={`https://i.ytimg.com/vi/${row.videoId}/mqdefault.jpg`} />
                      <span className="min-w-0 break-words">
                        <BroadcastLine row={row} />
                        <span className="mt-1 block text-sm font-bold leading-snug">{row.title}</span>
                      </span>
                    </button>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </div>
    </>
  )
}

function BroadcastLine({ row }: { row: WatchBroadcast }) {
  return (
    <span className="block text-xs font-medium text-lp-muted">
      <strong className={row.status === 'live' ? 'text-lp-live' : 'text-lp-brand'}>
        {row.status === 'live' && '● '}{STATUS_COPY[row.status]}
      </strong>
      {row.status === 'upcoming' && row.startsAt && ' · ' + startLabel(row.startsAt)}
      {row.competition && ' · ' + row.competition}
    </span>
  )
}
