import ReelPlayer, { refused } from './ReelPlayer'
import { imageFailure } from '../../lib/imageFailure'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { stopGameRadio } from '../Scores/GameRadioButton'
import { selections } from '../Game/XHighlights'
import { clipKey, periodLabel } from './gameFeed'
import type { HomeClip } from './types'
import { bcFactory, loadBrightcove, playerElement, type BcPlayer } from '../../lib/brightcove'

// Inline highlight playback for the homepage (HOMEPAGE-LIVE-UPCOMING-PAST.md, Inline video and
// Watch all). One player for the whole page: starting a clip stops the previous one and any
// game radio. Nothing plays until someone presses Play. Only sources LP can actually play get
// a Play control; a publisher page link is shown as a labeled link.

type Session =
  | { mode: 'single'; key: string; done?: 'end' }
  | { mode: 'all'; queue: HomeClip[]; index: number; failures: number; done?: 'end' | 'failed' }

interface PlayerApi {
  session: Session | null
  play: (clip: HomeClip) => void
  watchAll: (queue: HomeClip[]) => void
  step: (by: 1 | -1) => void
  stop: () => void
  ended: (clip: HomeClip) => void
  failed: (clip: HomeClip) => void
}

const Ctx = createContext<PlayerApi | null>(null)
export const usePlayer = () => useContext(Ctx)
const MAX_FAILURES = 3

// Official reels and NHL replays play inside the card. X's widget shows the post in the card, but
// for most accounts its video opens on x.com, so an X post gets "Show post", never Play.
export const playable = (c: HomeClip) => c.playback.kind === 'brightcove' ||
  (c.playback.kind === 'youtube' && /^[A-Za-z0-9_-]{11}$/.test(c.playback.id))
export const embeddable = (c: HomeClip) => playable(c) || c.playback.kind === 'x_post'
// Watch all advances on the player's own end event; an X post widget reports none.
export const advances = playable
export function HomePlayerProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const api = useMemo<PlayerApi>(() => ({
    session,
    play: (clip) => { stopGameRadio(); setSession({ mode: 'single', key: clipKey(clip) }) },
    watchAll: (queue) => {
      const list = queue.filter(advances)
      if (!list.length) return
      stopGameRadio()
      setSession({ mode: 'all', queue: list, index: 0, failures: 0 })
    },
    step: (by) => setSession((s) => s && s.mode === 'all'
      ? { ...s, index: Math.min(Math.max(0, s.index + by), s.queue.length - 1), failures: 0, done: undefined } : s),
    stop: () => setSession(null),
    // A standalone clip ends in place. Watch all moves on, and stops after the last clip.
    ended: (clip) => setSession((s) => {
      if (s?.mode === 'single') return s.key === clipKey(clip) ? { ...s, done: 'end' } : s
      if (!s || s.mode !== 'all' || clipKey(s.queue[s.index]) !== clipKey(clip)) return s
      return s.index + 1 < s.queue.length ? { ...s, index: s.index + 1, failures: 0 } : { ...s, done: 'end' }
    }),
    // An unavailable clip is skipped; repeated failures stop cleanly.
    failed: (clip) => setSession((s) => {
      if (!s || s.mode !== 'all' || clipKey(s.queue[s.index]) !== clipKey(clip)) return s
      const failures = s.failures + 1
      if (failures >= MAX_FAILURES || s.index + 1 >= s.queue.length) return { ...s, failures, done: 'failed' }
      return { ...s, index: s.index + 1, failures }
    }),
  }), [session])
  return <Ctx.Provider value={api}>{children}</Ctx.Provider>
}

