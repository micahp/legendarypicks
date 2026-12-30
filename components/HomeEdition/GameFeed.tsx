import Link from 'next/link'
import { useState } from 'react'
import type { ReactElement, ReactNode } from 'react'
import type { GameFeed, GameItem } from './gameFeed'
import { flagLabel, keyOf } from './gameFeed'
import { crowdLine, orderResultClips, pickResult } from './homeOrder'
import type { Counts } from './homeOrder'
import type { ForYouState } from './useForYou'
import { WinnerPick } from './ForYou'
import { PICK_LEAGUES } from './forYouFeed'
import { supportsCrowd } from '../Game/Community'
import type { HomeClip, SlateGame } from './types'
import { LEAGUE_LABEL, ago, clockCT, num, stampCT } from './format'
import TeamChip from './TeamChip'
import EditorialPhoto from './EditorialPhoto'
import { InlineClip, WatchAll, playable } from './HomePlayer'
import { PhotoCredit, RecapPhoto, ScoreGraphic, useRecapImage } from '../News/RecapMedia'

// Upcoming and Completed Games (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md, December 30
// order). Live games are the strip at the top and their plays are For You's live moments, so there
// is no Live section here. One tree for phone and desktop, so nothing starts a second fetch or
// player. Each section shows a short set first and the rest behind Show more; an empty one has no
// heading. Flat on the page surface: no panels, item outlines or rules.

const FIRST = 3
const TITLE: Record<'upcoming' | 'past', string> = { upcoming: 'Upcoming', past: 'Completed Games' }

export interface FeedExtras {
  forYou?: ForYouState | null            // the fan's picks and cards, and the winner question
  crowd?: Record<string, Counts>         // other fans' winner picks, by league:gameId
}

export default function GameFeedView({ feed, recap = [], forYou = null, crowd = {} }: { feed: GameFeed; recap?: HomeClip[] } & FeedExtras) {
  const gameCount = new Set(recap.map(keyOf)).size
  const sections = [
    feed.upcoming.length > 0 && <PhaseSection key="upcoming" phase="upcoming" feed={feed} forYou={forYou} crowd={crowd} />,
    (feed.past.length > 0 || recap.length > 0) && (
      <div key="past">
        {feed.past.length > 0 && <PhaseSection phase="past" feed={feed} forYou={forYou} crowd={crowd} />}
        {recap.length > 0 && (
          <section aria-labelledby="day-recap" className="mt-8 space-y-3">
            <h3 id="day-recap" className="text-xl font-black tracking-tight text-lp-text">Watch all</h3>
            <p className="text-sm text-lp-muted">
              {Array.from(new Set(recap.map(c => LEAGUE_LABEL[c.league] || c.league))).join(' · ')}
              {' · '}{gameCount === 1 ? '1 game' : `${gameCount} games`}
            </p>
            <WatchAll queue={recap} describe={c => describe(c, feed.past.find(i => i.key === keyOf(c))?.game)} />
          </section>
        )}
      </div>
    ),
  ].filter(Boolean) as ReactElement[]
  return (
    <>
      {sections.map((section, i) => (
        <div key={section.key ?? i}>
          {i > 0 && <Band />}
          {section}
        </div>
      ))}
    </>
  )
}

// The 10 px section break, edge to edge on a phone (.lp-for-you-band in styles/globals.css).
export function Band() {
  return <div aria-hidden data-testid="home-band" className="lp-for-you-band -mx-4 my-4 h-[10px] md:mx-0" />
}

