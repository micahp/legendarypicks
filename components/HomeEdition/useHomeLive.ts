import { useEffect, useRef, useState } from 'react'
import { hockeyDate } from '../../lib/nhlGoals'
import { mergeLive, nhlClips, type NhlDay } from './gameFeed'
import type { Edition, HomeClip, LiveFeed } from './types'

const LIVE_MS = 60000

// The homepage's live refresh (HOMEPAGE-LIVE-UPCOMING-PAST.md, Implementation map): one
// GET /api/home/live per visible page on the live cadence, paused while the tab is hidden and
// run again on return. No request per card and no request triggered by scrolling. On
// development, the NHL goal player's feed adds one request per hockey date on the slate.
export function useHomeLive(edition: Edition | null): { live: LiveFeed | null; clips: HomeClip[] } {
  const [live, setLive] = useState<LiveFeed | null>(null)
  const [nhl, setNhl] = useState<NhlDay[]>([])
  const latest = useRef<LiveFeed | null>(null)
  const current = useRef<Edition | null>(edition)
  current.current = edition
  const ready = !!edition

  // Started once the edition is on screen; a later edition re-read does not restart it.
  useEffect(() => {
    if (!ready) return
    const ctl = new AbortController()
    let busy = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const active = (feed: LiveFeed | null) => (feed?.scoreboard || current.current?.scoreboard || [])
      .some((g) => g.state === 'in' || g.state === 'pre')

    async function refresh() {
      if (busy || document.hidden) return
      busy = true
      try {
        const r = await fetch('/api/home/live', { signal: ctl.signal })
        if (!r.ok) throw new Error(String(r.status))
        const next: LiveFeed = await r.json()
        if (!Array.isArray(next?.scoreboard) || !Array.isArray(next?.clips)) throw new Error('bad live payload')
        latest.current = mergeLive(latest.current, next)
        setLive(latest.current)
        if (process.env.NODE_ENV === 'development') await refreshNhl(latest.current)
      } catch (e: any) {
        // Keep the last good data on screen; the next tick tries again.
        if (e?.name !== 'AbortError') console.warn('Home live refresh failed', e)
      } finally {
        busy = false
        clearTimeout(timer)
        if (!ctl.signal.aborted && active(latest.current)) timer = setTimeout(refresh, LIVE_MS)
      }
    }

    async function refreshNhl(feed: LiveFeed) {
      const days = Array.from(new Set(feed.scoreboard
        .filter((g) => g.league === 'nhl' && (g.state === 'in' || g.state === 'post'))
        .map((g) => hockeyDate(g.start_time)).filter(Boolean)))
      const out: NhlDay[] = []
      for (const day of days) {
        try {
          const r = await fetch('/api/nhl-goals?' + new URLSearchParams({ day }), { signal: ctl.signal })
          if (r.ok) {
            const body = await r.json()
            if (body && Array.isArray(body.games)) out.push({ day, games: body.games })
          }
        } catch { /* the NHL player is optional; ESPN links stay */ }
      }
      if (!ctl.signal.aborted) setNhl(out)
    }

    const onVisible = () => { if (!document.hidden) refresh() }
    refresh()
    document.addEventListener('visibilitychange', onVisible)
    return () => { ctl.abort(); clearTimeout(timer); document.removeEventListener('visibilitychange', onVisible) }
  }, [ready])

  const games = live?.scoreboard || edition?.scoreboard || []
  return { live, clips: [...(live?.clips || []), ...nhlClips(nhl, games)] }
}
