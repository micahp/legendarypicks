import Link from 'next/link'
import type { PickRow } from './forYouFeed'
import { supportsCrowd } from '../Game/Community'
import { useState } from 'react'
import type { GameFeed, GameItem, Phase } from './gameFeed'
import { flagLabel, isBigPlay, isHighlight, keyOf } from './gameFeed'
import type { HomeClip, SlateGame } from './types'
import { LEAGUE_LABEL, ago, num, stampCT, windowResult } from './format'
import TeamChip from './TeamChip'
import EditorialPhoto from './EditorialPhoto'
import { InlineClip, WatchAll, playable } from './HomePlayer'
import { PhotoCredit, RecapPhoto, useRecapImage } from '../News/RecapMedia'

// Live → Upcoming → Past (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md). One tree for
// phone and desktop, so nothing here starts a second fetch or a second player. Each phase
// shows a short set first and the rest behind Show more; an empty phase has no heading.

const FIRST = 3
export default function GameFeedView({ feed, recap = [], picks }: { feed: GameFeed; recap?: HomeClip[]; picks: PickRow[] }) {
  return (
    <>
      {!!feed.upcoming.length && <PhaseSection phase="upcoming" feed={feed} picks={picks} />}
      {!!feed.past.length && (
        <PhaseSection phase="past" feed={feed} picks={picks}>
          {!!recap.length && <div className="mt-5">
            <WatchAll queue={recap} describe={c => describe(c, feed.past.find(i => i.key === keyOf(c))?.game)} />
          </div>}
        </PhaseSection>
      )}
    </>
  )
}

function PhaseSection({ phase, feed, children, picks }: {
  phase: Exclude<Phase, 'live'>; feed: GameFeed; children?: React.ReactNode; picks: PickRow[]
}) {
  const [open, setOpen] = useState(false)
  const items = feed[phase]
  const shown = open ? items : items.slice(0, FIRST)
  return (
    <section aria-labelledby={`phase-${phase}`}>
      <h2 id={`phase-${phase}`} className="mb-4 text-2xl font-black tracking-tight text-lp-text">
        {phase === 'past' ? 'Completed Games' : 'Upcoming'}
      </h2>
      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map(item => phase === 'past'
          ? <PastCard key={item.key} item={item} pick={picks.find(p => p.matchKey === item.key)} featured={item.key === feed.featuredKey} />
          : <UpcomingCard key={item.key} item={item} featured={item.key === feed.featuredKey} />)}
      </div>
      {items.length > FIRST && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
          className="mt-3 text-sm font-extrabold text-lp-accent hover:underline">
          {open ? 'Show fewer' : `Show ${items.length - FIRST} more`}
        </button>
      )}
      {children}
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
  if (g.state === 'pre') {
    const start = Date.parse(g.start_time || '')
    const time = Number.isFinite(start) ? new Date(start).toLocaleTimeString('en-US', {
      hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
    }) : 'Time TBD'
    return flag ? `${flag} · ${time}` : time
  }
  if (g.state === 'in') return g.status_detail || flag || g.clock || 'Live'
  return g.status_detail?.startsWith('Final') ? g.status_detail : 'Final'
}

function Kicker({ item }: { item: GameItem }) {
  const g = item.game
  return (
    <div className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] font-bold uppercase tracking-wider text-lp-muted">
      <span>{LEAGUE_LABEL[g.league] || g.league}</span><span>·</span>
      <span>{statusText(g)}</span>
      {g.stale && <><span>·</span><span className="normal-case tracking-normal">Score not refreshed</span></>}
    </div>
  )
}

function ScoreLine({ g }: { g: SlateGame }) {
  return (
    <Link href={g.link} className="flex items-center justify-between gap-1 font-black tabular-nums text-lp-text">
      <TeamChip league={g.league} team={g.away.abbrev} size={24} />
      <span className="text-xl">{scoreOf(g.away)}</span>
      <span className={`text-center text-xs ${g.state === 'in' ? 'text-lp-live' : 'text-lp-muted'}`}>
        {statusText(g)}{g.stale && ' · Score not refreshed'}
      </span>
      <span className="text-xl">{scoreOf(g.home)}</span>
      <TeamChip league={g.league} team={g.home.abbrev} size={24} />
    </Link>
  )
}

function CommunityLink({ g }: { g: SlateGame }) {
  return supportsCrowd(g.league) ? <Link href={`${g.link}#community`} className="text-sm font-bold text-lp-accent hover:underline">Game community →</Link> : null
}

