import { aroundTheLeagues, crowdLine, isClose, orderResultClips, pickResult, stripGames, topStories } from './homeOrder'
import type { Editorial } from './homeOrder'
import type { HomeClip, SlateGame } from './types'

// Rows shaped like GET /api/home/edition and /api/home/live on 2026-12-30 (real games on that slate).
const NOW = Date.parse('2026-12-31T03:30:00Z')
const team = (abbrev: string, name: string, score: number | null = null) => ({ abbrev, name, nickname: name.split(' ').pop()!, record: null, score })
const game = (league: string, id: string, state: string, away: ReturnType<typeof team>, home: ReturnType<typeof team>, extra: Partial<SlateGame> = {}): SlateGame =>
  ({ league, game_id: id, state, status: '', status_detail: '', start_time: '2026-12-31T01:00:00Z', away, home, link: `/game/${league}/${id}`, flag: null, ...extra })
const HOU_GS = game('nba', '401910230', 'in', team('HOU', 'Houston Rockets', 88), team('GS', 'Golden State Warriors', 90), { start_time: '2026-12-31T03:00:00Z' })
const BOS_CHI = game('nba', '401910226', 'in', team('BOS', 'Boston Celtics', 98), team('CHI', 'Chicago Bulls', 70))
const MIA_UTAH = game('ncaaf', '401874500', 'in', team('MIA', 'Miami Hurricanes', 21), team('UTAH', 'Utah Utes', 0), { start_time: '2026-12-31T00:30:00Z' })
const NO_DET = game('nba', '401910222', 'post', team('NO', 'New Orleans Pelicans', 106), team('DET', 'Detroit Pistons', 112))
const PHI_PHX = game('nba', '401910223', 'pre', team('PHI', 'Philadelphia 76ers'), team('PHX', 'Phoenix Suns'))
const OFF = game('nhl', '401802011', 'in', team('SEA', 'Seattle Kraken', 0), team('VAN', 'Vancouver Canucks', 0), { flag: 'postponed' })

describe('the live strip', () => {
  it('shows only live games: the fan\'s picks first, then close games, then by start', () => {
    expect(stripGames([NO_DET, PHI_PHX, BOS_CHI, MIA_UTAH, HOU_GS, OFF], new Set(['nba:401910226'])).map((g) => g.home.abbrev)).toEqual(['CHI', 'GS', 'UTAH'])
    expect(stripGames([NO_DET, PHI_PHX])).toEqual([])
    expect(isClose(HOU_GS)).toBe(true)
    expect(isClose(BOS_CHI)).toBe(false)
  })
})

describe('a result\'s video', () => {
  const clip = (id: string, kind: 'play' | 'compilation', extra: Partial<HomeClip> = {}): HomeClip => ({ league: 'nba', game_id: '401910222', clip_id: id,
    provider: 'espn', kind, play_id: null, headline: id, poster: null, duration: null, occurred_at: null, published_at: '2026-12-31T03:00:00Z',
    playback: { kind: 'link' }, source_url: `https://www.espn.com/video/clip/_/id/${id}`, play_score: null, ...extra })
  it('leads with the game compilation, then the late decisive play, then the rest newest first', () => {
    const reel = clip('1', 'compilation', { duration: 92 })
    const late = clip('2', 'play', { published_at: '2026-12-31T02:50:00Z', play_score: { period: 4, clock: '1:42', away: 104, home: 106, before: { away: 104, home: 104 } } })
    const early = clip('3', 'play', { published_at: '2026-12-31T02:55:00Z' })
    expect(orderResultClips([early, late, reel]).map((c) => c.clip_id)).toEqual(['1', '2', '3'])
    // Among equal plays, one the page can play comes before a link.
    const x = clip('4', 'play', { published_at: '2026-12-31T02:00:00Z', playback: { kind: 'x_post', id: '4', author: 'NBA' } })
    expect(orderResultClips([early, x], (c) => c.playback.kind !== 'link').map((c) => c.clip_id)).toEqual(['4', '3'])
  })
})

describe('the fan\'s pick on a final', () => {
  it('counts other fans\' winner picks for this game and never invents one', () => {
    const pick = { side: 'B', teamA: 'New Orleans Pelicans', teamB: 'Detroit Pistons', result: 'win' }
    expect(crowdLine(pick, { countA: 18, countB: 23, total: 41 }, NO_DET)).toBe('You took the Detroit Pistons. 22 of 40 other fans did too.')
    expect(crowdLine(pick, { countA: 0, countB: 1, total: 1 }, NO_DET)).toBe('You were the only fan to pick this game.')
    expect(crowdLine(pick, { countA: 0, countB: 0, total: 0 }, NO_DET)).toBeNull()
    expect(crowdLine(null, { countA: 1, countB: 1, total: 2 }, NO_DET)).toBeNull()
    expect(pickResult(pick)).toBe('Won')
    expect(pickResult({ side: 'A', result: null })).toBeNull()
  })
})

describe('Top Stories and Around the Leagues', () => {
  const s = (id: number, league: string, hours: number, extra = {}) => ({ id, league, headline: `Story ${id}`, url: `https://example.org/${id}`, source: 'ESPN',
    published: new Date(NOW - hours * 3600e3).toISOString(), source_count: 1, sources: [{ source: 'ESPN', url: `https://example.org/${id}` }], ...extra })
  const editorial: Editorial = { featured: [s(1, 'nba', 2), s(2, 'mls', 1), s(3, 'nfl', 60)],
    latest: [s(4, 'nba', 1, { url: 'https://other.org/4', sources: [{ source: 'AP', url: 'https://example.org/1' }] }), s(5, 'ufc', 3), s(6, 'esports', 1)] }
  it('keeps the reader\'s leagues and the last two days, with no fixed count', () => {
    expect(topStories(editorial, undefined, NOW).map((x) => x.id)).toEqual([1])
    expect(topStories({ featured: [], latest: [] }, undefined, NOW)).toEqual([])
    expect(topStories(null, undefined, NOW)).toEqual([])
  })
  it('leaves out of Around the Leagues anything Top Stories shows, by story or by an outlet\'s link to it', () => {
    const top = topStories(editorial, undefined, NOW)
    const around = aroundTheLeagues(editorial, [{ league: 'nba', headline: 'Trade', url: 'https://example.org/1', source: 'espn-nba', published: editorial.featured[0].published, layer: 'trade' }], top, NOW)
    expect(around.map((a) => a.key)).toEqual(['story:5'])
  })
})
