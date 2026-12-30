import Link from 'next/link'
import { useEffect, useState } from 'react'
import { authFetch } from '../../lib/session'
import TeamLogo from '../TeamLogo'
import { FeaturedControls, useCardSwipe } from '../FeaturedCarousel'
import { LineBars, Windows } from '../HomeEdition/ResearchChart'
import { stampCT } from '../HomeEdition/format'
import EditorialPhoto from '../HomeEdition/EditorialPhoto'
import { ScoreGraphic } from '../News/RecapMedia'
import { nbaSeasonEndYear, type PropHistory } from '../Props/PropChart'
import type { Edition, Lead, LiveFeed, SlateGame, StoryCard } from '../HomeEdition/types'
import type { Payload, Game } from './NbaModelTab'
import type { LeadersData, StatChange } from './types'
import { formatMetric, formatSignedMetric } from './presentation'
import { forecastFor, nbaSlate } from './nbaFeed'

const title = 'text-2xl font-black leading-tight tracking-tight'
const meta = 'flex flex-wrap items-center justify-between gap-2 text-xs font-bold text-zinc-400'
const accent = 'text-emerald-400'
const filters = ['All', 'Trending Stats', 'Props', 'Model', 'Stories']
type Story = { game_id: string; league: string; phase: string; headline?: string; story: string; pregame?: { story: string } }
type Read<T> = { url: string; value?: T; error?: boolean }

// Independent reads keep a slow preview from holding up the scoreboard.
// A changed URL immediately discards the old result, including on carousel swipes.
function useRead<T>(url: string, seconds = 300) {
  const [state, set] = useState<Read<T>>({ url: '' })
  useEffect(() => {
    if (!url) { set({ url: '' }); return }
    let closed = false
    let pending: AbortController | undefined
    async function load() {
      if (document.hidden || pending) return
      const ctl = pending = new AbortController()
      const timeout = setTimeout(() => ctl.abort(), 15000)
      try {
        const get = url.startsWith('/api/props/history?') ? authFetch : fetch
        const response = await get(url, { signal: ctl.signal })
        if (!response.ok) throw new Error(String(response.status))
        const value = await response.json()
        if (!closed) set({ url, value })
      } catch {
        if (!closed) set({ url, error: true })
      } finally { clearTimeout(timeout); pending = undefined }
    }
    load()
    const timer = setInterval(load, seconds * 1000)
    document.addEventListener('visibilitychange', load)
    return () => {
      closed = true
      pending?.abort()
      clearInterval(timer)
      document.removeEventListener('visibilitychange', load)
    }
  }, [url, seconds])
  return state.url === url ? state : { url }
}

function Prop({ lead }: { lead: Lead }) {
  const f = lead.featured
  const season = nbaSeasonEndYear(lead.start_time)
  const params = new URLSearchParams({ player_id: String(f.player_id), market: f.market,
    line: String(f.line), side: 'over', league: 'nba', season: String(season) })
  const { value: h } = useRead<PropHistory>(season ? '/api/props/history?' + params : '')
  const projected = h && !h.locked && h.player_id === f.player_id && h.market === f.market &&
    h.league === 'nba' && h.line === f.line && Number.isFinite(h.projection) ? h.projection : null
  const diff = projected == null ? null : projected - f.line
  const image = lead.images?.mobile || lead.images?.hero
  const over = f.chart.slice(0, 5).filter(b => b.value > f.line).length
  return <article className="space-y-3">
    <div className={meta}>{lead.header.split(' · ')[0]}<span className={accent}>Featured prop</span></div>
    <h2 className={title}><Link href={lead.links.share}>{lead.headline}</Link></h2>
    <div className="flex items-stretch overflow-hidden rounded-xl bg-black">
      <div className="relative flex w-1/3 items-center justify-center">
        {image ? <EditorialPhoto image={image} /> : <TeamLogo league="nba" team={f.team} size={72} fallback={f.team} />}
      </div>
      <div className="w-2/3 px-2 py-3 text-center text-xs font-bold text-zinc-300">
        {f.market_label} · Last {Math.min(5, f.chart.length)}
        <LineBars bars={f.chart} line={f.line} />
      </div>
    </div>
    <div className="flex justify-around gap-1 rounded-xl bg-zinc-900 py-3 text-center text-[11px] text-zinc-400">
      {[['Line', f.line], ['LP projection', projected?.toFixed(2) ?? '—'],
        ['Difference', diff == null ? '—' : (diff > 0 ? '+' : '') + diff.toFixed(2)],
        ['Over', over + '/' + Math.min(5, f.chart.length)]].map(([k,v]) =>
        <div key={k}>{k}<strong className="block text-base text-white">{v}</strong></div>)}
    </div>
    <details><summary className="cursor-pointer text-sm text-zinc-300">
      {f.provider} · <span className={accent}>View history</span></summary>
      <div className="mt-3 space-y-3 text-sm"><Windows windows={f.windows} league="nba" size="sm" />
        <p>{lead.window_text}</p>
        <p className="text-xs text-zinc-400">Line captured {stampCT(f.captured_at)}. {lead.caveat}</p>
        <Link className={accent} href={lead.links.history}>Player research →</Link>
      </div>
    </details>
  </article>
}

