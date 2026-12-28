import Script from 'next/script'
import { useEffect, useId, useRef, useState } from 'react'
import { hockeyDate, type GoalVideo } from '../../lib/nhlGoals'
import { stopGameRadio } from '../Scores/GameRadioButton'
import HorizontalScrollRail from '../HorizontalScrollRail'

export function useNhlGoals(start?: string, home?: string, away?: string, live = false) {
  const day = hockeyDate(start)
  const url = process.env.NODE_ENV === 'development' && day && home && away
    ? '/api/nhl-goals?' + new URLSearchParams({ day, home, away }) : ''
  const [result, setResult] = useState<{ url: string; videos: GoalVideo[] }>()
  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    let busy = false
    async function refresh() {
      if (document.hidden || busy) return
      busy = true
      try {
        const r = await fetch(url, { signal: controller.signal })
        if (!r.ok) throw new Error('NHL goals HTTP ' + r.status)
        const videos = await r.json()
        if (Array.isArray(videos) && !controller.signal.aborted) setResult({ url, videos })
      } catch (err) {
        if (!controller.signal.aborted) console.warn('NHL goal videos unavailable', err)
      } finally {
        busy = false
      }
    }
    refresh()
    // Clips can arrive several minutes after the goal, including after the final horn.
    const timer = live ? setInterval(refresh, 30000) : setTimeout(refresh, 120000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      controller.abort()
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [url, live])
  return result?.url === url ? result.videos : []
}

function goalLabel(video: GoalVideo) {
  const period = video.period <= 3 ? 'P' + video.period : 'OT' + (video.period - 3)
  return period + ' ' + video.clock + ' · ' + video.away + '–' + video.home
}

export function GoalReplayButton({ video, compact, open, playerId, onToggle }: {
  video: GoalVideo; compact?: boolean; open: boolean; playerId: string; onToggle: () => void
}) {
  const [failedThumbnail, setFailedThumbnail] = useState<string>()
  const showThumbnail = video.thumbnail && video.thumbnail !== failedThumbnail
  return (
    <button type="button" aria-expanded={open} aria-controls={open ? playerId : undefined}
      aria-label={`${open ? 'Hide' : 'Watch'} goal: ${video.scorer} · ${goalLabel(video)}`}
      className={`flex items-center gap-3 text-left font-semibold hover:text-emerald-400 ${compact ? 'py-2 text-xs' : 'pr-4 text-sm'}`}
      onClick={() => {
        if (!open) stopGameRadio()
        onToggle()
      }}>
      <span aria-hidden className={`relative flex aspect-video shrink-0 items-center justify-center overflow-hidden rounded bg-zinc-800 ${compact ? 'w-20' : 'w-28'}`}>
        {showThumbnail && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={video.thumbnail} alt="" loading="lazy" decoding="async"
            onError={() => setFailedThumbnail(video.thumbnail)} className="absolute inset-0 h-full w-full object-cover" />
        )}
        <span className="relative rounded-full bg-black/70 px-2 py-1 text-xs text-white">{open ? '−' : '▶'}</span>
      </span>
      {compact ? <span>{open ? 'Hide replay' : 'Watch goal'}</span> : (
        <span className="min-w-0">{video.scorer}<span className="block text-xs text-zinc-400">{video.team} · {goalLabel(video)}</span></span>
      )}
    </button>
  )
}

const BRIGHTCOVE_ACCOUNT = '6415718365001'
const BRIGHTCOVE_PLAYER = 'D3UCGynRWU'
const PLAYER_ROOT = `https://players.brightcove.net/${BRIGHTCOVE_ACCOUNT}/${BRIGHTCOVE_PLAYER}_default`

type ReplayPlayer = {
  ready: (callback: () => void) => void
  on: (event: 'ended', callback: () => void) => void
  dispose: () => void
  catalog: {
    getVideo: (id: string, callback: (error: unknown, media?: object) => void) => void
    load: (media: object) => void
  }
}
type ReplayWindow = Window & {
  bc?: (element: HTMLElement, options: { autoplay: boolean; playsinline: boolean }) => ReplayPlayer
}

