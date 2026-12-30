// Home's own reads beyond the edition (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md):
// the editorial news for Top Stories and Around the Leagues, and what other fans picked for the
// games whose pick the fan sees. Each is one request, started after the edition is on screen, so a
// news failure never holds up scores or props; a failed read keeps what was shown.
import { useEffect, useState } from 'react'
import type { Counts, Editorial } from './homeOrder'

const NEWS_MS = 10 * 60000

export function useEditorial(leagues: string[]): Editorial | null | 'error' {
  const [news, setNews] = useState<Editorial | null | 'error'>(null)
  const param = leagues.join(',')
  useEffect(() => {
    const ctl = new AbortController()
    let loaded = false
    const load = () => {
      if (loaded && document.hidden) return
      fetch(`/api/news/editorial?leagues=${encodeURIComponent(param)}`, { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then((d) => { loaded = true; setNews({ featured: Array.isArray(d?.featured) ? d.featured : [], latest: Array.isArray(d?.latest) ? d.latest : [] }) })
        .catch((e) => { if (e?.name !== 'AbortError' && !loaded) setNews('error') })
    }
    load()
    const timer = setInterval(load, NEWS_MS)
    return () => { ctl.abort(); clearInterval(timer) }
  }, [param])
  return news
}

// GET /api/sports/crowd for each key (league:gameId), at most six, once per change of the set.
export function useCrowd(keys: string[]): Record<string, Counts> {
  const [counts, setCounts] = useState<Record<string, Counts>>({})
  const joined = Array.from(new Set(keys)).slice(0, 6).sort().join('|')
  useEffect(() => {
    if (!joined) return
    const ctl = new AbortController()
    Promise.allSettled(joined.split('|').map((key) => {
      const league = key.split(':')[0]
      return fetch(`/api/sports/crowd?${new URLSearchParams({ league, matchKey: key })}`, { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
        .then((c) => [key, c] as const)
    })).then((results) => {
      if (ctl.signal.aborted) return
      const ok = results.flatMap((r) => (r.status === 'fulfilled' && Number.isFinite(r.value[1]?.total) ? [r.value] : []))
      setCounts((prev) => ({ ...prev, ...Object.fromEntries(ok) }))
    })
    return () => ctl.abort()
  }, [joined])
  return counts
}
