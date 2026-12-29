// The NHL's Brightcove goal player (development evaluation only; see pages/api/nhl-goals.ts).
// One script per page, loaded on the first Play. Players are built in an effect and disposed in
// its cleanup (components/Game/NhlGoals.tsx, components/HomeEdition/HomePlayer.tsx), so React's
// development double mount leaves exactly one live player.
export const BRIGHTCOVE_ACCOUNT = '6415718365001'
export const BRIGHTCOVE_PLAYER = 'D3UCGynRWU'
export const PLAYER_ROOT = `https://players.brightcove.net/${BRIGHTCOVE_ACCOUNT}/${BRIGHTCOVE_PLAYER}_default`

export type BcPlayer = {
  ready: (cb: () => void) => void
  on: (event: 'ended' | 'error', cb: () => void) => void
  play?: () => Promise<void> | undefined
  dispose: () => void
  catalog?: {
    getVideo: (id: string, cb: (error: unknown, media?: object) => void) => void
    load: (media: object) => void
  }
}
export type BcFactory = (el: HTMLElement, o: { autoplay: boolean; playsinline: boolean }) => BcPlayer
export const bcFactory = () => (window as Window & { bc?: BcFactory }).bc

let script: Promise<void> | null = null

// Resolves once window.bc exists. Returns null when it already does, so a caller can build
// the player in the same render pass.
export function loadBrightcove(): Promise<void> | null {
  if (bcFactory()) return null
  if (!script) {
    script = new Promise<void>((resolve, reject) => {
      const el = document.createElement('script')
      el.src = PLAYER_ROOT + '/index.min.js'
      el.async = true
      el.onload = () => resolve()
      el.onerror = () => { el.remove(); script = null; reject(new Error('player script failed')) }
      document.head.append(el)
    })
  }
  return script
}

// The <video-js> element the factory turns into a player.
export function playerElement(videoId: string): HTMLElement {
  const el = document.createElement('video-js')
  el.className = 'h-full w-full'
  el.setAttribute('controls', '')
  el.setAttribute('playsinline', '')
  el.setAttribute('data-account', BRIGHTCOVE_ACCOUNT)
  el.setAttribute('data-player', BRIGHTCOVE_PLAYER)
  el.setAttribute('data-embed', 'default')
  el.setAttribute('data-video-id', videoId)
  return el
}
