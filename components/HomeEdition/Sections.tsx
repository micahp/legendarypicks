import Link from 'next/link'
import { useEffect, useState } from 'react'
import type { AroundItem, Lead, ResearchCard, SlateGame, StoryCard, TrendingItem } from './types'
import { LEAGUE_LABEL, ago, clockCT, num, windowResult } from './format'
import { LineBars } from './ResearchChart'
import TeamChip from './TeamChip'
import MatchupBand, { storyTeams } from './MatchupBand'
import EditorialPhoto from './EditorialPhoto'
import { PhotoCredit, RecapPhoto, ScoreGraphic, useRecapImage } from '../News/RecapMedia'
import { getDeviceId } from '../../lib/deviceId'
import { flagLabel, flagOf } from './gameFeed'

export function SectionTitle({ children, href, more = 'View all' }: { children: React.ReactNode; href?: string; more?: string }) {
  return (
    <div className="mb-3 flex items-end justify-between gap-3">
      <h2 className="text-2xl font-black tracking-tight text-lp-text">{children}</h2>
      {href && <Link href={href} className="text-sm font-extrabold text-lp-accent hover:underline">{more} <span aria-hidden>→</span></Link>}
    </div>
  )
}

const Chip = TeamChip

const gameOf = (games: SlateGame[], league: string, id: string) => games.find((g) => g.league === league && g.game_id === id)

function Lock() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-lp-muted" aria-label="Pro">
      <rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 018 0v3" />
    </svg>
  )
}
export { Lock }

// Today's stories: the News game stories, titled by their lead where one exists. An NFL recap
// carries the free photo chosen for its headline, or LP's score graphic (components/News/RecapMedia).
export function TodayStories({ stories, games = [], title = "Today's stories" }: { stories: StoryCard[]; games?: SlateGame[]; title?: string }) {
  if (!stories.length) return null
  const [first, ...rest] = stories
  return (
    <section>
      <SectionTitle href="/news">{title}</SectionTitle>
      <div className="grid gap-4 sm:grid-cols-2">
        {[first, ...rest.slice(0, 3)].map((s, i) => <StoryTile key={s.id} s={s} wide={i === 0} games={games} />)}
      </div>
    </section>
  )
}

function StoryTile({ s, wide, games }: { s: StoryCard; wide: boolean; games: SlateGame[] }) {
  const teams = s.title.split(/ vs\. | defeats | at /)
  const recap = useRecapImage(s.kind === 'recap' && s.fallback !== undefined ? s.image : null)
  const picture = s.kind === 'recap' && s.fallback !== undefined
    ? (recap.shown
      ? <div className="relative -mx-4 -mt-4 mb-3 aspect-video"><RecapPhoto image={recap.shown} onError={recap.fail} /></div>
      : s.fallback
        ? <div className="-mx-4 -mt-4 mb-3 aspect-video"><ScoreGraphic fallback={s.fallback} /></div>
        : <MatchupBand league={s.league} game={gameOf(games, s.league, s.game_id)} names={storyTeams(s)} className="-mx-4 -mt-4 mb-3" />)
    : s.image
      ? <div className="relative -mx-4 -mt-4 mb-3 aspect-video"><EditorialPhoto image={s.image} /></div>
      : <MatchupBand league={s.league} game={gameOf(games, s.league, s.game_id)} names={storyTeams(s)} className="-mx-4 -mt-4 mb-3" />
  return (
    <div className={wide ? 'sm:col-span-2' : ''}>
      <Link href={s.link || `/game/${s.league}/${s.game_id}`}
        className="group block overflow-hidden rounded-2xl border border-lp-line bg-lp-card p-4 hover:border-lp-accent/50">
        {picture}
        <div className="mb-2 flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-lp-muted">
          <span>{LEAGUE_LABEL[s.league] || s.league}</span><span>·</span>
          <span>{s.kind === 'recap' ? 'Recap' : 'Preview'}</span>
          {s.story_time && <><span>·</span><span className="normal-case tracking-normal">{ago(s.story_time)}</span></>}
        </div>
        <h3 className={`font-black leading-tight tracking-tight text-lp-text group-hover:underline ${wide ? 'text-2xl' : 'text-lg'}`}>{s.title}</h3>
        {s.excerpt && <p className="mt-2 line-clamp-3 text-sm text-lp-muted">{s.excerpt}</p>}
        <div className="mt-3 text-xs font-semibold text-lp-muted">
          {s.lead?.featured?.player
            ? <>Featured prop · {s.lead.featured.player} · {s.lead.featured.market_label} {s.lead.featured.line !== undefined ? num(s.lead.featured.line) : ''}</>
            : teams.length > 1 ? 'Game story · Matchup · Related props' : 'Game story'}
        </div>
      </Link>
      {recap.shown && <PhotoCredit image={recap.shown} className="mt-1 px-1" />}
    </div>
  )
}

// Statistical discoveries: the other games' leads, each with its last-five chart.
// A discovery tile's photo: the story crop, else any other photo of the player on the card.
export const storyPhoto = (l: Lead) => l.images?.story || l.images?.hero || l.images?.mobile || null

