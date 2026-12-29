import { useEffect, useState } from 'react'
import Link from 'next/link'
import { leagueLabel, relativeTime } from './LeagueSection'
import type { EditorialImage } from '../HomeEdition/types'
import { PhotoCredit, RecapPhoto, ScoreGraphic, useRecapImage, type ScoreFallback } from './RecapMedia'

// Game stories in News: the same saved previews and recaps the game page serves
// (/api/news/game-stories, backend/game_story_feed.py). A preview with a story lead is
// titled by the lead's headline and opens on the same featured finding as the game page.

interface LeadSummary {
  headline: string
  body: string
  featured: { player: string; market_label: string; line: number; provider: string; windows: { games: number; cleared: number }[] }
}
interface GameStoryCard {
  id: string; league: string; game_id: string; kind: 'preview' | 'recap'
  title: string; excerpt: string; story_time: string; start_time: string
  link?: string; lead?: LeadSummary
  // NFL recaps only: the free photo chosen for the headline, or the score graphic.
  image?: EditorialImage | null; fallback?: ScoreFallback | null
}

const num = (v: number) => (Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10))

export default function GameStories({ league }: { league?: string }) {
  const [cards, setCards] = useState<GameStoryCard[] | null>(null)

  useEffect(() => {
    let alive = true
    setCards(null)
    const q = league ? `&league=${encodeURIComponent(league)}` : ''
    fetch(`/api/news/game-stories?limit=30${q}`)
      .then(r => r.json())
      .then(d => { if (alive) setCards(Array.isArray(d?.stories) ? d.stories : []) })
      .catch(() => { if (alive) setCards([]) })
    return () => { alive = false }
  }, [league])

  if (!cards || cards.length === 0) return null
  // Previews with a featured finding first: they are the stories with something to check.
  const ordered = [...cards].sort((a, b) => Number(!!b.lead) - Number(!!a.lead))

  return (
    <section className="space-y-2">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-500">Game stories</h2>
      <div className="space-y-2">
        {ordered.map(c => <StoryRow key={c.id} c={c} />)}
      </div>
    </section>
  )
}

function StoryRow({ c }: { c: GameStoryCard }) {
  const w5 = c.lead?.featured.windows.find(w => w.games === 5)
  const recap = useRecapImage(c.image)
  const hasPicture = c.kind === 'recap' && c.fallback !== undefined
  return (
    <div>
      <Link href={c.link || `/game/${c.league}/${c.game_id}`}
        className="block overflow-hidden rounded-lg bg-zinc-900 hover:bg-zinc-800/80 transition-colors">
        {hasPicture && (recap.shown || c.fallback) && (
          <div className="relative aspect-[16/7] w-full">
            {recap.shown ? <RecapPhoto image={recap.shown} onError={recap.fail} /> : c.fallback && <ScoreGraphic fallback={c.fallback} />}
          </div>
        )}
        <div className="p-3">
          <p className="text-[11px] text-zinc-500">
            {[leagueLabel(c.league), c.kind === 'preview' ? 'Preview' : 'Recap', relativeTime(c.story_time)].filter(Boolean).join(' · ')}
          </p>
          <p className="mt-0.5 text-[15px] font-semibold leading-snug text-zinc-100">{c.title}</p>
          {c.lead && (
            <p className="mt-1 text-xs text-emerald-400">
              {c.lead.featured.provider} · {c.lead.featured.market_label} {num(c.lead.featured.line)}
              {w5 ? ` · cleared in ${w5.cleared} of the last 5` : ''}
            </p>
          )}
          <p className="mt-1 text-sm leading-relaxed text-zinc-400 line-clamp-2">{c.lead?.body || c.excerpt}</p>
        </div>
      </Link>
      {recap.shown && <PhotoCredit image={recap.shown} className="mt-1 px-1" />}
    </div>
  )
}