function GameLink({ g, label = 'Game' }: { g: SlateGame; label?: string }) {
  return <Link href={g.link} className="text-sm font-extrabold text-lp-accent hover:underline">{label} <span aria-hidden>→</span></Link>
}

export const hasMoment = (i: GameItem) => !!(i.clips.length || i.lead || i.stories.length)

export function LiveMoments({ items, witching, featuredKey }: { items: GameItem[]; witching: boolean; featuredKey: string | null }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-5">
      {witching && <p className="mb-3 text-sm font-extrabold uppercase tracking-wider text-lp-live">The Witching Hour</p>}
      <div className="grid items-start gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {(open ? items : items.slice(0, FIRST)).map(item => (
          <LiveCard key={item.key} item={item} featured={item.key === featuredKey} />
        ))}
      </div>
      {items.length > FIRST && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
          className="mt-3 text-sm font-extrabold text-lp-accent hover:underline">
          {open ? 'Show fewer highlights' : 'Show more highlights'}
        </button>
      )}
    </div>
  )
}

function LiveCard({ item, featured }: { item: GameItem; featured: boolean }) {
  const g = item.game
  const f = item.lead?.featured
  const headline = (!featured && item.lead?.current?.headline) || null
  return (
    <article className="min-w-0 space-y-3">
      <ScoreLine g={g} />
      {item.clips.slice(0, 3).map((c, index) => (
        <div key={`${c.provider}:${c.clip_id}`}>
          <InlineClip clip={c} compact={index > 0} />
          {c.play_score && <p className="text-xs text-lp-muted">
            At the play: P{c.play_score.period} {c.play_score.clock} · {g.away.abbrev} {c.play_score.away}–{c.play_score.home} {g.home.abbrev}
            {c.play_score.conversion ? ` · ${conversionText(c.play_score.conversion)}, ${c.play_score.conversion.away}–${c.play_score.conversion.home}` : ''}
            {isBigPlay(g.league, c.play_score) ? ' · Changed the game' : ''}
          </p>}
        </div>
      ))}
      {item.clips.length > 3 && <Link href={`${g.link}#highlights`} className="text-xs font-bold text-lp-accent">More highlights →</Link>}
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
      <div className="flex justify-between"><GameLink g={g} /><CommunityLink g={g} /></div>
    </article>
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
    <article className="flex min-w-0 flex-col">
      {!featured && photo && (
        <div className="relative mb-3 aspect-video overflow-hidden rounded-xl"><EditorialPhoto image={photo} /></div>
      )}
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
      {l?.stakes?.length > 0 && <p className="mt-1 text-sm text-lp-muted">{l.stakes.join(' ')}</p>}
      {item.preview?.excerpt && <p className="mt-1 line-clamp-3 text-sm text-lp-muted">{item.preview.excerpt}</p>}
      {f && (
        <div className="mt-3 flex items-center justify-between gap-3 text-sm">
          <span className="min-w-0">
            <span className="block truncate font-extrabold text-lp-text">{f.player} · {f.market_label} {num(f.line)}</span>
            <span className="block text-xs text-lp-muted">{f.provider.replace(' (via RotoWire)', '')}{f.captured_at ? ` · ${stampCT(f.captured_at)}` : ''}</span>
          </span>
          {windows.length > 0 && (
            <span className="shrink-0 text-right text-xs tabular-nums text-lp-muted">
              {windows.map((w) => <span key={w.games} className="ml-2"><span className="font-black text-lp-text">{windowResult(w, g.league).percent}</span> L{w.games}</span>)}
            </span>
          )}
        </div>
      )}
      <div className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-3">
        {l && <Link href={l.links.share} className="text-sm font-extrabold text-lp-accent hover:underline">Preview <span aria-hidden>→</span></Link>}
        {!l && item.preview && <Link href={item.preview.link || g.link} className="text-sm font-extrabold text-lp-accent hover:underline">Preview <span aria-hidden>→</span></Link>}
        {f && <Link href={f.player_id ? l!.links.history : l!.links.props} className="text-sm font-extrabold text-lp-accent hover:underline">Prop history <span aria-hidden>→</span></Link>}
        <Link href={l?.links.props || `${g.link}#props`} className="text-sm font-bold text-lp-accent">View props →</Link>
        <GameLink g={g} />
      </div>
    </article>
  )
}

