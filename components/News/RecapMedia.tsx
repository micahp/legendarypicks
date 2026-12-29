import { imageFailure } from '../../lib/imageFailure'
import { useState } from 'react'
import type { EditorialImage } from '../HomeEdition/types'
import { teamColor } from '../../lib/teamColors'

// NFL recap pictures (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md): the free photo the
// server chose for the headline, or LP's own score graphic when there is none or it fails to
// load. The graphic needs no logo and no remote file, so a recap card is never blank.

export interface ScoreSide { abbrev: string; name: string; score: number; color?: string | null }
export interface ScoreFallback {
  kind: 'score'; league: string; away: ScoreSide; home: ScoreSide; winner: 'away' | 'home' | null; stat?: string | null
}

export function ScoreGraphic({ fallback, className = '' }: { fallback: ScoreFallback; className?: string }) {
  const color = (s: ScoreSide) => s.color || teamColor(fallback.league, s.abbrev)
  const { away, home, winner } = fallback
  const side = (s: ScoreSide, which: 'away' | 'home') => (
    <div className={`flex flex-col items-center ${winner && winner !== which ? 'opacity-70' : ''}`}>
      <span className="text-2xl font-black tracking-tight text-white sm:text-3xl">{s.abbrev}</span>
      <span className="text-4xl font-black tabular-nums text-white sm:text-5xl">{s.score}</span>
    </div>
  )
  return (
    <div data-testid="score-graphic" role="img"
      aria-label={`Final: ${away.name} ${away.score}, ${home.name} ${home.score}`}
      className={`relative flex h-full min-h-[7rem] w-full flex-col items-center justify-center gap-2 overflow-hidden ${className}`}
      style={{ background: `linear-gradient(110deg, ${color(away)} 0%, ${color(away)} 47%, ${color(home)} 53%, ${color(home)} 100%)` }}>
      <div className="flex items-center gap-6 sm:gap-10">
        {side(away, 'away')}
        <span className="text-xs font-bold uppercase tracking-widest text-white/80">Final</span>
        {side(home, 'home')}
      </div>
      {fallback.stat && <p className="px-4 text-center text-xs font-semibold text-white/90 sm:text-sm">{fallback.stat}</p>}
    </div>
  )
}

// The photo with its archive or setting label. onError hands the slot back to the graphic.
export function RecapPhoto({ image, onError, className = '' }: {
  image: EditorialImage; onError: () => void; className?: string
}) {
  const label = image.archive_caption || image.participant_caption
  return (
    <figure className={`relative m-0 h-full w-full ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={image.url} alt={image.alt || ''} loading="lazy" decoding="async" onError={() => { imageFailure('RecapPhoto', image.url); onError() }}
        className="h-full w-full object-cover" style={{ objectPosition: `${image.focal.x}% ${image.focal.y}%` }} />
      {label && (
        <figcaption className="absolute left-2 top-2 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-semibold text-white">
          {label}
        </figcaption>
      )}
    </figure>
  )
}

// Credit and license links, rendered outside the card's own link so they stay reachable.
export function PhotoCredit({ image, className = '' }: { image: EditorialImage; className?: string }) {
  return (
    <p className={`text-[11px] text-zinc-500 ${className}`}>
      Photo: {image.source ? <a className="underline" href={image.source} target="_blank" rel="noopener noreferrer">{image.credit}</a> : image.credit}
      {image.license && <> (<a className="underline" href={image.license} target="_blank" rel="noopener noreferrer">{image.license_name || 'license'}</a>)</>}
      {image.changes && <>. {image.changes}</>}
      {image.share_alike && <>. Shared under the same license</>}
    </p>
  )
}

// The failure state belongs to one asset: a new image id clears it.
export function useRecapImage(image?: EditorialImage | null) {
  const [failed, setFailed] = useState<string | null>(null)
  const shown = image && failed !== image.id ? image : null
  return { shown, fail: () => image && setFailed(image.id) }
}