function Carousel({ leads }: { leads: Lead[] }) {
  const [chosen, set] = useState('')
  const index = Math.max(0, leads.findIndex(l => l.game_id === chosen))
  const choose = (i: number) => set(leads[(i + leads.length) % leads.length].game_id)
  const swipe = useCardSwipe(step => choose(index + step))
  if (!leads.length) return null
  return <div {...swipe}>
    <FeaturedControls item="prop" cards={leads.map(l => ({ key: l.game_id, label: l.header }))} index={index} choose={choose} />
    <Prop key={leads[index].game_id} lead={leads[index]} />
  </div>
}

function ModelRow({ game, forecast: f, models }: { game: SlateGame; forecast: Game; models: Payload['models'] }) {
  const score = f.models.G3
  if (!score || !score.score_forecast_available || score.home_win_probability == null ||
    score.projected_away_points == null || score.projected_home_points == null) return null
  return <details className="space-y-3">
    <summary className="cursor-pointer list-none space-y-3">
      <div className={meta}>G3 · {f.status} · {stampCT(game.start_time)}
        <span className={accent}>{f.home_team} win probability {(100 * score.home_win_probability).toFixed(1)}% ›</span>
      </div>
      <div className="flex items-center gap-5 text-lg font-black">
        {[game.away, game.home].map((team,i) => <div className="flex flex-1 items-center gap-1" key={team.abbrev}>
          <TeamLogo league="nba" team={team.abbrev} size={28} />{team.abbrev}
          <span className="ml-auto">{(i ? score.projected_home_points : score.projected_away_points)!.toFixed(1)}</span>
        </div>)}
      </div>
    </summary>
    {models.map(m => {
      const p = f.models[m.id]?.home_win_probability
      return p == null ? null : <div className={meta} key={m.id}>{m.label}<span>{f.home_team} {(100*p).toFixed(1)}%</span></div>
    })}
    <Link className={accent} href="/leagues/nba?tab=model">Full model →</Link>
  </details>
}

function Summary({ id, game, card, preview = false }: { id: string; game?: SlateGame; card?: StoryCard; preview?: boolean }) {
  const { value: d, error } = useRead<Story>('/api/game/nba/' + id + '/story')
  if (error) return <Link href={'/game/nba/' + id}>Summary unavailable · Open game →</Link>
  if (!d?.story || d.league !== 'nba' || String(d.game_id) !== id || d.phase !== (preview ? 'preview' : 'recap')) return null
  const matchup = game && (game.away.name || game.away.abbrev) + ' at ' + (game.home.name || game.home.abbrev)
  return <article className="space-y-3">
    <div className={meta}>{stampCT(game?.start_time || card?.start_time)}
      <span className={accent}>{preview ? 'Pregame preview' : 'Postgame recap'}</span>
    </div>
    <h2 className={title}><Link href={'/game/nba/' + id}>{d.headline || matchup || card?.title || 'Game recap'} →</Link></h2>
    {card?.image ? <div className="relative aspect-[2/1] overflow-hidden rounded-xl"><EditorialPhoto image={card.image} /></div>
      : !preview && game && <ScoreGraphic className="rounded-xl" fallback={{ kind:'score', league:'nba',
        away: { ...game.away }, home: { ...game.home }, winner: game.away.score! > game.home.score! ? 'away' : 'home' }} />}
    <p className="leading-relaxed text-zinc-300">{d.story}</p>
    {!preview && d.pregame?.story && <details><summary className={'cursor-pointer text-sm font-bold ' + accent}>Before the game</summary>
      <p className="mt-2 leading-relaxed text-zinc-400">{d.pregame.story}</p></details>}
  </article>
}