function RecapPicture({ item }: { item: GameItem }) {
  const s = item.recap
  const recap = useRecapImage(s && s.fallback !== undefined ? s.image : null)
  if (s && s.fallback !== undefined) {
    if (recap.shown) {
      return (
        <>
          <div className="relative mb-1 aspect-video overflow-hidden rounded-xl"><RecapPhoto image={recap.shown} onError={recap.fail} /></div>
          <PhotoCredit image={recap.shown} className="mb-2" />
        </>
      )
    }
    return null
  }
  if (s?.image) return <div className="relative mb-3 aspect-video overflow-hidden rounded-xl"><EditorialPhoto image={s.image} /></div>
  return null
}

// Past: final score with any OT detail, the postgame headline and recap, decisive plays or
// recap video, the featured prop's verified result, and a link to the full game.
// Prefer a playable game reel, then verified decisive moments. Links stay links.
// The try written into a touchdown's row, said once after the play's own score.
export function conversionText(c: { points: number }) {
  return c.points === 2 ? 'two-point try good' : c.points === 1 ? 'extra point good' : 'try no good'
}

export function finalClips(clips: HomeClip[]) {
  const priority = (c: HomeClip) => {
    const condensed = ['nba', 'wnba', 'ncaab'].includes(c.league) && c.duration != null && c.duration >= 60 && c.duration <= 120
    const kind = c.kind === 'compilation' ? (condensed ? 0 : 1) : isHighlight(c.league, c.play_score) ? 2 : 3
    return (playable(c) ? 0 : 4) + kind
  }
  return [...clips].sort((a, b) => priority(a) - priority(b))
}

function PastCard({ item, featured, pick }: { item: GameItem; featured: boolean; pick?: PickRow }) {
  const g = item.game
  const l = item.lead
  const result = l?.current?.resolution
  const headline = item.recap?.title || (!featured && l?.current?.headline) || null
  const plays = finalClips(item.clips)
  const lead = plays.find(playable)
  const remaining = plays.filter(c => c !== lead)
  const [expanded, setExpanded] = useState(false)
  const others = expanded ? remaining : remaining.slice(0, 3)
  return (
    <article className="flex min-w-0 flex-col">
      <ScoreLine g={g} />
      {lead ? <div className="mt-3">
        <InlineClip clip={lead} />
        <span className="text-xs text-lp-muted">{LEAGUE_LABEL[g.league] || g.league} · {lead.kind === 'compilation' ? 'Game highlights' : 'Individual play'}</span>
      </div> : !featured && item.recap?.image && <div className="mt-3"><RecapPicture item={item} /></div>}
      {headline && <h3 className="mt-3 text-lg font-black leading-tight tracking-tight text-lp-text">{headline}</h3>}
      {item.recap?.excerpt && <p className="mt-1 line-clamp-3 text-sm text-lp-muted">{item.recap.excerpt}</p>}
      {others.length > 0 && (
        <div className="mt-2 space-y-2">
          {others.map((c) => <InlineClip key={`${c.provider}:${c.clip_id}`} clip={c} compact />)}
        </div>
      )}
      {remaining.length > 3 && <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
        className="self-start text-sm font-bold text-lp-accent">{expanded ? 'Show fewer plays' : 'Show more plays'}</button>}
      {pick && <p className="mt-3 text-sm font-bold text-lp-text">
        Your pick · {pick.side === 'A' ? g.away.abbrev : pick.side === 'B' ? g.home.abbrev : 'Draw'} · {pick.result || 'Result pending'}
      </p>}
      {l?.featured && (
        <p className="mt-3 text-xs text-lp-muted">
          Pregame prop · {result
            ? <span className="font-semibold text-lp-text">{result.text}</span>
            : <><span className="font-semibold text-lp-text">{l.featured.player} · {l.featured.market_label} {num(l.featured.line)}</span> · Result pending</>}
        </p>
      )}
      <div className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-3">
        <Link href={`${g.link}#boxscore`} className="text-sm font-bold text-lp-accent">Box score →</Link>
        <CommunityLink g={g} />
        {item.recap && <Link href={item.recap.link || g.link} className="text-sm font-extrabold text-lp-accent hover:underline">Recap <span aria-hidden>→</span></Link>}
        <GameLink g={g} label="Full game" />
        {item.recap?.story_time && <span className="text-xs text-lp-muted">{ago(item.recap.story_time)}</span>}
      </div>
    </article>
  )
}
