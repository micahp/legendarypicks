import Link from 'next/link'
import { useState } from 'react'
import type { GameFeed, GameItem, Phase } from './gameFeed'
import { flagLabel, isBigPlay, keyOf } from './gameFeed'
import type { HomeClip, SlateGame } from './types'
import { LEAGUE_LABEL, ago, clockCT, num, stampCT } from './format'
import TeamChip from './TeamChip'
import MatchupBand, { storyTeams } from './MatchupBand'
import EditorialPhoto from './EditorialPhoto'
import { InlineClip, WatchAll, playable } from './HomePlayer'
import { PhotoCredit, RecapPhoto, ScoreGraphic, useRecapImage } from '../News/RecapMedia'

// Live → Upcoming → Past (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md). One tree for
// phone and desktop, so nothing here starts a second fetch or a second player. Each phase
// shows a short set first and the rest behind Show more; an empty phase has no heading.

const FIRST = 3
const TITLE: Record<Phase, string> = { live: 'Live', upcoming: 'Upcoming', past: 'Final scores' }

export default function GameFeedView({ feed, recap = [] }: { feed: GameFeed; recap?: HomeClip[] }) {
  const gameCount = new Set(recap.map(keyOf)).size
  return (
    <>
      {feed.live.length > 0 && <PhaseSection phase="live" feed={feed} />}
      {feed.live.some(i => i.clips.length > 0) && <LiveHighlights items={feed.live.filter(i => i.clips.length)} />}
      {feed.upcoming.length > 0 && <PhaseSection phase="upcoming" feed={feed} />}
      {feed.past.length > 0 && <PhaseSection phase="past" feed={feed} />}
      {recap.length > 0 && (
        <section aria-labelledby="day-recap" className="mb-10 space-y-3">
          <h2 id="day-recap" className="text-2xl font-black tracking-tight text-lp-text">End-of-day highlights</h2>
          <p className="text-sm text-lp-muted">
            {Array.from(new Set(recap.map(c => LEAGUE_LABEL[c.league] || c.league))).join(' · ')}
            {' · '}{gameCount === 1 ? '1 game' : `${gameCount} games`}
          </p>
          <WatchAll queue={recap} describe={c => describe(c, feed.past.find(i => i.key === keyOf(c))?.game)} />
        </section>
      )}
    </>
  )
}

function PhaseSection({ phase, feed }: { phase: Phase; feed: GameFeed }) {
  const [open, setOpen] = useState(false)
  const items = feed[phase]
  const shown = open ? items : items.slice(0, FIRST)
  return (
    <section aria-labelledby={`phase-${phase}`} className="mb-10">
      <div className="mb-3">
        <h2 id={`phase-${phase}`} className="flex items-center gap-2 text-2xl font-black tracking-tight text-lp-text">
          {phase === 'live' && <span aria-hidden className="h-2.5 w-2.5 rounded-full bg-lp-live" />}
          {TITLE[phase]}
        </h2>
        {phase === 'live' && feed.witching && (
          <p className="text-sm font-extrabold uppercase tracking-wider text-lp-live">The Witching Hour</p>
        )}
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((item) => <GameCard key={item.key} item={item} featured={item.key === feed.featuredKey} />)}
      </div>
      {items.length > FIRST && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
          className="mt-3 text-sm font-extrabold text-lp-accent hover:underline">
          {open ? 'Show fewer' : `Show ${items.length - FIRST} more`}
        </button>
      )}
    </section>
  )
}

function describe(c: HomeClip, g?: SlateGame) {
  if (!g) return { matchup: LEAGUE_LABEL[c.league] || c.league, score: '', status: '', link: `/game/${c.league}/${c.game_id}` }
  return { matchup: `${g.away.abbrev} at ${g.home.abbrev}`, score: `${scoreOf(g.away)}–${scoreOf(g.home)}`,
    status: statusText(g), link: g.link }
}
const scoreOf = (t: SlateGame['home']) => (t.score === null || t.score === undefined ? '–' : num(t.score))