// The hand-selected X posts (components/Game/XHighlights.tsx) as homepage clips. LP stores the
// post id and its own label only; X's widget renders the post itself.
export function xClips(): HomeClip[] {
  const out: HomeClip[] = []
  for (const [gameId, posts] of Object.entries(selections)) {
    for (const p of posts || []) {
      out.push({
        league: 'nfl', game_id: gameId, clip_id: p.id, provider: 'x', play_id: null, headline: p.label,
        poster: null, duration: null, occurred_at: null, published_at: null, kind: 'play',
        playback: { kind: 'x_post', id: p.id, author: p.author },
        source_url: `https://x.com/${p.author}/status/${p.id}`, play_score: null,
      })
    }
  }
  return out
}

const SOURCE: Record<string, string> = { youtube: 'YouTube', 'nfl.com': 'NFL.com', espn: 'ESPN', x: 'X', nhl: 'NHL.com' }
export const sourceName = (c: HomeClip) => SOURCE[c.provider] || c.provider

export function duration(seconds: number | null) {
  if (!seconds || seconds < 1) return ''
  const s = Math.round(seconds)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

function PlayIcon() {
  return <svg aria-hidden width="18" height="22" viewBox="0 0 16 20" fill="currentColor"><path d="M3 3L15 10L3 17Z" /></svg>
}

function Poster({ clip }: { clip: HomeClip }) {
  const [broken, setBroken] = useState(false)
  return clip.poster && !broken
    // eslint-disable-next-line @next/next/no-img-element
    ? <img src={clip.poster} alt="" loading="lazy" decoding="async" onError={() => { imageFailure('ClipPoster', clip.poster); setBroken(true) }}
      className="absolute inset-0 h-full w-full object-cover" />
    : <div aria-hidden className="absolute inset-0 bg-lp-sunk" />
}

function SourceLink({ clip, className = '' }: { clip: HomeClip; className?: string }) {
  return (
    <a href={clip.source_url} target="_blank" rel="noopener noreferrer" onClick={stopGameRadio}
      className={`inline-flex items-center gap-1 text-xs font-bold text-lp-accent hover:underline ${className}`}>
      Watch on {sourceName(clip)}
      <svg aria-hidden width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2"><path d="M3 13L13 3M4 3H13V12" /></svg>
    </a>
  )
}

// One clip in a card. The media area keeps its 16:9 space before and after Play, so the page
// never jumps; the score, headline and the card's Game link stay where they are.
export function InlineClip({ clip, compact = false }: { clip: HomeClip; compact?: boolean }) {
  const player = usePlayer()
  // After the end the poster returns: the card may move then, and a remounted player would start again.
  const active = player?.session?.mode === 'single' && !player.session.done && player.session.key === clipKey(clip)
  const time = duration(clip.duration)
  if (!embeddable(clip)) {
    // A publisher page link: no Play control, because LP cannot play it here.
    return (
      <a href={clip.source_url} target="_blank" rel="noopener noreferrer" onClick={stopGameRadio}
        className={`group flex items-center gap-3 ${compact ? 'py-1.5' : ''}`}>
        {/* ESPN gives LP no thumbnail it may use: no picture rather than an empty grey box. */}
        {clip.poster && (
          <span className={`relative aspect-video shrink-0 overflow-hidden rounded-lg ${compact ? 'w-24' : 'w-32 sm:w-40'}`}>
            <Poster clip={clip} />
            {time && <span className="absolute bottom-1 right-1 rounded bg-black/80 px-1 text-[10px] text-white">{time}</span>}
          </span>
        )}
        <span className="min-w-0">
          <span className="block text-sm font-bold leading-snug text-lp-text group-hover:underline">{clip.headline}</span>
          <span className="mt-0.5 inline-flex items-center gap-1 text-xs font-bold text-lp-accent">
            Watch on {sourceName(clip)}{!clip.poster && time ? ` · ${time}` : ''}
            <svg aria-hidden width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2"><path d="M3 13L13 3M4 3H13V12" /></svg>
          </span>
        </span>
      </a>
    )
  }
  if (active) {
    return (
      <div className="space-y-1.5">
        <ClipPlayer clip={clip} onEnded={() => player?.ended(clip)} />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-bold text-lp-text">{clip.headline}</span>
          <span className="flex items-center gap-3">
            <SourceLink clip={clip} />
            <button type="button" onClick={() => player?.stop()} className="text-xs font-bold text-lp-muted hover:text-lp-text">Close</button>
          </span>
        </div>
      </div>
    )
  }
  if (clip.playback.kind === 'x_post') {
    return (
      <div className={compact ? 'py-1.5' : 'space-y-1'}>
        <button type="button" onClick={() => player?.play(clip)} aria-label={`Show post: ${clip.headline}`}
          className="group flex w-full items-center gap-3 rounded-lg bg-lp-sunk px-3 py-2 text-left hover:bg-lp-line">
          <span aria-hidden className="shrink-0 rounded bg-black px-1.5 py-0.5 text-xs font-black text-white">X</span>
          <span className="min-w-0">
            <span className="block text-sm font-bold leading-snug text-lp-text">{clip.headline}</span>
            <span className="block text-xs text-lp-muted">Show the @{clip.playback.author} post · video may open on X</span>
          </span>
        </button>
      </div>
    )
  }
  return (
    <div className={compact ? 'flex items-center gap-3 py-1.5' : 'space-y-1.5'}>
      <button type="button" onClick={() => player?.play(clip)} aria-label={`Play: ${clip.headline}`}
        className={`group relative block aspect-video shrink-0 overflow-hidden rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-lp-accent ${compact ? 'w-24' : 'w-full'}`}>
        <Poster clip={clip} />
        <span className="absolute inset-0 flex items-center justify-center">
          <span className="rounded-full bg-black/70 px-3 py-2 text-white group-hover:bg-lp-accent"><PlayIcon /></span>
        </span>
        {time && <span className="absolute bottom-1 right-1 rounded bg-black/80 px-1 text-[10px] text-white">{time}</span>}
      </button>
      <div className="min-w-0">
        <span className="block text-sm font-bold leading-snug text-lp-text">{clip.headline}</span>
        <span className="text-xs text-lp-muted">{sourceName(clip)}{time ? ` · ${time}` : ''}</span>
      </div>
    </div>
  )
}

// The player for one clip, mounted only on demand. A failed embed keeps the score and story,
// and offers Retry and the publisher link.
function ClipPlayer({ clip, onEnded, onFailed }: { clip: HomeClip; onEnded?: () => void; onFailed?: () => void }) {
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  const [blocked, setBlocked] = useState(false)
  const fail = useCallback((code?: number) => {
    // Watch all skips to the next clip either way.
    if (onFailed) onFailed()
    else if (refused(code)) setBlocked(true)
    else setFailed(true)
  }, [onFailed])
  if (blocked) {
    return (
      <div role="status" className="flex aspect-video w-full flex-col items-center justify-center gap-2 rounded-lg bg-lp-sunk p-4 text-center text-sm text-lp-muted">
        The publisher doesn't allow this video to play here.
        <SourceLink clip={clip} />
      </div>
    )
  }
  if (failed) {
    return (
      <div role="status" className="flex aspect-video w-full flex-col items-center justify-center gap-2 rounded-lg bg-lp-sunk p-4 text-center text-sm text-lp-muted">
        This clip could not play here.
        <span className="flex items-center gap-4">
          <button type="button" onClick={() => { setFailed(false); setAttempt((a) => a + 1) }} className="font-bold text-lp-accent hover:underline">Retry</button>
          <SourceLink clip={clip} />
        </span>
      </div>
    )
  }
  if (clip.playback.kind === 'youtube') {
    return <ReelPlayer key={clip.playback.id + ':' + attempt} id={clip.playback.id} ended={onEnded} failed={fail} />
  }
  if (clip.playback.kind === 'brightcove') {
    return <BrightcovePlayer key={attempt} videoId={clip.playback.id} onEnded={onEnded} onFailed={fail} />
  }
  if (clip.playback.kind === 'x_post') return <XPostPlayer key={attempt} clip={clip} onFailed={fail} />
  return null
}

// ---------------------------------------------------------------------------- Watch all

// Plays the section's playable highlights in order in one player, updating the matchup, score,
// headline, time and link with each clip. The queue is snapshotted on start: new arrivals show
// as a count and never interrupt. Previous, Next and Stop; no loop; the page does not scroll.
export function WatchAll({ queue, describe }: {
  queue: HomeClip[]
  describe: (clip: HomeClip) => { matchup: string; score: string; status: string; link: string }
}) {
  const player = usePlayer()
  const list = queue.filter(advances)
  if (!player) return null
  const s = player.session
  if (!s || s.mode !== 'all') {
    if (!list.length) return null
    return (
      <button type="button" onClick={() => player.watchAll(list)}
        className="inline-flex items-center gap-2 rounded-full bg-lp-accent px-4 py-2 text-sm font-extrabold text-lp-on-accent hover:opacity-90">
        <PlayIcon /> Watch all <span className="font-semibold opacity-80">{list.length}</span>
      </button>
    )
  }
  const clip = s.queue[s.index]
  const info = describe(clip)
  const snapshot = new Set(s.queue.map(clipKey))
  const arrived = list.filter((c) => !snapshot.has(clipKey(c))).length
  return (
    <section aria-label="Watch all highlights" className="space-y-2">
      {s.done ? (
        <div role="status" className="flex items-center justify-between rounded-lg bg-lp-sunk p-4 text-sm text-lp-muted">
          {s.done === 'end' ? `Watched all ${s.queue.length} highlights.` : 'Playback stopped after clips failed to load.'}
          <button type="button" onClick={player.stop} className="font-bold text-lp-accent hover:underline">Close</button>
        </div>
      ) : (
        <ClipPlayer clip={clip} onEnded={() => player.ended(clip)} onFailed={() => player.failed(clip)} />
      )}
      <div aria-live="polite" className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="min-w-0">
          <div className="text-xs font-bold uppercase tracking-wider text-lp-muted">
            {info.matchup} · <span className="tabular-nums">{info.score}</span> · {info.status}
          </div>
          <div className="text-sm font-bold text-lp-text">{clip.headline}</div>
          <div className="text-xs text-lp-muted">Clip {s.index + 1} of {s.queue.length} · {sourceName(clip)}
            {clip.play_score?.clock ? ` · ${periodLabel(clip.league, clip.play_score.period)} ${clip.play_score.clock}` : ''}
            {' · '}<a href={info.link} className="font-bold text-lp-accent hover:underline">Game</a></div>
        </div>
        <div className="flex items-center gap-2 text-sm font-bold">
          <button type="button" onClick={() => player.step(-1)} disabled={s.index === 0}
            className="rounded-full bg-lp-sunk px-3 py-1.5 text-lp-text disabled:opacity-40">Previous</button>
          <button type="button" onClick={() => player.step(1)} disabled={s.index + 1 >= s.queue.length}
            className="rounded-full bg-lp-sunk px-3 py-1.5 text-lp-text disabled:opacity-40">Next</button>
          <button type="button" onClick={player.stop} className="rounded-full bg-lp-sunk px-3 py-1.5 text-lp-text">Stop</button>
        </div>
      </div>
      {arrived > 0 && <p className="text-xs font-semibold text-lp-muted">{arrived} new {arrived === 1 ? 'highlight' : 'highlights'} since you started</p>}
    </section>
  )
}

// ---------------------------------------------------------------------------- players

// The NHL goal player (development only, as on the game page). It is built in an effect and
// torn down in its cleanup, so React's development double mount (strict mode) ends with
// exactly one live player instead of a disposed one. If the browser blocks playback, one tap
// resumes it.
function BrightcovePlayer({ videoId, onEnded, onFailed }: { videoId: string; onEnded?: () => void; onFailed: () => void }) {
  const mount = useRef<HTMLDivElement>(null)
  const player = useRef<BcPlayer | undefined>(undefined)
  const handlers = useRef({ onEnded, onFailed })
  handlers.current = { onEnded, onFailed }
  const [blocked, setBlocked] = useState(false)
  const requested = useRef(videoId)
  const select = useRef<((id: string) => void) | undefined>(undefined)
  useEffect(() => {
    requested.current = videoId
    select.current?.(videoId)
  }, [videoId])
  useEffect(() => {
    let cancelled = false
    let el: HTMLElement | undefined
    let generation = 0
    const fail = () => { if (!cancelled) handlers.current.onFailed() }
    const build = () => {
      if (cancelled || !mount.current) return
      const bc = bcFactory()
      if (!bc) return fail()
      let current = requested.current
      el = playerElement(current)
      mount.current.appendChild(el)
      const p = bc(el, { autoplay: false, playsinline: true })
      player.current = p
      p.ready(() => {
        if (cancelled) return
        const play = () => {
          const revision = generation
          setBlocked(false)
          p.play?.()?.catch(() => { if (!cancelled && revision === generation) setBlocked(true) })
        }
        p.on('ended', () => {
          if (!cancelled && requested.current === current) handlers.current.onEnded?.()
        })
        p.on('error', fail)
        // Watch all changes the catalog entry in the same player. Ignore a slow
        // Previous/Next response if the viewer has already selected another clip.
        select.current = id => {
          const revision = ++generation
          if (id === current) return play()
          if (!p.catalog) return fail()
          p.catalog.getVideo(id, (error, media) => {
            if (cancelled || revision !== generation) return
            if (error || !media) return fail()
            current = id
            p.catalog!.load(media)
            play()
          })
        }
        select.current(requested.current)
      })
    }
    // The first Strict Mode mount is disposed before the provider touches the DOM.
    Promise.resolve(loadBrightcove()).then(build).catch(fail)
    return () => {
      cancelled = true
      select.current = undefined
      try { player.current?.dispose() } catch { /* already gone */ }
      player.current = undefined
      el?.remove()
    }
  }, [])
  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-lg bg-black">
      <div ref={mount} className="h-full w-full" />
      {blocked && (
        <button type="button" onClick={() => { setBlocked(false); player.current?.play?.()?.catch(() => setBlocked(true)) }}
          className="absolute inset-0 flex items-center justify-center bg-black/60 text-sm font-extrabold text-white">
          <span className="rounded-full bg-lp-accent px-4 py-2 text-lp-on-accent">Tap to resume</span>
        </button>
      )}
    </div>
  )
}