export function Discoveries({ leads, games = [] }: { leads: Lead[]; games?: SlateGame[] }) {
  if (!leads.length) return null
  return (
    <section>
      <SectionTitle>Statistical discoveries</SectionTitle>
      <div className="grid gap-4 sm:grid-cols-2">
        {leads.map((l) => {
          const f = l.featured
          const w5 = f.windows.find((w) => w.games === 5)
          const wl = f.windows[f.windows.length - 1]
          return (
            <article key={`${l.league}:${l.game_id}`} className="flex flex-col overflow-hidden rounded-2xl border border-lp-line bg-lp-card p-4">
              {storyPhoto(l)
                ? <div className="relative -mx-4 -mt-4 mb-3 aspect-video"><EditorialPhoto image={storyPhoto(l)!} /></div>
                : <MatchupBand league={l.league} game={gameOf(games, l.league, l.game_id)} className="-mx-4 -mt-4 mb-3" />}
              <div className="mb-1 flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-lp-muted">
                <span>{LEAGUE_LABEL[l.league] || l.league.toUpperCase()}</span><span>·</span>
                <span>{l.current?.phase.toUpperCase() || (l.frozen ? 'Before the game' : `${clockCT(l.start_time)} CT`)}</span>
              </div>
              <Link href={l.links.share}><h3 className="text-lg font-black leading-tight tracking-tight text-lp-text hover:underline">{l.headline}</h3></Link>
              {l.current && <p className="mt-2 text-sm text-lp-muted">Pregame research · {f.player} · {f.market_label} {num(f.line)}</p>}
              <div className="mt-2"><LineBars bars={f.chart} line={f.line} height={130} /></div>
              <div className="mt-1 flex items-center justify-between text-xs text-lp-muted">
                <span><Chip league={l.league} team={f.team} /> {f.market_label} · {f.provider}</span>
                {w5 && wl && <span className="font-bold tabular-nums text-lp-text">L5 {windowResult(w5, l.league).percent} · L{wl.games} {windowResult(wl, l.league).percent}</span>}
              </div>
              <Link href={f.player_id ? l.links.history : l.links.share}
                className="mt-3 text-sm font-extrabold text-lp-accent hover:underline">Explore {f.player.split(' ').slice(-1)[0]}&apos;s history <span aria-hidden>→</span></Link>
            </article>
          )
        })}
      </div>
    </section>
  )
}

