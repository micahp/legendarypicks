import { useState } from 'react'
import { FeaturedControls, useCardSwipe } from '../FeaturedCarousel'
import LeadStory from './LeadStory'
import ResearchChartCard from './ResearchChart'
import type { Edition, Lead } from './types'

const gameKey = (lead: Lead) => `${lead.league}/${lead.game_id}`

// `ordered`: the slides in phase order from the homepage feed (gameFeed.ts), so the first slide
// matches the highest active phase. Editorial selection and free cards are unchanged.
export default function FeaturedGames({ edition, ordered }: { edition: Pick<Edition, 'lead' | 'discoveries' | 'free_research'>; ordered?: Lead[] }) {
  const { lead, discoveries, free_research } = edition
  const games = ordered || (lead ? [lead, ...discoveries] : discoveries)
  const slides = games.filter((game, i) => games.findIndex(g => gameKey(g) === gameKey(game)) === i)
  const [selected, setSelected] = useState<string>()
  const index = Math.max(0, slides.findIndex(g => gameKey(g) === selected))
  const choose = (next: number) => setSelected(gameKey(slides[(next + slides.length) % slides.length]))
  const swipe = useCardSwipe(step => choose(index + step))
  const game = slides[index]
  if (!game) return free_research[0] ? (
    <div className="my-8 md:hidden"><ResearchChartCard {...free_research[0]} /></div>
  ) : null

  const f = game.featured
  const chart = free_research.find(c => c.league === game.league && c.game_id === game.game_id &&
    c.player_id === f.player_id && c.market === f.market && c.line === f.line)
  return (
    <section aria-label="Featured games" className="mb-8 mt-3 space-y-2 md:mb-10"
      {...(slides.length > 1 ? swipe : {})}>
      <FeaturedControls item="game" index={index} choose={choose}
        cards={slides.map(g => ({ key: gameKey(g), label: g.header }))} />
      <div key={gameKey(game)} aria-live="polite" className={`grid items-stretch gap-5 ${chart ? 'md:grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)]' : ''}`}>
        <LeadStory lead={game} />
        {chart && <ResearchChartCard {...chart} kicker={chart.frozen ? 'Pregame research' : undefined} />}
      </div>
    </section>
  )
}
