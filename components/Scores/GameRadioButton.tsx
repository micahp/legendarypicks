import { useEffect, useRef, useState } from 'react'

// One live game at a time, including a stream that is still connecting.
let current: { audio: HTMLAudioElement; stop: () => void } | null = null

export function stopGameRadio() {
  current?.stop()
}

function releaseStream(audio: HTMLAudioElement) {
  if (current?.audio === audio) current = null
  if (!audio.hasAttribute('src')) return
  audio.pause()
  audio.removeAttribute('src')
  audio.load()
}

type State = 'idle' | 'loading' | 'playing' | 'error'

/**
 * Play button for a game's live radio, the same idea as the World Cup / MLS
 * ListenLive player: the browser plays the publisher's own stream directly and
 * nothing is relayed through LP. preload="none", so nothing loads until tapped.
 * A stream that fails says so instead of sitting silent.
 */
export default function GameRadioButton({ src, team, station, live = true, blackout = false }: {
  src: string; team: string; station: string; live?: boolean; blackout?: boolean
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [state, setState] = useState<State>('idle')

  useEffect(() => {
    const audio = audioRef.current
    setState('idle')
    if (!audio) return
    const leavePage = () => {
      releaseStream(audio)
      setState('idle')
    }
    window.addEventListener('pagehide', leavePage)
    return () => {
      window.removeEventListener('pagehide', leavePage)
      releaseStream(audio)
    }
  }, [live, src])

  const toggle = (event: React.MouseEvent) => {
    event.stopPropagation()
    const a = audioRef.current
    if (!a) return
    if (current?.audio === a) {
      stopGameRadio()
      return
    }
    stopGameRadio()
    const session = {
      audio: a,
      stop: () => {
        releaseStream(a)
        setState('idle')
      },
    }
    current = session
    a.src = src
    setState('loading')
    a.play().catch(() => {
      if (current !== session) return
      releaseStream(a)
      setState('error')
    })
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
      <audio
        ref={audioRef}
        preload="none"
        onPlaying={event => {
          if (current?.audio === event.currentTarget) setState('playing')
        }}
        onPause={event => {
          if (current?.audio === event.currentTarget) stopGameRadio()
        }}
        onError={() => setState((s) => (s === 'idle' ? s : 'error'))}
      />
    </div>
  )
}