// Around the leagues: injury, trade and staff items from the news store.
export function AroundTheLeagues({ items }: { items: AroundItem[] }) {
  if (!items.length) return null
  const label: Record<string, string> = { injury: 'Injury', trade: 'Transaction', staff: 'Staff' }
  return (
    <section>
      <SectionTitle href="/news">Around the leagues</SectionTitle>
      <ul className="divide-y divide-lp-line rounded-2xl border border-lp-line bg-lp-card">
        {items.map((it) => (
          <li key={it.url}>
            <a href={it.url} target="_blank" rel="noopener noreferrer" className="flex items-start gap-3 p-4 hover:bg-lp-sunk">
              <span className="mt-0.5 w-12 shrink-0 text-[11px] font-black uppercase text-lp-muted">{LEAGUE_LABEL[it.league] || it.league}</span>
              <span className="min-w-0 flex-1">
                <span className="block font-bold leading-snug text-lp-text">{it.headline}</span>
                <span className="mt-1 block text-xs text-lp-muted">{label[it.layer] || it.layer} · {it.source.replace(/-.*/, '').toUpperCase()} · {ago(it.published)}</span>
              </span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  )
}

// A canceled, postponed or suspended game shows that status, never a score or "Final".
const blocked = (g: SlateGame) => ['canceled', 'postponed', 'suspended'].includes(flagOf(g) || '')

// Sidebar: Today's games.
export function TodaysGames({ games }: { games: SlateGame[] }) {
  if (!games.length) return null
  return (
    <section>
      <SectionTitle href="/scores" more="Scores">Today&apos;s games</SectionTitle>
      <ul className="divide-y divide-lp-line rounded-2xl border border-lp-line bg-lp-card">
        {games.map((g) => (
          <li key={`${g.league}:${g.game_id}`}>
            <Link href={g.link} className="flex items-center gap-3 px-4 py-3 hover:bg-lp-sunk">
              <span className="w-11 text-[10px] font-black uppercase text-lp-muted">{LEAGUE_LABEL[g.league]}</span>
              <span className="min-w-0 flex-1 space-y-1">
                {[g.away, g.home].map((t) => (
                  <span key={t.abbrev} className="flex items-center gap-2 text-sm">
                    <Chip league={g.league} team={t.abbrev} />
                    <span className="truncate font-semibold text-lp-text">{t.nickname || t.name}</span>
                    {g.state !== 'pre' && !blocked(g) && t.score !== null && <span className="ml-auto tabular-nums font-bold text-lp-text">{num(t.score)}</span>}
                  </span>
                ))}
              </span>
              <span className={`w-20 text-right text-xs ${g.state === 'in' && !blocked(g) ? 'font-bold text-lp-live' : 'text-lp-muted'}`}>
                {blocked(g) ? flagLabel(flagOf(g)) : g.state === 'pre' ? `${flagOf(g) === 'delayed' ? 'Delayed · ' : ''}${clockCT(g.start_time)}` : g.state === 'in' ? (g.status_detail || 'Live') : 'Final'}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

// Sidebar: the free cards as a compact list.
export function FreeResearchToday({ cards }: { cards: ResearchCard[] }) {
  if (!cards.length) return null
  return (
    <section>
      <SectionTitle href="#research" more="All props">Free research today</SectionTitle>
      <ul className="divide-y divide-lp-line rounded-2xl border border-lp-line bg-lp-card">
        {cards.map((c) => {
          const w5 = c.windows.find((w) => w.games === 5)
          const wl = c.windows[c.windows.length - 1]
          return (
            <li key={`${c.player_id}:${c.market}`}>
              <Link href={c.history} className="flex items-center gap-3 px-4 py-3 hover:bg-lp-sunk">
                <Chip league={c.league} team={c.team} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-extrabold text-lp-text">{c.player}</span>
                  <span className="block text-xs text-lp-muted">{c.frozen && 'Pregame · '}{c.market_label} · {num(c.line)} · {c.provider.replace(' (via RotoWire)', '')}</span>
                </span>
                {w5 && wl && (
                  <span className="text-right">
                    <span className="block text-sm font-black tabular-nums text-lp-text">{windowResult(w5, c.league).percent}</span>
                    <span className="block text-[10px] tabular-nums text-lp-muted">L5 · L{wl.games} {windowResult(wl, c.league).percent}</span>
                  </span>
                )}
              </Link>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

// Sidebar: research opened most today. Absent until people open research.
export function TrendingResearch({ items }: { items: TrendingItem[] }) {
  if (!items.length) return null
  return (
    <section>
      <SectionTitle href="#research">Trending research</SectionTitle>
      <ul className="divide-y divide-lp-line rounded-2xl border border-lp-line bg-lp-card">
        {items.map((t) => (
          <li key={`${t.player_id}:${t.market}`}>
            <Link href={t.history} className="flex items-center gap-3 px-4 py-3 hover:bg-lp-sunk">
              {t.team && <Chip league={t.league} team={t.team} />}
              <span className="min-w-0 flex-1">
                <span className="block truncate font-extrabold text-lp-text">{t.player || `Player ${t.player_id}`}</span>
                <span className="block text-xs text-lp-muted">{t.market_label}{t.line !== null ? ` — ${num(t.line)}` : ''} · opened {t.opens} {t.opens === 1 ? 'time' : 'times'} today</span>
              </span>
              {t.free ? <span className="text-[10px] font-black uppercase text-lp-accent">Free</span> : <Lock />}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

// Sidebar: this device's open predictions on Predict (no web accounts yet).
interface Pick { league: string; matchKey: string; side: string; teamA?: string; teamB?: string; lockAt?: string | number | null; result?: string | null }
// Home passes the picks For You already read (one request for both) and the picks For You shows,
// which this list then leaves out so the same pick is not shown twice. Alone, it reads them itself.
export function YourPicks({ shared, hide = [] }: { shared?: Pick[] | null | undefined; hide?: string[] } = {}) {
  const [own, setPicks] = useState<Pick[] | null>(null)
  useEffect(() => {
    if (shared !== undefined) return
    let live = true
    fetch('/api/sports/picks/me?leagues=nfl,nba,nhl,ncaaf', { headers: { 'X-Device-Id': getDeviceId() } })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((d) => { if (live) setPicks(Array.isArray(d?.picks) ? d.picks : []) })
      .catch(() => { if (live) setPicks(null) })
    return () => { live = false }
  }, [shared])
  const picks = shared !== undefined ? shared : own
  if (!picks) return null
  const open = picks.filter((p) => !p.result && !hide.includes(p.matchKey))
  return (
    <section>
      <SectionTitle href="/compete" more="Compete">Your picks</SectionTitle>
      <div className="rounded-2xl border border-lp-line bg-lp-card p-4">
        {open.length ? (
          <ul className="space-y-2">
            {open.slice(0, 4).map((p) => (
              <li key={p.matchKey} className="flex justify-between text-sm">
                <span className="font-semibold text-lp-text">{p.side === 'A' ? p.teamA : p.teamB}</span>
                <span className="text-lp-muted">{LEAGUE_LABEL[p.league] || p.league} · {clockCT(typeof p.lockAt === 'number' ? new Date(p.lockAt).toISOString() : p.lockAt)}</span>
              </li>
            ))}
          </ul>
        ) : picks.some((p) => !p.result && hide.includes(p.matchKey)) ? (
          <p className="text-sm text-lp-muted">Your open picks are in For You. <Link href="/predict" className="font-bold text-lp-accent">Pick more games →</Link></p>
        ) : (
          <p className="text-sm text-lp-muted">No open picks on this device. <Link href="/predict" className="font-bold text-lp-accent">Pick today&apos;s games →</Link></p>
        )}
      </div>
    </section>
  )
}
