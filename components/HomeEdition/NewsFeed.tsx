import { useState } from 'react'
import type { AroundRow, EditorialStory } from './homeOrder'
import { LEAGUE_LABEL, ago } from './format'

// Top Stories and Around the Leagues (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md, the
// December 30 mockups): a compact headline, an optional inset picture, the outlet and how fresh it
// is, opening the outlet's coverage. Flat rows on the page surface: no panels or rules.

const label = (league: string) => LEAGUE_LABEL[league] || ({ ncaaf: 'College football', mls: 'MLS', ufc: 'UFC', atp: 'Tennis', wta: 'Tennis' } as Record<string, string>)[league] || league.toUpperCase()
const source = (s: string) => (/^espn(-|$)/i.test(s) ? 'ESPN' : s)

function Inset({ src }: { src: string | null | undefined }) {
  const [broken, setBroken] = useState(false)
  if (!src || broken || !/^https:\/\//.test(src)) return null
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={() => setBroken(true)}
    className="h-[84px] w-[120px] shrink-0 rounded-[10px] bg-lp-sunk object-cover md:h-[96px] md:w-[144px]" />
}

function Row({ href, image, headline, meta }: { href: string; image: string | null | undefined; headline: string; meta: string }) {
  return (
    <li>
      <a href={href} target="_blank" rel="noopener noreferrer" className="group flex items-center gap-4">
        <Inset src={image} />
        <span className="min-w-0">
          <span className="block text-[17px] font-extrabold leading-snug text-lp-text group-hover:underline">{headline}</span>
          <span className="mt-1.5 block text-[13px] text-lp-muted">{meta}</span>
        </span>
      </a>
    </li>
  )
}

export function TopStories({ stories }: { stories: EditorialStory[] }) {
  if (!stories.length) return null
  return (
    <section aria-labelledby="top-stories" className="text-lp-text">
      <h2 id="top-stories" className="text-[30px] font-black leading-tight tracking-[-0.03em]">Top Stories</h2>
      <ul className="mt-4 space-y-5">
        {stories.map((s) => (
          <Row key={s.id} href={s.url} image={s.image_url} headline={s.headline}
            meta={[label(s.league), source(s.source), ago(s.published)].filter(Boolean).join('  ·  ')} />
        ))}
      </ul>
    </section>
  )
}

const FIRST = 4

export function AroundTheLeaguesFeed({ items }: { items: AroundRow[] }) {
  const [open, setOpen] = useState(false)
  if (!items.length) return null
  return (
    <section aria-labelledby="around-leagues" className="text-lp-text">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="around-leagues" className="text-[30px] font-black leading-tight tracking-[-0.03em]">Around the Leagues</h2>
        <a href="/news" className="text-base font-bold text-lp-accent hover:underline">News <span aria-hidden>→</span></a>
      </div>
      <ul className="mt-4 space-y-5">
        {(open ? items : items.slice(0, FIRST)).map((it) => (
          <Row key={it.key} href={it.url} image={it.image} headline={it.headline}
            meta={[label(it.league), source(it.source), ago(it.published)].filter(Boolean).join('  ·  ')} />
        ))}
      </ul>
      {items.length > FIRST && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="mt-4 text-sm font-extrabold text-lp-accent hover:underline">
          {open ? 'Show fewer' : `Show ${items.length - FIRST} more`}
        </button>
      )}
    </section>
  )
}
