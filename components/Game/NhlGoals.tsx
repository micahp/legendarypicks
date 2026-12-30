import { useEffect, useId, useRef, useState } from 'react'
import { hockeyDate, type GoalVideo } from '../../lib/nhlGoals'
import { bcFactory, loadBrightcove, playerElement, type BcPlayer } from '../../lib/brightcove'
import { stopGameRadio } from '../Scores/GameRadioButton'
import HorizontalScrollRail from '../HorizontalScrollRail'

export function useNhlGoals(start?: string, home?: string, away?: string, live = false) {
  const day = hockeyDate(start)
  const url = (process.env.NODE_ENV === 'development' || process.env.NEXT_PUBLIC_LP_NHL_EMBEDS === '1') && day && home && away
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

// `playing`: this goal is the one in the player now. The queue moves on after each goal, so the
// highlight follows the clip, not the thumbnail that was pressed.
export function GoalReplayButton({ video, compact, open, playing = open, playerId, onToggle }: {
  video: GoalVideo; compact?: boolean; open: boolean; playing?: boolean; playerId: string; onToggle: () => void
}) {
  const [failedThumbnail, setFailedThumbnail] = useState<string>()
  const showThumbnail = video.thumbnail && video.thumbnail !== failedThumbnail
  return (
    <button type="button" aria-expanded={open} aria-controls={open ? playerId : undefined}
      aria-label={`${open ? 'Hide' : 'Watch'} goal: ${video.scorer} · ${goalLabel(video)}`}
      aria-current={playing ? 'true' : undefined}
      className={`flex items-center gap-3 text-left font-semibold hover:text-emerald-400 ${playing ? 'text-emerald-400' : ''} ${compact ? 'py-2 text-xs' : 'pr-4 text-sm'}`}
      onClick={() => {
        if (!open) stopGameRadio()
        onToggle()
      }}>
      <span aria-hidden className={`relative flex aspect-video shrink-0 items-center justify-center overflow-hidden rounded bg-zinc-800 ${playing ? 'ring-2 ring-emerald-400' : ''} ${compact ? 'w-20' : 'w-28'}`}>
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

// The player is built in an effect and disposed in its cleanup (lib/brightcove.ts). React's
// development double mount (strict mode) used to leave a disposed player behind: the element
// stayed black and the queue stopped.
export function GoalReplayPlayer({ queue, id, onPlaying }: { queue: GoalVideo[]; id: string; onPlaying?: (id: string) => void }) {
  const mount = useRef<HTMLDivElement>(null)
  const latestQueue = useRef(queue)
  const firstId = queue[0].id
  const [current, setCurrent] = useState(queue[0])
  const [unavailable, setUnavailable] = useState(false)
  const playing = useRef(onPlaying)
  playing.current = onPlaying
  useEffect(() => { latestQueue.current = queue }, [queue])

  useEffect(() => {
    let cancelled = false
    let instance: BcPlayer | undefined
    let element: HTMLElement | undefined
    const build = () => {
      const bc = bcFactory()
      if (cancelled || !mount.current) return
      if (!bc) { setUnavailable(true); return }
      element = playerElement(firstId)
      mount.current.appendChild(element)
      try {
        const player = bc(element, { autoplay: true, playsinline: true })
        instance = player
        let activeId = firstId
        let advancing = false
        player.ready(() => {
          if (cancelled) return
          player.on('ended', () => {
            if (cancelled || advancing || !player.catalog) return
            const clips = latestQueue.current
            const position = clips.findIndex(clip => clip.id === activeId)
            const next = position >= 0 ? clips[position + 1] : undefined
            if (!next) return
            advancing = true
            player.catalog.getVideo(next.id, (error, media) => {
              if (cancelled) return
              advancing = false
              if (error || !media) {
                setUnavailable(true)
                return
              }
              activeId = next.id
              player.catalog!.load(media)
              setCurrent(next)
              playing.current?.(next.id)
              setUnavailable(false)
            })
          })
        })
      } catch {
        element.remove()
        setUnavailable(true)
      }
    }
    const loading = loadBrightcove()
    if (loading) loading.then(build, () => { if (!cancelled) setUnavailable(true) })
    else build()
    return () => {
      cancelled = true
      try { instance?.dispose() } catch { /* already gone */ }
      element?.remove()
    }
  }, [firstId])

  return (
    <div id={id} role="region" aria-label="NHL goal replay" className="space-y-2">
      <p aria-live="polite" className="text-xs text-zinc-400">{current.scorer} · {goalLabel(current)}</p>
      <div ref={mount} className="aspect-video w-full overflow-hidden rounded-lg bg-black" />
      {unavailable && <p role="status" className="text-sm text-zinc-400">Replay playback could not continue.</p>}
    </div>
  )
}

export function useGoalReplayQueue(videos: GoalVideo[]) {
  const playerId = useId()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [playingId, setPlayingId] = useState<string | null>(null)
  const position = videos.findIndex(item => item.id === selectedId)
  return {
    playerId, selectedId, playingId: selectedId ? playingId || selectedId : null,
    queue: position < 0 ? [] : videos.slice(position),
    onPlaying: setPlayingId,
    toggle: (id: string) => {
      setPlayingId(null)
      setSelectedId(selected => selected === id ? null : id)
    },
  }
}

export function NhlGoalReplays({ videos }: { videos: GoalVideo[] }) {
  const newestFirst = [...videos].sort((a, b) =>
    b.period - a.period || b.clock.padStart(5, '0').localeCompare(a.clock.padStart(5, '0')),
  )
  const { playerId, selectedId, playingId, queue, toggle, onPlaying } = useGoalReplayQueue(newestFirst)
  if (!videos.length) return null
  return (
    <section aria-label="NHL goal videos" className="space-y-3">
      <HorizontalScrollRail label="NHL replay thumbnails" previousLabel="Previous NHL replays"
        nextLabel="More NHL replays" railClassName="flex gap-3 pb-1" showControlsOnMobile>
        {newestFirst.map(item => (
          <div key={item.id} className="w-64 max-w-full shrink-0">
            <GoalReplayButton video={item} open={item.id === selectedId} playing={item.id === playingId}
              playerId={playerId} onToggle={() => toggle(item.id)} />
          </div>
        ))}
      </HorizontalScrollRail>
      {queue.length > 0 && <GoalReplayPlayer key={selectedId} queue={queue} id={playerId} onPlaying={onPlaying} />}
    </section>
  )
}
