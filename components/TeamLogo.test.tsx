import index from '../mobile/assets/team-logos/index.json'
import { setLogoIndex, type LogoIndex } from '../lib/teamLogos'
import { existsSync } from 'node:fs'
import { render } from '@testing-library/react'
import TeamLogo from './TeamLogo'
import { normalizeGame } from '../services/sports'

beforeEach(() => setLogoIndex(index as LogoIndex))
afterEach(() => setLogoIndex(null))

it('uses distinct local marks for the same abbreviation in different leagues', () => {
  const { container } = render(<>
    <TeamLogo league="NBA" team={{ abbrev: 'LA', name: 'Los Angeles Lakers' }} />
    <TeamLogo league="NFL" team={{ abbrev: 'LA', name: 'Los Angeles Rams' }} />
  </>)
  const sources = Array.from(container.querySelectorAll('img'), image => image.getAttribute('src'))
  expect(sources).toEqual(['/team-logos/nba/13.webp', '/team-logos/nfl/14.webp'])
  expect(sources.every(src => existsSync(`mobile/assets${src}`))).toBe(true)
})

it('keeps publisher logos for new clubs and leaves pending slots blank', () => {
  const providerLogo = 'https://example.invalid/new-club.png'
  const game = normalizeGame({
    home: { name: 'New Esports Club', logo: providerLogo },
    away: { name: 'Gentle Green', logo: providerLogo, participant: { state: 'pending' } },
  }, 'cod')
  const { container } = render(<>
    <TeamLogo league={game.league} team={game.homeTeam} />
    <TeamLogo league={game.league} team={game.awayTeam} />
  </>)
  const images = container.querySelectorAll('img')
  expect(images).toHaveLength(1)
  expect(images[0].getAttribute('src')).toBe(providerLogo)
  expect(images[0].getAttribute('loading')).toBe('lazy')
})
