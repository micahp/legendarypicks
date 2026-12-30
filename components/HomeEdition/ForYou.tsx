import { imageFailure } from '../../lib/imageFailure'
// Home's For You, drawn to the approved mobile mockup v3 (docs/design/for-you/For-You-Mobile-v3.png,
// spec docs/specifications/HOME-FOR-YOU-COMMUNITY.md). One continuous surface inside the shell's
// gutters: no panels, outlines, rules or shadows. Groups are set apart only by a 10px band that runs
// edge to edge (.lp-for-you-band in styles/globals.css). Only the collectible has card styling.
// What each item says comes from components/HomeEdition/forYouFeed.ts.
import Link from 'next/link'
import { useState } from 'react'
import type { SyntheticEvent } from 'react'
import MiniCard from '../Collectibles/MiniCard'
import TeamLogo from '../TeamLogo'
import PhotoInfo from './PhotoInfo'
import { supportsCrowd } from '../Game/Community'
import type { EditorialImage, SlateGame } from './types'
import type { ForYouState } from './useForYou'
import type { Counts } from './homeOrder'
import { InlineClip } from './HomePlayer'
import { postNextGoalPick, postWinnerPick, useFinalScore } from './useForYou'
import {
  DRAW_LEAGUES, SLOT_BOX, anchor, earnedCrowd, earnedHeadline, keyOf, leagueLabel, parseStatLine, shortAgo, startLabel,
} from './forYouFeed'
import type { CardPhoto, Item } from './forYouFeed'

type Of<K extends Item['kind']> = Extract<Item, { kind: K }>

const scoreOf = (v: number | string | null | undefined) => (v === null || v === undefined || v === '' ? null : Number(v))
const scoreline = (g: SlateGame) => {
  const a = scoreOf(g.away.score), h = scoreOf(g.home.score)
  return a === null || h === null || g.state === 'pre' ? `${g.away.abbrev} at ${g.home.abbrev}` : `${g.away.abbrev} ${a} – ${h} ${g.home.abbrev}`
}
// The period, then the clock: the scoreboard's "4:16 - 1st" reads "1st · 4:16" as in the mockup.
export function liveClock(g: Pick<SlateGame, 'status_detail' | 'clock'>): string {
  const detail = (g.status_detail || g.clock || '').trim()
  const m = /^(\d{1,2}:\d{2}(?:\.\d)?) - (.+)$/.exec(detail)
  return m ? `${m[2]} · ${m[1]}` : detail.replace(/\s+-\s+/, ' · ')
}
const communityHref = (league: string, gameId: string, link?: string) =>
  supportsCrowd(league) ? `/game/${league}/${gameId}#community` : (link || `/game/${league}/${gameId}`)

