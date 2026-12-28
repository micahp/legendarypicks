import Link from 'next/link'
import { useRouter } from 'next/router'
import type { LockedHistory } from '../../lib/session'

function day(iso?: string | null) {
  if (!iso) return null
  const d = new Date(`${iso}T12:00:00Z`)
  return Number.isNaN(d.getTime()) ? null : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// What a reader without Legendary Pro sees in place of a history chart while the Pro gate is on:
// what research exists for this line and what subscribing unlocks. Never a "no data" message,
// so a locked line is never mistaken for missing coverage (docs/STRATEGY-monetization.md).
export default function LockedResearch({ info, compact = false }: { info: LockedHistory; compact?: boolean }) {
  const router = useRouter()
  const back = router?.asPath || '/'
  const n = info.games_available ?? 0
  const from = day(info.first_game)
  const to = day(info.latest_game)
  const href = `/pro?return_to=${encodeURIComponent(back)}`
  if (compact) {
    return (
      <Link href={href} className="inline-flex items-center gap-1 text-xs font-bold text-emerald-400 hover:underline" aria-label="Unlock with Legendary Pro">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 018 0v4" /></svg>
        Pro
      </Link>
    )
  }
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950/40 p-4" role="region" aria-label="Locked research">
      <div className="flex items-center gap-2 text-sm font-bold text-zinc-100">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 018 0v4" /></svg>
        Full history is part of Legendary Pro
      </div>
      <p className="mt-1 text-sm text-zinc-400">
        {n > 0
          ? `${n} ${n === 1 ? 'game' : 'games'} of history${from && to ? `, ${from} to ${to}` : ''}, each read against this line, with last 5, 10 and 20 and the full chart.`
          : 'Pro unlocks the game-by-game history behind this line and its last 5, 10 and 20.'}
        {' '}Today’s free research cards are open on the homepage.
      </p>
      <Link href={href} className="mt-3 inline-block rounded-lg bg-emerald-500 px-3 py-2 text-sm font-extrabold text-zinc-950 hover:opacity-90">
        Unlock with Pro
      </Link>
    </div>
  )
}