// The schedule label: explicit exceptions first; a cancellation is never "Final".
export function statusText(g: SlateGame): string {
  const flag = flagLabel(g.flag || null)
  if (g.state === 'pre') return flag ? `${flag} · ${clockCT(g.start_time)} CT` : `${clockCT(g.start_time)} CT`
  if (g.state === 'in') return g.status_detail || 'Live'
  return g.status_detail?.startsWith('Final') ? g.status_detail : 'Final'
}

function Kicker({ item }: { item: GameItem }) {
  const g = item.game
  return (
    <div className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] font-bold uppercase tracking-wider text-lp-muted">
      <span>{LEAGUE_LABEL[g.league] || g.league}</span><span>·</span>
      <span className={item.phase === 'live' ? 'text-lp-live' : ''}>{statusText(g)}</span>
      {item.phase === 'live' && item.flag === 'delayed' && <><span>·</span><span>Delayed</span></>}
      {g.stale && <><span>·</span><span className="normal-case tracking-normal">Score not refreshed</span></>}
    </div>
  )
}

function Scores({ g }: { g: SlateGame }) {
  const final = g.state === 'post'
  const lead = (t: SlateGame['home'], o: SlateGame['home']) => final && (t.score ?? 0) > (o.score ?? 0)
  return (
    <div className="space-y-1">
      {[[g.away, g.home], [g.home, g.away]].map(([t, o]) => (
        <div key={t.abbrev} className="flex items-center gap-2">
          <TeamChip league={g.league} team={t.abbrev} />
          <span className={`truncate text-base ${lead(t, o) || !final ? 'font-extrabold text-lp-text' : 'font-semibold text-lp-muted'}`}>{t.nickname || t.name}</span>
          {t.record && <span className="shrink-0 text-xs tabular-nums text-lp-muted">{t.record}</span>}
          {g.state !== 'pre' && t.score !== null && (
            <span className={`ml-auto text-xl tabular-nums ${lead(t, o) || !final ? 'font-black text-lp-text' : 'font-bold text-lp-muted'}`}>{num(t.score)}</span>
          )}
        </div>
      ))}
    </div>
  )
}

function Card({ children }: { children: React.ReactNode }) {
  return <article className="flex flex-col overflow-hidden rounded-2xl border border-lp-line bg-lp-card p-4">{children}</article>
}

function GameLink({ g, label = 'Game' }: { g: SlateGame; label?: string }) {
  return <Link href={g.link} className="text-sm font-extrabold text-lp-accent hover:underline">{label} <span aria-hidden>→</span></Link>
}

export function GameCard({ item, featured }: { item: GameItem; featured: boolean }) {
  if (item.phase === 'live') return <LiveCard item={item} featured={featured} />
  if (item.phase === 'upcoming') return <UpcomingCard item={item} featured={featured} />
  return <PastCard item={item} featured={featured} />
}

// Scores stay compact even when one game has many clips. Highlight visibility is
// independent of how many scores the reader has expanded.
function LiveHighlights({ items }: { items: GameItem[] }) {
  const [open, setOpen] = useState(false)
  return (
    <section aria-labelledby="live-highlights" className="mb-10">
      <h2 id="live-highlights" className="mb-3 text-xl font-black tracking-tight text-lp-text">Live highlights</h2>
      <div className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(open ? items : items.slice(0, FIRST)).map(({ key, game, clips }) => {
          const info = describe(clips[0], game)
          return (
            <article key={key} className="min-w-0 space-y-2">
              <Link href={game.link} className="text-xs font-bold text-lp-text hover:underline">
                {info.matchup} · {info.score} · {info.status}{game.stale ? ' · Score not refreshed' : ''}
              </Link>
              {clips.slice(0, 3).map(c => (
                <div key={`${c.provider}:${c.clip_id}`}>
                  <InlineClip clip={c} compact />
                  {c.play_score && (
                    <p className="text-xs text-lp-muted">
                      At the play: P{c.play_score.period} {c.play_score.clock} · {game.away.abbrev} {c.play_score.away}–{c.play_score.home} {game.home.abbrev}
                      {isBigPlay(game.league, c.play_score) ? ' · Changed the game' : ''}
                    </p>
                  )}
                </div>
              ))}
              {clips.length > 3 && <Link href={`${game.link}#highlights`} className="text-xs font-bold text-lp-accent hover:underline">More highlights →</Link>}
            </article>
          )
        })}
      </div>
      {items.length > FIRST && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
          className="mt-3 text-sm font-extrabold text-lp-accent hover:underline">
          {open ? 'Show fewer highlights' : 'Show more highlights'}
        </button>
      )}
    </section>
  )
}

