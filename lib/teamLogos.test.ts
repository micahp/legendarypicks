import index from '../mobile/assets/team-logos/index.json'
import { resolveTeamLogo, type LogoIndex } from './teamLogos'
// eslint-disable-next-line @typescript-eslint/no-var-requires
const mobile = require('../mobile/teamLogos.cjs')

const idx = index as unknown as LogoIndex

describe('team logos on the website', () => {
  it('picks the same file as the mobile app for every name in the bundle', () => {
    let checked = 0
    for (const [league, names] of Object.entries(idx.aliases)) {
      for (const name of Object.keys(names)) {
        const app = mobile.resolveTeamLogo(league, { abbrev: name })
        expect([league, name, resolveTeamLogo(idx, league, name)]).toEqual([league, name, app?.asset ?? null])
        checked++
      }
    }
    expect(checked).toBeGreaterThan(2000)
  })

  it('finds teams by the scoreboard abbreviation and by full name', () => {
    expect(resolveTeamLogo(idx, 'nfl', 'LAR')).toBe('nfl/14')
    expect(resolveTeamLogo(idx, 'nfl', { abbrev: 'SEA', name: 'Seattle Seahawks' })).toBe('nfl/26')
    expect(resolveTeamLogo(idx, 'nba', 'GS')).toBeTruthy()
    expect(resolveTeamLogo(idx, 'nhl', 'WSH')).toBeTruthy()
    expect(resolveTeamLogo(idx, 'cricket', 'IND')).toBeNull()
  })
})
