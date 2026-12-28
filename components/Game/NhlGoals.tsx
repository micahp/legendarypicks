import { useEffect, useRef, useState } from 'react'
import { hockeyDate, type GoalVideo } from '../../lib/nhlGoals'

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

export function GoalButton({ video, compact = false }: { video: GoalVideo; compact?: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(false)
  const period = video.period <= 3 ? 'P' + video.period : 'OT' + (video.period - 3)
  const label = video.scorer + ' · ' + period + ' ' + video.clock + ' · ' + video.away + '–' + video.home
  return <>
    <button type="button" aria-haspopup="dialog" aria-label={'Watch goal: ' + label}
      className={compact ? 'block py-2 text-xs font-semibold text-emerald-400' :
        'flex shrink-0 items-center gap-3 text-left pr-4 text-sm font-semibold hover:text-emerald-400'}
      onClick={() => {
        document.querySelectorAll<HTMLAudioElement>('#game-radio audio').forEach(a => { if (!a.paused) a.pause() })
        dialog.current?.showModal()
        setOpen(true)
      }}>
      {compact ? '▶ Watch goal' : <>
        <span aria-hidden className="rounded-full bg-zinc-800 px-3 py-2 text-emerald-400">▶</span>
        <span>{video.scorer}<span className="block text-xs text-zinc-400">{video.team} · {period} {video.clock} · {video.away}–{video.home}</span></span>
      </>}
    </button>
    <dialog ref={dialog} aria-label={label} onClose={() => setOpen(false)}
      onClick={e => { if (e.target === e.currentTarget) dialog.current?.close() }}
      className="m-auto w-[94vw] max-w-3xl rounded-xl bg-zinc-900 p-0 text-white backdrop:bg-black/80">
      {open && <>
        <div className="flex items-center justify-between gap-2 pl-4 text-sm font-bold">
          {label}
          <button type="button" className="p-4 text-zinc-300" onClick={() => dialog.current?.close()}>Close</button>
        </div>
        <iframe title={'NHL goal: ' + label} allow="autoplay; fullscreen; picture-in-picture" allowFullScreen
          className="block aspect-video w-full border-0 bg-black"
          src={'https://players.brightcove.net/6415718365001/D3UCGynRWU_default/index.html?videoId=' + video.id} />
      </>}
    </dialog>
  </>
}