function LiveCard({ item, featured }: { item: GameItem; featured: boolean }) {
  const g = item.game
  const f = item.lead?.featured
  const headline = (!featured && item.lead?.current?.headline) || null
  return (
    <Card>
      <Kicker item={item} />
      <Scores g={g} />
      {headline && <h3 className="mt-3 text-lg font-black leading-tight tracking-tight text-lp-text">{headline}</h3>}
      {f && (
        <p className="mt-3 text-xs text-lp-muted">
          Pregame line · <span className="font-semibold text-lp-text">{f.player} · {f.market_label} {num(f.line)}</span>
          {' · '}{f.provider.replace(' (via RotoWire)', '')}{f.captured_at ? ` · captured ${stampCT(f.captured_at)}` : ''}
        </p>
      )}
      {item.stories.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm">
          {item.stories.slice(0, 2).map((s) => (
            <li key={s.id}><Link href={s.link || g.link} className="font-semibold text-lp-text hover:underline">{s.title}</Link></li>
          ))}
        </ul>
      )}
      <div className="mt-auto pt-3"><GameLink g={g} /></div>
    </Card>
  )
}

// Upcoming: start time, matchup, the pregame lead and summary, the featured prop with its
// line, provider and history, and the preview and research links.
function UpcomingCard({ item, featured }: { item: GameItem; featured: boolean }) {
  const g = item.game
  const l = item.lead
  const f = l?.featured
  const photo = l?.images?.story || l?.images?.hero || item.preview?.image || null
  const windows = item.card?.windows?.length ? item.card.windows : f?.windows || []
  return (
    <Card>
      {!featured && (photo
        ? <div className="relative -mx-4 -mt-4 mb-3 aspect-video"><EditorialPhoto image={photo} /></div>
        : <MatchupBand league={g.league} game={g} className="-mx-4 -mt-4 mb-3" />)}
      <Kicker item={item} />
      <div className="flex flex-wrap items-center gap-2 text-sm font-bold text-lp-text">
        <TeamChip league={g.league} team={g.away.abbrev} /><span className="text-lp-muted">at</span><TeamChip league={g.league} team={g.home.abbrev} />
      </div>
      {l && !featured && (
        <>
          <Link href={l.links.share}><h3 className="mt-2 text-lg font-black leading-tight tracking-tight text-lp-text hover:underline">{l.headline}</h3></Link>
          <p className="mt-1 line-clamp-2 text-sm text-lp-muted">{l.body}</p>
        </>
      )}
      {item.preview && item.preview.title !== l?.headline && (
        <Link href={item.preview.link || g.link}><h3 className="mt-2 text-lg font-black leading-tight tracking-tight text-lp-text hover:underline">{item.preview.title}</h3></Link>
      )}
      {f && (
        <div className="mt-3 flex items-center justify-between gap-3 rounded-xl bg-lp-sunk px-3 py-2 text-sm">
          <span className="min-w-0">
            <span className="block truncate font-extrabold text-lp-text">{f.player} · {f.market_label} {num(f.line)}</span>
            <span className="block text-xs text-lp-muted">{f.provider.replace(' (via RotoWire)', '')}{f.captured_at ? ` · ${stampCT(f.captured_at)}` : ''}</span>
          </span>
          {windows.length > 0 && (
            <span className="shrink-0 text-right text-xs tabular-nums text-lp-muted">
              {windows.map((w) => <span key={w.games} className="ml-2"><span className="font-black text-lp-text">{w.pct}%</span> L{w.games}</span>)}
            </span>
          )}
        </div>
      )}
      <div className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-3">
        {l && <Link href={l.links.share} className="text-sm font-extrabold text-lp-accent hover:underline">Preview <span aria-hidden>→</span></Link>}
        {!l && item.preview && <Link href={item.preview.link || g.link} className="text-sm font-extrabold text-lp-accent hover:underline">Preview <span aria-hidden>→</span></Link>}
        {f && <Link href={f.player_id ? l!.links.history : l!.links.props} className="text-sm font-extrabold text-lp-accent hover:underline">Prop history <span aria-hidden>→</span></Link>}
        <GameLink g={g} />
      </div>
    </Card>
  )
}

