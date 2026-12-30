import Head from 'next/head'
import Link from 'next/link'
import { useRouter } from 'next/router'
import { useEffect, useState } from 'react'
import { track } from '../lib/discoveryClient'

// The PWHL on the website: standings, a team's roster and its latest games, from Legendary Picks'
// own PWHL routes (backend/routers/pwhl.py). It is where a followed PWHL team or athlete opens
// (docs/specifications/MOBILE-ONBOARDING.md: a Follow needs a working page). The app has the same
// screens (mobile/NativeLeagues.js League "pwhl" and Roster).
type Row = { team_id: string; name: string; regulation_wins: string; non_reg_wins: string; losses: string; non_reg_losses: string; points: number; games_played: string }
type Player = { id: string; name: string; position: string; number: string }
type Game = { game_id: string; date: string; state: string; status: string; home: { id: string; name: string; score: string }; away: { id: string; name: string; score: string }; venue?: string }

function useJson<T>(url: string | null): { data: T | null; failed: boolean } {
  const [state, set] = useState<{ data: T | null; failed: boolean }>({ data: null, failed: false })
  useEffect(() => {
    if (!url) return
    const ctl = new AbortController()
    set({ data: null, failed: false })
    fetch(url, { signal: ctl.signal }).then(async (r) => { if (!r.ok) throw new Error(String(r.status)); set({ data: await r.json(), failed: false }) })
      .catch((e) => { if (e?.name !== 'AbortError') set({ data: null, failed: true }) })
    return () => ctl.abort()
  }, [url])
  return state
}
const ymd = (d: Date) => [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')

export default function Pwhl() {
  const router = useRouter()
  const team = typeof router.query.team === 'string' ? router.query.team : null
  const standings = useJson<Row[]>('/api/pwhl/standings')
  const roster = useJson<Player[]>(team ? `/api/pwhl/teams/${encodeURIComponent(team)}/roster` : null)
  const [days] = useState(() => { const t = new Date(); const y = new Date(t); y.setDate(t.getDate() - 1); return [ymd(y), ymd(t)] })
  const yesterday = useJson<Game[]>(`/api/pwhl/games?date=${days[0]}`)
  const today = useJson<Game[]>(`/api/pwhl/games?date=${days[1]}`)
  const rows = Array.isArray(standings.data) ? standings.data : []
  const current = rows.find((r) => String(r.team_id) === team)
  useEffect(() => { if (team) track({ action: 'open', entity: 'team:pwhl:' + team, sport: 'hockey', surface: 'web_pwhl' }) }, [team])
  const games = [...(Array.isArray(yesterday.data) ? yesterday.data : []), ...(Array.isArray(today.data) ? today.data : [])]
    .filter((g) => !team || g.home.id === team || g.away.id === team)
  return (
    <>
      <Head><title>{current ? `${current.name} · PWHL` : 'PWHL'} · Legendary Picks</title></Head>
      <div className="space-y-8">
        <div>
          <p className="text-xs font-black uppercase tracking-wide text-lp-accent">PWHL · Women’s pro hockey</p>
          <h1 className="text-4xl font-black text-lp-text">{current ? current.name : 'PWHL standings'}</h1>
          {team && <Link href="/pwhl" className="text-sm font-semibold text-lp-accent">All teams</Link>}
        </div>
        <section>
          <h2 className="mb-2 text-xl font-black text-lp-text">{team ? 'Latest games' : 'Yesterday and today'}</h2>
          {!games.length && <p className="text-lp-muted">{yesterday.failed && today.failed ? 'Games are unavailable right now.' : 'No games yesterday or today.'}</p>}
          <ul>
            {games.map((g) => (
              <li key={g.game_id} className="border-t border-lp-line py-2.5 text-lp-text">
                {g.away.name} {g.state === 'pre' ? '' : g.away.score} at {g.home.name} {g.state === 'pre' ? '' : g.home.score}
                <span className="ml-2 text-sm text-lp-muted">{g.state === 'pre' ? new Date(g.date).toLocaleString() : g.status}{g.venue ? ` · ${g.venue.split(' | ')[0]}` : ''}</span>
              </li>
            ))}
          </ul>
        </section>
        {team ? (
          <section>
            <h2 className="mb-2 text-xl font-black text-lp-text">Roster</h2>
            {roster.failed && <p className="text-lp-muted">The roster is unavailable right now.</p>}
            <ul className="grid gap-x-6 sm:grid-cols-2">
              {(Array.isArray(roster.data) ? roster.data : []).map((pl) => (
                <li key={pl.id} className="flex justify-between border-t border-lp-line py-2 text-lp-text">
                  <span>{pl.name}</span><span className="text-sm text-lp-muted">#{pl.number} · {pl.position}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : (
          <section>
            {standings.failed && <p className="text-lp-muted">Standings are unavailable right now.</p>}
            <table className="w-full text-left">
              <thead><tr className="text-sm text-lp-muted"><th className="py-2">Team</th><th>GP</th><th>W</th><th>L</th><th>OTL</th><th>PTS</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.team_id} className="border-t border-lp-line text-lp-text">
                    <td className="py-2"><Link href={`/pwhl?team=${r.team_id}`} className="font-bold hover:text-lp-accent">{r.name}</Link></td>
                    <td>{r.games_played}</td><td>{Number(r.regulation_wins) + Number(r.non_reg_wins)}</td><td>{r.losses}</td><td>{r.non_reg_losses}</td><td>{r.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </div>
    </>
  )
}