function PhaseSection({ phase, feed, forYou, crowd }: { phase: 'upcoming' | 'past'; feed: GameFeed } & FeedExtras) {
  const [open, setOpen] = useState(false)
  const items = feed[phase]
  const shown = open ? items : items.slice(0, FIRST)
  const first = items[0]?.game.start_time
  return (
    <section aria-labelledby={`phase-${phase}`} className="text-lp-text">
      <div className="mb-4 flex items-baseline justify-between gap-3">
        <h2 id={`phase-${phase}`} className="text-[30px] font-black leading-tight tracking-[-0.03em]">{TITLE[phase]}</h2>
        {phase === 'upcoming' && first && <span className="text-[15px] font-bold text-lp-muted">{clockCT(first)} CT</span>}
      </div>
      <div className="space-y-10">
        {shown.map((item, i) => <GameCard key={item.key} item={item} featured={item.key === feed.featuredKey} first={i === 0} forYou={forYou} crowd={crowd} />)}
      </div>
      {items.length > FIRST && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
          className="mt-5 text-sm font-extrabold text-lp-accent hover:underline">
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

// LAC 112   FINAL   106 IND, or CHI   AT   ATL: logos, abbreviations and scores on one row.
function ScoreRow({ g, big = false }: { g: SlateGame; big?: boolean }) {
  const show = g.state !== 'pre' && g.away.score !== null && g.home.score !== null
  const flag = flagLabel(g.flag || null)
  const middle = g.state === 'pre' ? 'at' : flag || statusText(g)
  const side = (t: SlateGame['home'], right: boolean) => (
    <span className={`flex min-w-0 items-center gap-2 ${right ? 'flex-row-reverse' : ''}`}>
      <TeamChip league={g.league} team={t.abbrev} size={big ? 30 : 26} className="text-[17px]" />
      {show && <span className={`${big ? 'text-[30px]' : 'text-2xl'} font-black tabular-nums`}>{num(t.score as number)}</span>}
    </span>
  )
  return (
    <div className="flex items-center justify-between gap-3 text-lp-text"
      aria-label={`${g.away.name || g.away.abbrev} ${show ? num(g.away.score as number) : ''} at ${g.home.name || g.home.abbrev} ${show ? num(g.home.score as number) : ''}, ${middle}`}>
      {side(g.away, false)}
      <span className={`shrink text-center text-[13px] font-extrabold uppercase ${g.state === 'in' ? 'text-lp-live' : 'text-lp-muted'}`}>{middle}</span>
      {side(g.home, true)}
    </div>
  )
}

function Card({ children }: { children: ReactNode }) {
  return <article className="flex flex-col">{children}</article>
}

function Arrow({ href, children }: { href: string; children: ReactNode }) {
  return <Link href={href} className="text-[15px] font-extrabold text-lp-accent hover:underline">{children} <span aria-hidden>→</span></Link>
}

const communityHref = (g: SlateGame) => (supportsCrowd(g.league) ? `/game/${g.league}/${g.game_id}#community` : g.link)

export function GameCard({ item, featured, first = true, forYou = null, crowd = {} }: { item: GameItem; featured: boolean; first?: boolean } & FeedExtras) {
  if (item.phase === 'upcoming') return <UpcomingCard item={item} featured={featured} first={first} forYou={forYou} />
  if (item.phase === 'past') return <PastCard item={item} featured={featured} forYou={forYou} crowd={crowd} />
  return null
}

// Upcoming: matchup and local start time, the pregame lead or preview and its summary, the featured
// prop with its line, provider and history, the winner question, and the preview and props links.
function UpcomingCard({ item, featured, first, forYou }: { item: GameItem; featured: boolean; first: boolean; forYou: ForYouState | null }) {
  const g = item.game
  const l = item.lead
  const f = l?.featured
  const windows = item.card?.windows?.length ? item.card.windows : f?.windows || []
  const headline = (!featured && l?.headline) || item.preview?.title || null
  const body = (!featured && l?.body) || item.preview?.excerpt || null
  const previewHref = l?.links.share || item.preview?.link || g.link
  const picks = forYou && Array.isArray(forYou.picks.picks) ? forYou.picks.picks : []
  const pick = picks.find((p) => p.matchKey === keyOf(g)) || null
  const start = Date.parse(g.start_time || '')
  const canPick = !!forYou && PICK_LEAGUES.includes(g.league) && !g.stale && !item.flag && Number.isFinite(start) && start > Date.now()
  return (
    <Card>
      {!first && <Kicker item={item} />}
      <ScoreRow g={g} />
      {headline && <Link href={previewHref}><h3 className="mt-3 text-[20px] font-black leading-tight tracking-tight text-lp-text hover:underline">{headline}</h3></Link>}
      {body && <p className="mt-1.5 line-clamp-3 text-[16px] leading-snug text-lp-muted">{body}</p>}
      {f && (
        <p className="mt-3 text-sm text-lp-muted">
          <span className="font-extrabold text-lp-text">{f.player} · {f.market_label} {num(f.line)}</span>
          {' · '}{f.provider.replace(' (via RotoWire)', '')}{f.captured_at ? ` · ${stampCT(f.captured_at)}` : ''}
          {windows.map((w) => <span key={w.games} className="tabular-nums"> · <span className="font-black text-lp-text">{w.pct}%</span> L{w.games}</span>)}
        </p>
      )}
      {canPick && forYou && <div className="mt-3"><WinnerPick game={g} pick={pick} state={forYou} compact /></div>}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <Arrow href={previewHref}>{l || item.preview ? 'Read game preview' : 'Game'}</Arrow>
        {f && <Arrow href={f.player_id ? l!.links.history : l!.links.props}>View props</Arrow>}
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
          <div className="relative mt-3 aspect-video overflow-hidden rounded-xl"><RecapPhoto image={recap.shown} onError={recap.fail} /></div>
          <PhotoCredit image={recap.shown} className="mt-1" />
        </>
      )
    }
    if (s.fallback) return <div className="mt-3 aspect-video overflow-hidden rounded-xl"><ScoreGraphic fallback={s.fallback} /></div>
  }
  if (s?.image) return <div className="relative mt-3 aspect-video overflow-hidden rounded-xl"><EditorialPhoto image={s.image} /></div>
  return null
}

// Completed: the final score with any OT detail and the best clip together, then the recap,
// further decisive plays, box score and community, the featured prop's graded result, the fan's
// pick with what other fans picked, and a card the fan earned on it. A result shows at once, with
// or without video; late clips and recaps join the same game.
function PastCard({ item, featured, forYou, crowd }: { item: GameItem; featured: boolean; forYou: ForYouState | null; crowd: Record<string, Counts> }) {
  const g = item.game
  const l = item.lead
  const result = l?.current?.resolution
  const headline = item.recap?.title || (!featured && l?.current?.headline) || null
  const ordered = orderResultClips(item.clips, playable)
  const lead = ordered[0] || null
  const others = ordered.slice(1, 4)
  const picks = forYou && Array.isArray(forYou.picks.picks) ? forYou.picks.picks : []
  const pick = picks.find((p) => p.matchKey === keyOf(g)) || null
  const cards = forYou && Array.isArray(forYou.cards) ? forYou.cards : []
  const card = cards.find((c) => c.league === g.league && String(c.gameId) === String(g.game_id) && c.status !== 'void') || null
  const graded = pickResult(pick)
  const line = crowdLine(pick, crowd[keyOf(g)], g)
  return (
    <Card>
      <ScoreRow g={g} big />
      {lead ? <div className="mt-3"><InlineClip clip={lead} /></div> : !featured && <RecapPicture item={item} />}
      {headline && <h3 className="mt-3 text-[22px] font-black leading-tight tracking-tight text-lp-text">{headline}</h3>}
      {item.recap?.excerpt && <p className="mt-1.5 line-clamp-3 text-[16px] leading-snug text-lp-muted">{item.recap.excerpt}</p>}
      <p className="mt-2 text-[13px] text-lp-muted">
        {[LEAGUE_LABEL[g.league] || g.league, lead ? (lead.kind === 'compilation' ? 'Game highlights' : 'Play') : null,
          item.recap?.story_time ? ago(item.recap.story_time) : null].filter(Boolean).join('  ·  ')}
      </p>
      {others.length > 0 && (
        <div className="mt-2 space-y-2">
          {others.map((c) => <InlineClip key={`${c.provider}:${c.clip_id}`} clip={c} compact />)}
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <Arrow href={g.link}>Box score</Arrow>
        <Arrow href={communityHref(g)}>{supportsCrowd(g.league) ? 'Game community' : 'Full game'}</Arrow>
      </div>
      {l?.featured && (
        <p className="mt-3 text-sm text-lp-muted">
          Pregame prop · {result
            ? <span className="font-semibold text-lp-text">{result.text}</span>
            : <><span className="font-semibold text-lp-text">{l.featured.player} · {l.featured.market_label} {num(l.featured.line)}</span> · Result pending</>}
        </p>
      )}
      {pick && (
        <div className="mt-5">
          <p className={`text-[13px] font-black uppercase tracking-wider ${graded === 'Lost' ? 'text-lp-muted' : 'text-lp-accent'}`}>
            Your pick <span aria-hidden className="mx-2">·</span> {graded || 'Waiting for the grade'}
          </p>
          <p className="mt-1 text-[20px] font-black text-lp-text">{pick.side === 'A' ? pick.teamA || g.away.name : pick.side === 'B' ? pick.teamB || g.home.name : 'Draw'} to win</p>
          {line && <p className="mt-1 text-[15px] text-lp-muted">{line}</p>}
          <div className="mt-2"><Arrow href="/compete">View your picks</Arrow></div>
        </div>
      )}
      {card && <div className="mt-3"><Arrow href="/collection">You earned a card{card.ribbon ? ` · ${card.ribbon}` : ''}</Arrow></div>}
      {item.recap && <div className="mt-2"><Arrow href={item.recap.link || g.link}>Recap</Arrow></div>}
    </Card>
  )
}
