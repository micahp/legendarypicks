import { useEffect, useState } from 'react'
import type { EditorialImage } from '../HomeEdition/types'
import type { Clip } from './Highlights'
import type { StoryLead } from './GameStoryLead'
import type { GamePropsData } from './useGameProps'
import { Gauge } from './WhatDecidedIt'
import { PhotoCredit, RecapPhoto, ScoreGraphic, useRecapImage, type ScoreFallback } from '../News/RecapMedia'
import { heroSlots } from '../News/recapCredit'

// The top of a finished NFL game: the result as a headline over an approved photo, the
// pregame featured prop with how it landed, and the first clips. The server picks the
// headline and photo from the stored final (backend/nfl_recap.py).
export interface Recap {
  headline: string
  image: (EditorialImage & { alt: string }) | null
  winner: { team: string; color: string | null }
  play: { text: string; period: number; clock: string } | null
  // With LP_RECAP_PHOTOS=on: the phone crop and LP's score graphic for when no photo qualifies.
  image_mobile?: (EditorialImage & { alt: string }) | null
  fallback?: ScoreFallback | null
}

// undefined while loading, null when there is no stored final to read.
export function useRecap(gameId?: string) {
  const [found, setFound] = useState<{ gameId: string; recap: Recap | null }>()
  useEffect(() => {
    if (!gameId) return
    let alive = true
    fetch(`/api/nfl/game/${gameId}/recap`)
      .then(r => { if (!r.ok) throw new Error(`Recap ${r.status}`); return r.json() })
      .then(d => { if (alive) setFound({ gameId, recap: d.recap || null }) })
      .catch(err => { console.error('Error fetching recap', err); if (alive) setFound({ gameId, recap: null }) })
    return () => { alive = false }
  }, [gameId])
  if (!gameId) return null
  return found?.gameId === gameId ? found.recap : undefined
}

function Hero({ recap }: { recap: Recap }) {
  if (recap.fallback !== undefined) return <SelectedHero recap={recap} />
  const { image, play, winner } = recap
  return (
    <div>
      <div className="relative aspect-[4/3] overflow-hidden rounded-xl bg-zinc-800 sm:aspect-[1.85]"
        style={image || !winner.color ? undefined : { backgroundColor: winner.color }}>
        {image && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={image.url} alt={image.alt} className="h-full w-full object-cover"
            style={{ objectPosition: `${image.focal.x}% ${image.focal.y}%` }} />
        )}
        <Overlay recap={recap} play={play} />
      </div>
      {image && (
        <p className="mt-1.5 text-[11px] text-zinc-500">
          {[image.test_only && 'Test only', image.disclosure].filter(Boolean).map(s => `${s}. `)}
          Photo: {image.source ? <a className="underline" href={image.source}>{image.credit}</a> : image.credit}
          {image.license && <> (<a className="underline" href={image.license}>license</a>)</>}
          {['crop', 'edit'].includes(image.kind) && '. Changed from the original'}
        </p>
      )}
    </div>
  )
}

function Overlay({ recap, play }: { recap: Recap; play: Recap['play'] }) {
  return (
    <>
      <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/40 to-transparent" />
      <div className="absolute inset-x-0 bottom-0 p-4 sm:p-6">
        <h1 className="max-w-xl text-xl font-extrabold leading-tight text-white sm:text-3xl">
          {/* Keep the score on one line. */}
          {recap.headline.replace(/(\d)-(\d+)$/, '$1\u2011$2')}
        </h1>
        {play && <p className="mt-2 text-xs text-zinc-200 sm:text-sm">Ahead for good: {play.period > 4 ? 'OT' : `Q${play.period}`} {play.clock} · {play.text}</p>}
      </div>
    </>
  )
}

// The free photo chosen for this headline (backend/recap_photos.py), the phone crop on small
// screens, and the score graphic when no photo qualifies or one fails to load.
function SelectedHero({ recap }: { recap: Recap }) {
  const hero = useRecapImage(recap.image)
  const mobile = useRecapImage(recap.image_mobile)
  // Each breakpoint credits only the photo it shows (components/News/recapCredit.ts).
  const slots = heroSlots(hero.shown, mobile.shown)
  const graphic = recap.fallback && <ScoreGraphic fallback={recap.fallback} className="absolute inset-0 pb-24 sm:pb-28" />
  return (
    <div>
      <div className="relative aspect-[4/3] overflow-hidden rounded-xl bg-zinc-800 sm:aspect-[1.85]">
        <div className="absolute inset-0 hidden sm:block" data-testid="hero-desktop">
          {slots.desktop ? <RecapPhoto image={slots.desktop} onError={hero.fail} /> : graphic}
        </div>
        <div className="absolute inset-0 sm:hidden" data-testid="hero-phone">
          {slots.phone ? <RecapPhoto image={slots.phone} onError={mobile.fail} /> : graphic}
        </div>
        <Overlay recap={recap} play={recap.play} />
      </div>
      {slots.desktop && <div className="hidden sm:block" data-testid="credit-desktop"><PhotoCredit image={slots.desktop} className="mt-1.5" /></div>}
      {slots.phone && <div className="sm:hidden" data-testid="credit-phone"><PhotoCredit image={slots.phone} className="mt-1.5" /></div>}
    </div>
  )
}

