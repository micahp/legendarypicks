import { LeagueSection } from '../News/LeagueSection'
import type { LeagueNews } from '../News/LeagueSection'

/**
 * The league hub's News tab.
 *
 * The shared editorial section fetches the same league feed as /news. Legacy
 * analysis can fail or load independently without hiding publisher news.
 */
export default function NewsTab({
  league,
  news,
  loading,
  error,
  showLeague = false,
}: {
  league: string
  news: LeagueNews | null
  loading: boolean
  error: string | null
  showLeague?: boolean
}) {
  return (
    <div className="space-y-3">
      <LeagueSection
        league={league}
        showLeague={showLeague}
        data={news ?? { conversations: [], narratives: [], granular: [], other: 0 }}
      />
      {loading && <p className="text-sm text-zinc-400">Loading analysis…</p>}
      {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
    </div>
  )
}