export function GoalReplayPlayer({ queue, id }: { queue: GoalVideo[]; id: string }) {
  const mount = useRef<HTMLDivElement>(null)
  const player = useRef<ReplayPlayer | undefined>(undefined)
  const latestQueue = useRef(queue)
  const [current, setCurrent] = useState(queue[0])
  const [unavailable, setUnavailable] = useState(false)
  useEffect(() => { latestQueue.current = queue }, [queue])
  useEffect(() => () => {
    player.current?.dispose()
    player.current = undefined
  }, [])

  const start = () => {
    const bc = (window as ReplayWindow).bc
    if (player.current || !mount.current) return
    if (!bc) { setUnavailable(true); return }

    const element = document.createElement('video-js')
    element.className = 'h-full w-full'
    element.setAttribute('controls', '')
    element.setAttribute('data-account', BRIGHTCOVE_ACCOUNT)
    element.setAttribute('data-player', BRIGHTCOVE_PLAYER)
    element.setAttribute('data-embed', 'default')
    element.setAttribute('data-video-id', queue[0].id)
    mount.current.appendChild(element)

    try {
      const instance = bc(element, { autoplay: true, playsinline: true })
      player.current = instance
      let activeId = queue[0].id
      let advancing = false
      instance.ready(() => {
        if (player.current !== instance) return
        instance.on('ended', () => {
          if (player.current !== instance || advancing) return
          const clips = latestQueue.current
          const position = clips.findIndex(clip => clip.id === activeId)
          const next = position >= 0 ? clips[position + 1] : undefined
          if (!next) return
          advancing = true
          instance.catalog.getVideo(next.id, (error, media) => {
            if (player.current !== instance) return
            advancing = false
            if (error || !media) {
              setUnavailable(true)
              return
            }
            activeId = next.id
            instance.catalog.load(media)
            setCurrent(next)
            setUnavailable(false)
          })
        })
      })
    } catch {
      element.remove()
      setUnavailable(true)
    }
  }

  return (
    <div id={id} role="region" aria-label="NHL goal replay" className="space-y-2">
      <p aria-live="polite" className="text-xs text-zinc-400">{current.scorer} · {goalLabel(current)}</p>
      <div ref={mount} className="aspect-video w-full overflow-hidden rounded-lg bg-black" />
      {unavailable && <p role="status" className="text-sm text-zinc-400">Replay playback could not continue.</p>}
      <Script src={PLAYER_ROOT + '/index.min.js'} onReady={start} onError={() => setUnavailable(true)} />
    </div>
  )
}

export function useGoalReplayQueue(videos: GoalVideo[]) {
  const playerId = useId()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const position = videos.findIndex(item => item.id === selectedId)
  return {
    playerId, selectedId, queue: position < 0 ? [] : videos.slice(position),
    toggle: (id: string) => setSelectedId(selected => selected === id ? null : id),
  }
}

export function NhlGoalReplays({ videos }: { videos: GoalVideo[] }) {
  const newestFirst = [...videos].sort((a, b) =>
    b.period - a.period || b.clock.padStart(5, '0').localeCompare(a.clock.padStart(5, '0')),
  )
  const { playerId, selectedId, queue, toggle } = useGoalReplayQueue(newestFirst)
  if (!videos.length) return null
  return (
    <section aria-label="NHL goal videos" className="space-y-3">
      <HorizontalScrollRail label="NHL replay thumbnails" previousLabel="Previous NHL replays"
        nextLabel="More NHL replays" railClassName="flex gap-3 pb-1" showControlsOnMobile>
        {newestFirst.map(item => (
          <div key={item.id} className="w-64 max-w-full shrink-0">
            <GoalReplayButton video={item} open={item.id === selectedId} playerId={playerId}
              onToggle={() => toggle(item.id)} />
          </div>
        ))}
      </HorizontalScrollRail>
      {queue.length > 0 && <GoalReplayPlayer key={selectedId} queue={queue} id={playerId} />}
    </section>
  )
}
