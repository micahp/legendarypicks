import { useEffect, useState } from 'react'
import { authFetch } from '../../lib/session'
import PropChart, { PropHistory } from './PropChart'

type HistoryState = 'loading' | 'unavailable' | 'error' | PropHistory

export default function PropHistoryPanel({ playerId, league, market, side, line }: {
  playerId: number; league: string; market: string; side: string; line: number
}) {
  const params = new URLSearchParams({
    player_id: String(playerId), league, market, side, line: String(line),
  })
  const url = `/api/props/history?${params}`
  const [result, setResult] = useState<{ url: string; state: HistoryState } | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const request = new AbortController()
    authFetch(url, { signal: request.signal })
      .then(async response => {
        if (!response.ok) throw new Error(`History request failed (${response.status})`)
        const data: PropHistory = await response.json()
        if (!request.signal.aborted) {
          setResult({ url, state: data.locked || data.games?.length ? data : 'unavailable' })
        }
      })
      .catch(() => {
        if (!request.signal.aborted) setResult({ url, state: 'error' })
      })
    return () => request.abort()
  }, [url, attempt])

  const state = result?.url === url ? result.state : 'loading'
  if (typeof state !== 'string') return <PropChart data={state} />
  return (
    <div className="py-3 text-xs text-zinc-400" role="status">
      {state === 'loading' && 'Loading prop history…'}
      {state === 'unavailable' && 'No game history available for this prop.'}
      {state === 'error' && (
        <>
          Couldn’t load prop history.{' '}
          <button type="button" className="font-medium text-emerald-400 hover:text-emerald-300" onClick={() => {
            setResult(null)
            setAttempt(value => value + 1)
          }}>Retry</button>
        </>
      )}
    </div>
  )
}