function Trends({ changes }: { changes: StatChange[] }) {
  return <article className="space-y-4">
    <h2 className={title}><Link href="/leagues/nba?tab=stats">Trending stats →</Link></h2>
    {changes.map(c => <Link key={c.player_id + c.metric.key} href={'/player/' + c.player_id}
      className="flex items-center justify-between gap-2 text-sm font-bold">
      <div>{c.name}<div className="text-xs font-normal text-zinc-400">{c.team} · {c.metric.label}</div></div>
      <div className="shrink-0 text-right tabular-nums">{formatMetric(c.metric,c.baseline_value)} → {formatMetric(c.metric,c.recent_value)}
        <span className={c.delta < 0 ? 'text-rose-400' : accent}> {formatSignedMetric(c.metric,c.delta)}</span>
        <div className="text-xs font-normal text-zinc-400">Earlier {c.baseline_games} vs. last {c.recent_games}</div>
      </div>
    </Link>)}
  </article>
}

function useLead(game?: SlateGame) {
  const { value, error } = useRead<{ lead?: Lead; frozen: boolean }>(game ? '/api/game/nba/' + game.game_id + '/lead' : '')
  const l = value?.lead
  return { error, pending: !!game && !value && !error, lead: game && l?.league === 'nba' && l.game_id === game.game_id &&
    !value.frozen && !l.current && l.featured?.chart?.length &&
    Date.parse(l.start_time) === Date.parse(game.start_time || '') ? l : null }
}