type WidgetWindow = Window & { twttr?: { widgets?: { load: (el: HTMLElement) => void } } }

// X's own widget renders the post and its video. widgets.js loads only after Play.
function XPostPlayer({ clip, onFailed }: { clip: HomeClip; onFailed: () => void }) {
  const box = useRef<HTMLDivElement>(null)
  const fail = useRef(onFailed)
  fail.current = onFailed
  useEffect(() => {
    const el = box.current
    if (!el || clip.playback.kind !== 'x_post') return
    const quote = document.createElement('blockquote')
    quote.className = 'twitter-tweet'
    quote.dataset.dnt = 'true'
    quote.dataset.theme = document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark'
    const link = document.createElement('a')
    link.href = clip.source_url
    link.textContent = `View @${clip.playback.author} on X`
    link.target = '_blank'
    link.rel = 'noopener noreferrer'
    quote.append(link)
    el.replaceChildren(quote)
    const widgets = (window as WidgetWindow).twttr?.widgets
    const src = 'https://platform.twitter.com/widgets.js'
    if (widgets) widgets.load(el)
    else if (!document.querySelector(`script[src="${src}"]`)) {
      const script = document.createElement('script')
      script.src = src
      script.async = true
      script.onerror = () => { script.remove(); fail.current() }
      document.head.append(script)
    }
    return () => el.replaceChildren()
  }, [clip])
  return <div ref={box} className="min-h-[200px] w-full text-sm text-lp-accent" />
}