export default function ForYou({ state, crowd = {} }: { state: ForYouState; crowd?: Record<string, Counts> }) {
  const { feed, filter, setFilter, chosen, setChosen, leagues } = state
  const [editing, setEditing] = useState(false)
  if (!leagues.length && !feed.failed.length) return null
  return (
    <section aria-label="For You" className="text-lp-text">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-[30px] font-black leading-tight tracking-[-0.03em]">For You</h2>
        {leagues.length > 0 && (
          <button type="button" onClick={() => setEditing((v) => !v)} aria-expanded={editing}
            className="text-base font-bold text-lp-accent">{editing ? 'Done' : 'Personalize'}</button>
        )}
      </div>

      {editing && <Personalize leagues={leagues} chosen={chosen} save={setChosen} />}

      {feed.filters.length > 0 && (
        <div role="group" aria-label="Show in For You" className="mt-3 flex gap-2 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {feed.filters.map((f) => {
            const on = f === filter
            return (
              <button key={f} type="button" aria-pressed={on} onClick={() => setFilter(f)}
                className={`shrink-0 rounded-full px-3 py-2 text-[13px] font-bold ${on ? 'bg-lp-accent text-lp-on-accent' : 'bg-lp-sunk text-lp-text'}`}>
                {f === 'All' ? 'All' : leagueLabel(f)}
              </button>
            )
          })}
        </div>
      )}

      {feed.failed.length > 0 && (
        <p className="mt-4 text-sm text-lp-muted" role="status">
          {feed.failed.length === 2 ? 'Your picks and cards could not load right now.' : feed.failed[0] === 'picks' ? 'Your picks could not load right now.' : 'Your cards could not load right now.'}
        </p>
      )}

      {feed.groups.length === 0 && leagues.length > 0 && (
        <p className="mt-5 text-sm text-lp-muted">Nothing from the leagues you chose right now.</p>
      )}

      <div className="mt-5">
        {feed.groups.map((group, i) => (
          <div key={group[0].key}>
            {i > 0 && <div aria-hidden data-testid="for-you-band" className="lp-for-you-band -mx-4 my-4 h-[10px]" />}
            <div className="space-y-6">
              {group.map((item) => <ItemView key={item.key} item={item} state={state} crowd={crowd} />)}
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

function Personalize({ leagues, chosen, save }: { leagues: string[]; chosen: string[] | null; save: (next: string[] | null) => void }) {
  const kept = chosen && chosen.length ? chosen : leagues
  const toggle = (lg: string) => {
    const next = kept.includes(lg) ? kept.filter((x) => x !== lg) : [...kept, lg]
    save(next.length === leagues.length || next.length === 0 ? null : next)
  }
  return (
    <fieldset className="mt-3">
      <legend className="text-sm text-lp-muted">Leagues to show in For You</legend>
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2">
        {leagues.map((lg) => (
          <label key={lg} className="flex items-center gap-2 text-[15px] font-bold">
            <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--c-accent))]" checked={kept.includes(lg)} onChange={() => toggle(lg)} />
            {leagueLabel(lg)}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function ItemView({ item, state, crowd }: { item: Item; state: ForYouState; crowd: Record<string, Counts> }) {
  switch (item.kind) {
    case 'live_moment': return <LiveMoment item={item} counts={crowd[keyOf(item.game.league, String(item.game.game_id))]} />
    case 'earned': return <Earned item={item} />
    case 'live_pick': return <LivePickRow item={item} saved={item.pick === 'next_goal' && state.savedGoal === String(item.game.game_id)} />
    case 'live_question': return <LiveQuestion item={item} state={state} />
    case 'upcoming': return <Upcoming item={item} state={state} />
  }
}

function Avatar({ name }: { name: string }) {
  return (
    <span aria-hidden className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-lp-sunk text-sm font-black text-lp-text">
      {(name.trim()[0] || '?').toUpperCase()}
    </span>
  )
}

// A library photo with the credit its license asks for, kept clear of the card on the right.
function InsetPhoto({ image, slot }: { image: CardPhoto | EditorialImage; slot: { w: number; h: number } }) {
  const ed = image as EditorialImage
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null)
  const label = [ed.test_only ? 'Test only' : null, ed.disclosure].filter(Boolean).join(' · ')
  const credit = [ed.archive_caption, image.credit && image.credit !== ed.disclosure ? image.credit : null].filter(Boolean).join(' · ')
  const place = (e: SyntheticEvent<HTMLImageElement>) => {
    const img = e.currentTarget
    if (img.naturalWidth && img.clientWidth) {
      setPos(anchor(image.focal, { w: img.naturalWidth, h: img.naturalHeight }, { w: img.clientWidth, h: img.clientHeight }, slot))
    }
  }
  return (
    <>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={image.url} onError={() => imageFailure('InsetPhoto', image.url)} alt="" loading="lazy" decoding="async" onLoad={place} className="absolute inset-0 h-full w-full object-cover"
        style={{ objectPosition: pos ? `${pos.x}% ${pos.y}%` : `${image.focal?.x ?? 50}% 20%`, opacity: pos ? 1 : 0, transition: 'opacity .2s' }} />
      {label && (
        <span className="absolute left-1.5 top-1.5 max-w-[60%] rounded bg-black/55 px-1.5 py-0.5 text-[9px] font-semibold leading-tight text-white/90">{label}</span>
      )}
      <PhotoInfo key={image.url} text={credit} corner="bottom-1 left-1" />
    </>
  )
}

function Earned({ item }: { item: Of<'earned'> }) {
  const { card, game } = item
  const who = card.signature && card.signature !== 'LP fan' ? card.signature : 'You'
  const crowd = earnedCrowd(card)
  const line = parseStatLine(card.statLine)
  const final = useFinalScore(card.league, card.gameId, card.gameDate, !!game || !!line)
  const result = game
    ? { text: scoreline(game), state: game.state === 'post' ? (game.status_detail || 'Final') : game.state === 'in' ? liveClock(game) : '' }
    : line
      ? { text: `${line.away} ${line.awayScore} – ${line.homeScore} ${line.home}`, state: 'Final' }
      : final
        ? { text: `${final.away} ${final.awayScore} – ${final.homeScore} ${final.home}`, state: final.final ? 'Final' : '' }
        : { text: [card.away, card.home].filter(Boolean).join(' vs '), state: card.gameDate ? new Date(`${card.gameDate}T12:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' }) : '' }
  return (
    <article>
      <div className="flex items-center gap-3">
        <Avatar name={who} />
        <p className="min-w-0 truncate text-[15px]">
          <b className="font-bold">{who}</b>
          <span className="ml-2 text-lp-muted">{leagueLabel(card.league)} · {shortAgo(card.eventAt || card.createdAt)}</span>
        </p>
        <span className="ml-auto shrink-0 text-[13px] font-bold text-lp-accent">Card earned</span>
      </div>
      <h3 className="mt-3 text-[24px] font-black leading-tight tracking-[-0.02em]">{earnedHeadline(card)}</h3>
      <Link href={`/c/${card.code}`} aria-label={`Open your ${card.name} card`} className="relative mt-4 block aspect-[358/163] md:max-w-[560px]">
        <div className="absolute inset-0 overflow-hidden rounded-xl"
          style={item.image ? undefined : { background: `linear-gradient(110deg, ${card.color || '#1e293b'}, #04060b)` }}>
          {item.image && <InsetPhoto image={item.image} slot={item.imageSlot === 'story' ? SLOT_BOX.story : SLOT_BOX.mobile} />}
        </div>
        <MiniCard card={card} className="absolute -top-[6%] right-[3%] h-[112%] rotate-[3deg]" />
      </Link>
      {result.text && (
        <div className="relative z-10 mt-5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 md:max-w-[560px]">
          <p className="text-[17px] font-black">
            {result.text}
            {result.state && <span className="ml-2 text-xs font-bold uppercase text-lp-muted">{result.state}</span>}
          </p>
          <Link href={communityHref(card.league, card.gameId, game?.link)} className="text-[15px] font-bold text-lp-accent">
            {supportsCrowd(card.league) ? 'Game community' : 'Game details'} <span aria-hidden>↗</span>
          </Link>
        </div>
      )}
      {crowd && <p className="mt-1 text-[15px] text-lp-muted">{crowd}</p>}
    </article>
  )
}

function LiveHeader({ game }: { game: SlateGame }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <p className="min-w-0 text-[13px] font-bold uppercase text-lp-live">
        <span aria-hidden>● </span>Live{liveClock(game) && <span className="ml-3 normal-case">{liveClock(game)}</span>}
      </p>
      <p className="shrink-0 text-[15px] font-black">{scoreline(game)}</p>
    </div>
  )
}

function Portrait({ photo, league, team, size }: { photo: CardPhoto | null | undefined; league: string; team: string | null; size: number }) {
  const box = { width: size, height: size }
  if (photo?.url) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img src={photo.url} alt="" aria-hidden loading="lazy" decoding="async" style={{ ...box, objectPosition: `${photo.focal?.x ?? 50}% ${photo.focal?.y ?? 25}%` }}
        className="shrink-0 rounded-full bg-lp-sunk object-cover" />
    )
  }
  return (
    <span aria-hidden style={box} className="flex shrink-0 items-center justify-center rounded-full bg-lp-sunk">
      {team && <TeamLogo league={league} team={team} size={Math.round(size * 0.62)} fallback={<span className="text-xs font-black">{team}</span>} />}
    </span>
  )
}

// A play from a game under way: the current score, the clip in place (playable sources only; a
// publisher link otherwise), the fan's pick in that game, and the game's community.
function LiveMoment({ item, counts }: { item: Of<'live_moment'>; counts?: Counts }) {
  const { game, clip } = item
  const picks = counts && counts.total > 0 ? `${counts.total.toLocaleString('en-US')} ${counts.total === 1 ? 'pick' : 'picks'}` : null
  return (
    <div>
      <LiveHeader game={game} />
      <div className="mt-3"><InlineClip clip={clip} /></div>
      <h3 className="mt-3 text-[22px] font-black leading-tight tracking-[-0.02em]">{clip.headline}</h3>
      {item.progress && <p className="mt-1 text-[15px] text-lp-muted">{item.progress}</p>}
      <div className="mt-3 flex items-baseline justify-between gap-3">
        <Link href={communityHref(game.league, String(game.game_id), game.link)} className="text-[15px] font-bold text-lp-accent">
          {supportsCrowd(game.league) ? 'Game community' : 'Game details'} <span aria-hidden>→</span>
        </Link>
        {picks && <span className="text-[14px] font-bold text-lp-muted">{picks}</span>}
      </div>
    </div>
  )
}

function LivePickRow({ item, saved }: { item: Of<'live_pick'>; saved: boolean }) {
  const { game } = item
  return (
    <div>
      <LiveHeader game={game} />
      <Link href={game.link} className="mt-3 flex items-center gap-4" aria-label={`${item.name}, ${item.progress}. Open ${game.away.abbrev} at ${game.home.abbrev}`}>
        <Portrait photo={item.photo} league={item.league} team={item.team} size={48} />
        <span className="min-w-0">
          <span className="block truncate text-[18px] font-black">{item.name}</span>
          <span className="block text-[15px] text-lp-muted">{item.progress}</span>
          {saved && <span role="status" className="block text-[13px] font-bold text-lp-accent">Saved. The server has your pick.</span>}
        </span>
        <span aria-hidden className="ml-auto text-xl text-lp-accent">→</span>
      </Link>
    </div>
  )
}

function LiveQuestion({ item, state }: { item: Of<'live_question'>; state: ForYouState }) {
  const { game } = item
  const [saving, setSaving] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<string | null>(null)
  const choose = async (athleteId: string, name: string) => {
    setSaving(athleteId); setError(null)
    const out = await postNextGoalPick(game.league, String(game.game_id), athleteId)
    if (!out.ok) { setSaving(null); setError(out.error || 'The pick was not saved.'); return }
    // Read the pick back from the server before saying it is in; the feed then shows it as yours.
    const back = await state.readLive(game.league, String(game.game_id))
    setSaving(null)
    const found = back?.picks.some((p) => p.athleteId === athleteId && (p.settledAt === null || p.settledAt === undefined))
    if (found) { setSaved(`${name} is your pick to score next.`); state.setSavedGoal(String(game.game_id)) }
    else setError('The pick was sent, but it did not show on your picks yet. Check the game page.')
  }
  return (
    <div>
      <LiveHeader game={game} />
      <h3 className="mt-2 text-[26px] font-black leading-tight tracking-[-0.02em]">Who scores next?</h3>
      <div className="mt-3 flex flex-wrap gap-x-8 gap-y-3">
        {item.teams.flatMap((team) => team.skaters.map((s) => (
          <button key={s.athleteId} type="button" disabled={!!saving} onClick={() => choose(s.athleteId, s.name)}
            aria-label={`Pick ${s.name} (${team.abbrev}) to score next`} className="flex items-center gap-3 text-left disabled:opacity-60">
            <Portrait photo={s.photo} league={item.league} team={team.abbrev} size={36} />
            <span className="text-[16px] font-bold">{saving === s.athleteId ? 'Saving…' : s.name}</span>
          </button>
        )))}
      </div>
      <p aria-live="polite" className={`mt-2 text-sm ${error ? 'text-lp-neg' : 'text-lp-muted'}`}>{error || saved || ''}</p>
    </div>
  )
}

function Upcoming({ item, state }: { item: Of<'upcoming'>; state: ForYouState }) {
  return <WinnerPick game={item.game} pick={item.pick} state={state} />
}

// The winner question for an upcoming game, saved through the existing winner pick and read back.
// For You used to ask it; on Home it now sits on the game in Upcoming.
export function WinnerPick({ game, pick, state, compact = false }: { game: SlateGame; pick: { side: string } | null; state: ForYouState; compact?: boolean }) {
  const item = { pick }
  const key = keyOf(game.league, String(game.game_id))
  const [saving, setSaving] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const { when, question } = startLabel(game.start_time)
  const picked = item.pick?.side || null
  const sides: { side: string; abbrev: string | null; name: string }[] = [
    { side: 'A', abbrev: game.away.abbrev, name: game.away.nickname || game.away.name || game.away.abbrev },
    { side: 'B', abbrev: game.home.abbrev, name: game.home.nickname || game.home.name || game.home.abbrev },
    ...(DRAW_LEAGUES.includes(game.league) ? [{ side: 'D', abbrev: null, name: 'Draw' }] : []),
  ]
  const choose = async (side: string) => {
    setSaving(side); setError(null)
    const out = await postWinnerPick(game.league, key, side)
    if (!out.ok) { setSaving(null); setError(out.error || 'The pick was not saved.'); return }
    // Hold this game in place before the picks re-read, so the block never jumps to the next game
    // between the save and its confirmation. The confirmation is the server's own record, read back.
    state.setHeld(key)
    const rows = await state.picks.refresh()
    setSaving(null)
    if (!rows?.some((p) => p.matchKey === key && p.side === side)) setError('The pick was sent, but it did not show on your picks yet.')
  }
  const justSaved = state.held === key && !!picked
  const pickedName = sides.find((s) => s.side === picked)?.name
  const lock = new Date(Date.parse(game.start_time || '')).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago' })
  return (
    <div>
      {!compact && (
        <p className="text-[13px] font-bold uppercase tracking-wide text-lp-muted">
          {game.away.abbrev} at {game.home.abbrev}{when && <><span aria-hidden className="mx-3">·</span>{when}</>}
        </p>
      )}
      <h3 className={compact ? 'text-[17px] font-extrabold text-lp-text' : 'mt-2 text-[26px] font-black leading-tight tracking-[-0.02em]'}>{question}</h3>
      <div role="group" aria-label={question} className="mt-3 flex flex-wrap gap-x-8 gap-y-3">
        {sides.map((s) => {
          const mine = picked === s.side
          return (
            <button key={s.side} type="button" aria-pressed={mine} disabled={!!saving} onClick={() => choose(s.side)}
              className="flex items-center gap-3 text-left disabled:opacity-60">
              <Portrait photo={null} league={game.league} team={s.abbrev} size={36} />
              <span className={`text-[16px] font-bold ${mine ? 'text-lp-accent' : ''}`}>
                {saving === s.side ? 'Saving…' : s.name}{mine && <span aria-hidden> ✓</span>}
              </span>
            </button>
          )
        })}
      </div>
      <p aria-live="polite" className={`mt-2 text-sm ${error ? 'text-lp-neg' : justSaved ? 'font-bold text-lp-accent' : 'text-lp-muted'}`}>
        {error || (justSaved ? `Saved: ${pickedName} to win. It locks at ${lock} CT.` : picked ? `Your pick is saved. It locks at ${lock} CT.` : '')}
      </p>
      {justSaved && !compact && (
        <button type="button" onClick={() => state.setHeld(null)} className="mt-2 text-[15px] font-bold text-lp-accent">
          Next game <span aria-hidden>→</span>
        </button>
      )}
    </div>
  )
}
