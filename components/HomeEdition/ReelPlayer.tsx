import { useEffect, useRef, useState } from 'react'

interface Player { destroy(): void; playVideo(): void }
type API = { Player: new (el: HTMLElement, options: object) => Player }
let loading: Promise<API> | undefined

// Load the official API only on Play. Other pages may already have loaded it.
function youtube(): Promise<API> {
  const read = () => (window as Window & { YT?: API }).YT
  if (read()?.Player) return Promise.resolve(read()!)
  if (loading) return loading
  loading = new Promise<API>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://www.youtube.com/iframe_api'
    const poll = window.setInterval(() => {
      if (read()?.Player) {
        clearInterval(poll)
        clearTimeout(timeout)
        resolve(read()!)
      }
    }, 100)
    const failure = () => {
      clearTimeout(timeout)
      clearInterval(poll)
      script.remove()
      loading = undefined
      reject(new Error('Player unavailable'))
    }
    const timeout = window.setTimeout(failure, 12000)
    script.onerror = failure
    document.head.appendChild(script)
  })
  return loading
}

// YouTube's error codes 101 and 150 mean the owner turned off playback on other sites. Retrying
// cannot help, so the caller shows the publisher link instead.
export const refused = (code?: number) => code === 101 || code === 150

export default function ReelPlayer({ id, ended, failed }: { id: string; ended?: () => void; failed: (code?: number) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const player = useRef<Player | null>(null)
  const [blocked, setBlocked] = useState(false)
  const callbacks = useRef({ ended, failed })
  callbacks.current = { ended, failed }
  useEffect(() => {
    let done = false
    const finish = (error: boolean, code?: number) => {
      if (done) return
      done = true
      clearTimeout(timer)
      if (error) callbacks.current.failed(code)
      else callbacks.current.ended?.()
    }
    const timer = setTimeout(() => finish(true), 22000)
    youtube().then(api => {
      if (done || !box.current) return
      const mount = document.createElement('div')
      box.current.replaceChildren(mount)
      player.current = new api.Player(mount, {
        videoId: id, width: '100%', height: '100%',
        playerVars: { playsinline: 1, autoplay: 1, origin: window.location.origin, rel: 0 },
        events: {
          onError: ({ data }: { data: number }) => finish(true, data),
          onAutoplayBlocked: () => { if (!done) { clearTimeout(timer); setBlocked(true) } },
          onStateChange: ({ data }: { data: number }) => {
            if (done) return
            if (data === 0) finish(false)
            if (data === 1) { clearTimeout(timer); setBlocked(false) }
          },
        },
      })
    }).catch(() => finish(true))
    return () => { done = true; clearTimeout(timer); player.current?.destroy(); player.current = null }
  }, [id])
  return <div className="relative aspect-video w-full overflow-hidden rounded-lg bg-black">
    <div ref={box} className="h-full w-full" />
    {blocked && <button className="absolute inset-0 text-white bg-black/60" onClick={() => player.current?.playVideo()}>Tap to resume</button>}
  </div>
}