function RecapPicture({ item }: { item: GameItem }) {
  const s = item.recap
  const recap = useRecapImage(s && s.fallback !== undefined ? s.image : null)
  if (s && s.fallback !== undefined) {
    if (recap.shown) {
      return (
        <>
          <div className="relative -mx-4 -mt-4 mb-1 aspect-video"><RecapPhoto image={recap.shown} onError={recap.fail} /></div>
          <PhotoCredit image={recap.shown} className="mb-2" />
        </>
      )
    }
    if (s.fallback) return <div className="-mx-4 -mt-4 mb-3 aspect-video"><ScoreGraphic fallback={s.fallback} /></div>
  }
  if (s?.image) return <div className="relative -mx-4 -mt-4 mb-3 aspect-video"><EditorialPhoto image={s.image} /></div>
  return <MatchupBand league={item.game.league} game={item.game} names={s ? storyTeams(s) : null} className="-mx-4 -mt-4 mb-3" />
}

// Past: final score with any OT detail, the postgame headline and recap, decisive plays or
// recap video, the featured prop's verified result, and a link to the full game.
function PastCard({ item, featured }: { item: GameItem; featured: boolean }) {
  const g = item.game
  const l = item.lead
  const result = l?.current?.resolution
  const headline = item.recap?.title || (!featured && l?.current?.headline) || null
  const plays = [...item.clips.filter((c) => c.kind === 'play'), ...item.clips.filter((c) => c.kind === 'compilation')]
  const lead = plays.find(playable)
  const others = plays.filter((c) => c !== lead).slice(0, 3)
  return (
    <Card>
      {!featured && !lead && <RecapPicture item={item} />}
      <Kicker item={item} />
      <Scores g={g} />
      {headline && <h3 className="mt-3 text-lg font-black leading-tight tracking-tight text-lp-text">{headline}</h3>}
      {item.recap?.excerpt && <p className="mt-1 line-clamp-3 text-sm text-lp-muted">{item.recap.excerpt}</p>}
      {lead && <div className="mt-3"><InlineClip clip={lead} /></div>}
      {others.length > 0 && (
        <div className="mt-2 divide-y divide-lp-line">
          {others.map((c) => <InlineClip key={`${c.provider}:${c.clip_id}`} clip={c} compact />)}
        </div>
      )}
      {l?.featured && (
        <p className="mt-3 text-xs text-lp-muted">
          Pregame prop · {result
            ? <span className="font-semibold text-lp-text">{result.text}</span>
            : <><span className="font-semibold text-lp-text">{l.featured.player} · {l.featured.market_label} {num(l.featured.line)}</span> · Result pending</>}
        </p>
      )}
      <div className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-3">
        {item.recap && <Link href={item.recap.link || g.link} className="text-sm font-extrabold text-lp-accent hover:underline">Recap <span aria-hidden>→</span></Link>}
        <GameLink g={g} label="Full game" />
        {item.recap?.story_time && <span className="text-xs text-lp-muted">{ago(item.recap.story_time)}</span>}
      </div>
    </Card>
  )
}