// The line stays the one published before kickoff. Books settle a player at different lines,
// but the stat he finished with is the same, so only `actual` is read from the settled props.
function FeaturedProp({ lead, props }: { lead?: StoryLead | null; props: GamePropsData }) {
  if (lead === undefined || props.loading) return <div className="h-48 animate-pulse rounded-xl bg-zinc-900 lg:w-1/3 lg:shrink-0" />
  const f = lead?.featured
  const settled = f && props.players.find(p => p.player_id === f.player_id)?.props
    .find(p => p.market === f.market && p.result?.actual != null)
  const top = props.leaders[0]
  const shown = f && settled?.result
    ? { id: f.player_id, name: f.player, team: f.team, market: f.market, label: f.market_label, line: f.line, actual: Number(settled.result.actual) }
    : top && { id: top.player_id, name: top.name, team: top.team, market: top.market, label: top.market.replace(/_/g, ' '), line: top.line, actual: top.actual }
  if (!shown) return null
  return (
    <section aria-label="Featured prop" className="rounded-xl bg-zinc-900 p-4 sm:p-5 lg:w-1/3 lg:shrink-0">
      <h2 className="text-[11px] font-bold uppercase tracking-wider text-zinc-500">{settled ? 'Featured prop' : 'Furthest from its line'}</h2>
      <a href={`/player/${shown.id}`} className="mt-3 block text-xl font-bold text-zinc-100 hover:text-emerald-400">
        {shown.name} <span className="text-xs font-normal text-zinc-500">{shown.team}</span>
      </a>
      <p className="mb-2 text-sm capitalize text-zinc-400">{shown.label}</p>
      <Gauge l={shown} />
      {f && settled && (
        <>
          <dl className="mt-5 grid grid-cols-3 text-center">
            {f.windows.map(w => (
              <div key={w.games} className="flex flex-col-reverse">
                <dt className="text-[11px] text-zinc-500">Last {w.games}</dt>
                <dd className="font-bold tabular-nums text-zinc-100">{w.cleared}/{w.games}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-[11px] text-zinc-500">Games over {f.line} before kickoff. Line: {f.provider}.</p>
        </>
      )}
    </section>
  )
}

const length = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`

function ClipTiles({ clips, posts, onAll }: { clips: Clip[]; posts: { id: string; label: string }[]; onAll: () => void }) {
  const box = 'relative flex aspect-video w-full flex-col justify-end overflow-hidden rounded-lg bg-zinc-800 p-3 text-left hover:bg-zinc-700'
  const play = <span aria-hidden className="absolute left-3 top-3 text-sm text-white">▶</span>
  if (!clips.length && !posts.length) return null
  return (
    <section aria-label="Highlights">
      <div className="mb-2 flex items-baseline justify-between">
        <h2 className="text-lg font-bold text-zinc-100">Highlights</h2>
        <button type="button" onClick={onAll} className="text-sm text-zinc-400 hover:text-white">See all</button>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {clips.length ? clips.slice(0, 4).map(c => (
          <a key={c.id} href={c.url} target="_blank" rel="noopener noreferrer" className={box}>
            {play}
            {!!c.duration && <span className="absolute right-3 top-3 text-xs tabular-nums text-zinc-300">{length(c.duration)}</span>}
            <span className="line-clamp-2 text-xs font-semibold leading-snug text-zinc-100 sm:line-clamp-3 sm:text-sm">{c.title}</span>
            <span className="mt-1 text-[11px] text-zinc-400">{c.source || 'NFL.com'} ↗</span>
          </a>
        )) : posts.slice(0, 4).map(p => (
          <button key={p.id} type="button" onClick={onAll} className={box}>
            {play}
            <span className="line-clamp-3 text-xs font-semibold leading-snug text-zinc-100 sm:text-sm">{p.label}</span>
          </button>
        ))}
      </div>
    </section>
  )
}

export default function GameRecap({ gameId, recap, props, clips, posts, onAllClips }: {
  gameId: string; recap: Recap; props: GamePropsData
  clips: Clip[]; posts: { id: string; label: string }[]; onAllClips: () => void
}) {
  const [lead, setLead] = useState<StoryLead | null>()
  useEffect(() => {
    let alive = true
    setLead(undefined)
    fetch(`/api/game/nfl/${gameId}/lead`)
      .then(r => r.json())
      .then(d => { if (alive) setLead(d?.lead || null) })
      .catch(() => { if (alive) setLead(null) })
    return () => { alive = false }
  }, [gameId])
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-5 lg:flex-row">
        <div className="min-w-0 lg:flex-1"><Hero recap={recap} /></div>
        <FeaturedProp lead={lead} props={props} />
      </div>
      <ClipTiles clips={clips} posts={posts} onAll={onAllClips} />
    </div>
  )
}
