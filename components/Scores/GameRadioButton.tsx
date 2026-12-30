import { useEffect, useSyncExternalStore } from 'react'

type Station = { src: string; team: string; station: string; blackout?: boolean }
type Session = Station & { audio: HTMLAudioElement; state: 'loading' | 'playing' | 'error' }
let current: Session | null = null
const listeners = new Set<() => void>()
function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
function publish(session: Session | null) {
  current = session
  listeners.forEach(listener => listener())
}
function useRadio() {
  return useSyncExternalStore(subscribe, () => current, () => null)
}

function release(audio: HTMLAudioElement) {
  audio.onplaying = audio.onwaiting = audio.onerror = audio.onpause = audio.onended = null
  audio.pause()
  audio.removeAttribute('src')
  audio.load()
}

export function stopGameRadio() {
  if (!current) return
  if (current.state !== 'error') release(current.audio)
  publish(null)
}

// Start within the tap gesture. Isolate late events from the previous station.
function start(station: Station) {
  stopGameRadio()
  const audio = new Audio()
  function update(state: Session['state']) {
    if (current?.audio !== audio || current.state === 'error') return
    if (state === 'error') release(audio)
    publish({ ...current, state })
  }
  audio.onplaying = () => update('playing')
  audio.onwaiting = () => update('loading')
  audio.onpause = audio.onended = () => {
    if (current?.audio === audio) stopGameRadio()
  }
  audio.onerror = () => update('error')
  publish({ ...station, audio, state: 'loading' })
  audio.src = station.src
  audio.play().catch(() => update('error'))
}

export function GameRadioBar() {
  const session = useRadio()
  useEffect(() => {
    window.addEventListener('pagehide', stopGameRadio)
    return () => {
      window.removeEventListener('pagehide', stopGameRadio)
      stopGameRadio()
    }
  }, [])
  if (!session) return null
  const failed = session.state === 'error'
  return (
    <section aria-label="Game radio" className="flex items-center gap-3 border-b border-lp-line bg-lp-card px-4 py-1 text-sm text-lp-text">
      <div className="min-w-0 flex-1" role="status">
        <div className="truncate font-bold">{session.station}</div>
        <div className="text-xs text-lp-muted">
          {failed ? 'Radio unavailable' : session.state === 'loading' ? 'Connecting…' : session.blackout ? 'Blackout' : 'Live radio'}
        </div>
      </div>
      <button type="button" className="h-11 px-3 font-bold text-lp-accent" onClick={stopGameRadio}>
        {failed ? 'Close' : 'Stop'}
      </button>
    </section>
  )
}

export default function GameRadioButton({ src, team, station, live = true, blackout = false }: Station & { live?: boolean }) {
  const session = useRadio()
  const state = session?.src === src ? session.state : 'idle'
  const toggle = (event: React.MouseEvent) => {
    event.stopPropagation()
    if (state === 'playing' || state === 'loading') stopGameRadio()
    else start({ src, team, station, blackout })
  }

  const label = state === 'playing' || state === 'loading' ? 'Stop live radio' : 'Play live radio'

  // Before the game: no button, just the station, so people know they can listen once it starts.
  if (!live) return <span className="text-xs text-zinc-500">{station}</span>

  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        onClick={toggle}
        aria-label={`${label} (${team})`}
        aria-pressed={state === 'playing'}
        className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-zinc-700 bg-zinc-950/40 text-zinc-200 transition-colors hover:border-emerald-500/50 hover:text-emerald-400"
      >
        {state === 'playing' || state === 'loading' ? (
          <svg viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4" aria-hidden="true">
            <path d="M6 5h4v14H6zM14 5h4v14h-4z" />
          </svg>
        ) : (
          <svg viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4" aria-hidden="true">
            <path d="M8 5v14l11-7z" />
          </svg>
        )}
      </button>
      {/* One status slot beside the button: the station, or what is wrong with it right now. */}
      <span className={'text-xs ' + (state === 'playing' && !blackout ? 'text-emerald-400' : 'text-zinc-500')}>
        {state === 'error' ? 'Radio unavailable in this browser'
          : blackout ? 'Blackout'
          : state === 'loading' ? 'Connecting…'
          : station}
      </span>
    </div>
  )
}