const preference = 'lp.nba.favorite'
export default function NbaForYou() {
  const [filter, setFilter] = useState('All')
  const [favorite, setFavorite] = useState('')
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    try { setFavorite(localStorage.getItem(preference) || '') } catch { /* session only */ }
    const update = () => setNow(Date.now())
    const timer = setInterval(update, 15000)
    document.addEventListener('visibilitychange', update)
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', update) }
  }, [])
  const show = (name: string) => filter === 'All' || filter === name
  const scores = useRead<LiveFeed>('/api/home/live', 60)
  const edition = useRead<Edition>('/api/home/edition')
  const news = useRead<{ stories: StoryCard[] }>('/api/news/game-stories?limit=12&league=nba')
  const rows = scores.value?.failed?.includes('nba') ? [] : scores.value?.scoreboard || []
  const stories = (news.value?.stories || []).filter(s => s.league === 'nba')
  const { upcoming, live, finals } = nbaSlate(rows, stories, now, favorite)
  const season = nbaSeasonEndYear(scores.value?.day || '')
  const model = useRead<Payload>(season && upcoming.length ? '/api/nba/model/locks?season=' + season + '&view=projections' : '', 60)
  const points = useRead<LeadersData>('/api/nba/leaders?limit=25')
  const assists = useRead<LeadersData>('/api/nba/leaders?limit=25&category=playmaking&stat=ast')
  const rebounds = useRead<LeadersData>('/api/nba/leaders?limit=25&category=rebounding&stat=reb')
  const stats = [points,assists,rebounds]
  const changes = stats.flatMap(r => r.value?.changes || [])
    .sort((a,b) => Number(b.team === favorite) - Number(a.team === favorite))
  const first = useLead(upcoming[0])
  const second = useLead(upcoming[1])
  const third = useLead(upcoming[2])
  const picks = [first, second, third]
  // Only reuse approved photos for the same fixture, team and player.
  // A Home slide may have changed subjects since the previous publication.
  const published = [edition.value?.lead, ...(edition.value?.discoveries || [])]
  const leads = picks.map(p => p.lead).filter((l): l is Lead => !!l).map(l => {
    const photo = published.find(row => row?.league === 'nba' && row.game_id === l.game_id &&
      row.featured.player_id === l.featured.player_id && row.featured.team === l.featured.team &&
      !row.current && !row.frozen && Date.parse(row.start_time) === Date.parse(l.start_time))
    return photo ? { ...l, images: photo.images } : l
  })
  const forecasts = upcoming.map(game => ({ game, f: forecastFor(game, model.value?.games || []) }))
    .filter(({ f }) => f?.models.G3?.score_forecast_available)
  const teams = Array.from(new Set(rows.filter(g => g.league === 'nba')
    .flatMap(g => [g.home.abbrev, g.away.abbrev]).concat(favorite).filter(Boolean))).sort()
  const previews = upcoming.slice(0,2)
  const best = forecasts[0]?.f?.models.G3
  const margin = best && best.projected_away_points != null && best.projected_home_points != null
    ? best.projected_home_points - best.projected_away_points : 0
  const projected = Math.abs(margin) < 0.05 ? 'Projected score' :
    (margin > 0 ? forecasts[0].game.home.abbrev : forecasts[0].game.away.abbrev) +
    ' by ' + Math.abs(margin).toFixed(1) + ' · G3 projection'
  const recapIds = finals.slice(0,2)
  const preview = (g?: SlateGame) => show('Stories') && g && <Summary key={g.game_id} game={g}
    id={g.game_id} preview card={stories.find(s => s.kind === 'preview' && s.game_id === g.game_id)} />
  const recap = (id?: string) => show('Stories') && id && <Summary key={id} id={id}
    game={rows.find(g => g.league === 'nba' && g.game_id === id)}
    card={stories.find(s => s.kind === 'recap' && s.game_id === id)} />
  const modelGroup = (items: typeof forecasts, heading: string) => show('Model') && items.length > 0 &&
    <article className="space-y-5"><h2 className={title}>{heading}</h2>
      {items.map(({ game, f }) => <ModelRow key={game.game_id} game={game} forecast={f!} models={model.value!.models} />)}
    </article>
  const failed = [(scores.error || scores.value?.failed?.includes('nba')) && 'scores', news.error && 'stories', model.error && 'model',
    stats.some(s => s.error) && 'stats', picks.some(p => p.error) && 'props'].filter(Boolean)
  const loading = !scores.value && !scores.error
  const pending = filter === 'Model' && upcoming.length && !model.value && !model.error ||
    filter === 'Props' && upcoming.slice(0,3).some((_,i) => picks[i].pending) ||
    filter === 'Trending Stats' && stats.some(s => !s.value && !s.error)
  return <div className="mx-auto max-w-2xl">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex max-w-full gap-2 overflow-x-auto [scrollbar-width:none]">
        {filters.map(name => <button key={name} aria-pressed={name === filter} onClick={() => setFilter(name)}
          className={'whitespace-nowrap rounded-full px-2.5 py-2 text-xs sm:px-3 sm:text-[13px] font-bold ' +
            (name === filter ? 'bg-green-500 text-black' : 'bg-zinc-800 text-zinc-100')}>{name}</button>)}
      </div>
      {teams.length > 0 && <select aria-label="Prioritize a team" className="bg-transparent py-1 text-xs font-bold text-emerald-400"
        value={favorite} onChange={e => {
          setFavorite(e.target.value)
          try { localStorage.setItem(preference, e.target.value) } catch { /* session only */ }
        }}>
        <option value="">All teams</option>{teams.map(t => <option key={t} value={t}>{t} first</option>)}
      </select>}
    </div>
    {failed.length > 0 && <p role="status" className="mt-3 text-sm text-amber-300">Unable to refresh {failed.join(', ')}.</p>}
    {(loading || pending) && <p role="status" className="mt-4 text-zinc-400">Loading NBA slate…</p>}
    <div className="-mx-4 mt-4 space-y-4 [&>*]:px-4 [&>*+*]:border-t-[10px] [&>*+*]:border-black [&>*+*]:pt-4">
      {show('Props') && leads.length > 0 && <Carousel leads={leads} />}
      {filter === 'All' && live.length > 0 && <article className="space-y-3">
        <h2 className={title}>Live now</h2>
        {live.map(g => <Link key={g.game_id} href={g.link} className="flex items-center justify-between gap-2 text-sm font-bold tabular-nums">
          <span>{g.away.abbrev} {g.away.score ?? '—'}　{g.home.abbrev} {g.home.score ?? '—'}</span>
          <span className="text-xs text-rose-400">{g.status_detail || g.status || 'Live'} →</span>
        </Link>)}
      </article>}
      {preview(previews[0])}
      {modelGroup(forecasts.slice(0,1), projected)}
      {recap(recapIds[0])}
      {show('Trending Stats') && changes.length > 0 && <Trends changes={changes} />}
      {preview(previews[1])}
      {recap(recapIds[1])}
      {modelGroup(forecasts.slice(1), filter === 'All' ? 'Rest of the slate' : 'More projections')}
    </div>
    {!loading && !pending && <div className="mt-4 text-sm text-zinc-400">
      {filter === 'Props' && !leads.length && <Link href="/props?league=nba">No featured prop yet. Open NBA props →</Link>}
      {filter === 'Model' && !forecasts.length && <Link href="/leagues/nba?tab=model">No upcoming projections on this slate. Open Model →</Link>}
      {filter === 'Trending Stats' && !changes.length && <Link href="/leagues/nba?tab=stats">No recent comparisons available. Open Stats →</Link>}
      {filter === 'Stories' && <Link href="/leagues/nba?tab=news">More NBA news →</Link>}
      {filter === 'All' && !live.length && !upcoming.length && !finals.length && !changes.length &&
        <Link href="/leagues/nba?tab=schedule">No NBA items available. Open Schedule →</Link>}
    </div>}
  </div>
}
