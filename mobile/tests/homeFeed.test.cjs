const { test } = require('node:test');
const assert = require('node:assert/strict');
const { preferences } = require('../directory.cjs');
const h = require('../homeFeed.cjs');

// Rows shaped like GET /api/home/edition and /api/home/live on 2026-12-30 (real games on that slate).
const NOW = Date.parse('2026-12-31T03:30:00Z');
const team = (abbrev, name, score = null) => ({ abbrev, name, nickname: name.split(' ').pop(), score });
const game = (league, id, state, away, home, extra = {}) => ({ league, game_id: id, state, status: '', status_detail: '',
  start_time: '2026-12-31T01:00:00Z', away, home, link: `/game/${league}/${id}`, flag: null, ...extra });

const HOU_GS = game('nba', '401910230', 'in', team('HOU', 'Houston Rockets', 88), team('GS', 'Golden State Warriors', 90), { start_time: '2026-12-31T03:00:00Z', status_detail: '3rd 2:14' });
const BOS_CHI = game('nba', '401910226', 'in', team('BOS', 'Boston Celtics', 98), team('CHI', 'Chicago Bulls', 70), { status_detail: '4th 1:06' });
const MIA_UTAH = game('ncaaf', '401874500', 'in', team('MIA', 'Miami Hurricanes', 21), team('UTAH', 'Utah Utes', 17), { status_detail: '3rd 0:38' });
const NO_DET = game('nba', '401910222', 'post', team('NO', 'New Orleans Pelicans', 106), team('DET', 'Detroit Pistons', 112), { status_detail: 'Final' });
const PHI_PHX = game('nba', '401910223', 'pre', team('PHI', 'Philadelphia 76ers'), team('PHX', 'Phoenix Suns'), { start_time: '2026-12-31T04:00:00Z' });
const TOR_LA = game('nhl', '401802010', 'pre', team('TOR', 'Toronto Maple Leafs'), team('LA', 'Los Angeles Kings'), { start_time: '2026-12-31T05:00:00Z' });
const OFF = game('nhl', '401802011', 'pre', team('SEA', 'Seattle Kraken'), team('VAN', 'Vancouver Canucks'), { flag: 'postponed' });
const NO_SCORE = game('nhl', '401802012', 'post', team('EDM', 'Edmonton Oilers'), team('BOS', 'Boston Bruins'));

const fan = () => ({ ...preferences({ inputs: [{ kind: 'school', id: 's1', schoolId: '228778', name: 'University of Texas at Austin' }], sports: ['Football', 'Basketball'] }), homeState: 'TX', hometown: 'Houston' });

test('the strip shows only live games, the fan\'s picked game first, then local teams, then close games', () => {
  const places = h.areas(fan());
  const teams = new Set(places.flatMap(a => a.teams));
  const strip = h.stripGames([NO_DET, PHI_PHX, BOS_CHI, MIA_UTAH, HOU_GS, OFF], { pickKeys: new Set(['ncaaf:401874500']), teams });
  assert.deepEqual(strip.map(g => g.home.abbrev), ['UTAH', 'GS', 'CHI']);
  assert.deepEqual(h.stripGames([NO_DET, PHI_PHX]), [], 'nothing live: no strip, so Featured Props leads');
});

test('places become filters only when they have teams, and two Texases are told apart', () => {
  assert.deepEqual(h.areas(fan()).map(a => a.label), ['Houston', 'Texas', 'Longhorns']);
  assert.deepEqual(h.areas({ ...fan(), homeState: '', hometown: '', inputs: [] }), []);
});

test('games split into Upcoming by start and Completed by finish; called-off and unscored finals stay out', () => {
  const edition = { scoreboard: [TOR_LA, PHI_PHX, NO_DET, OFF, NO_SCORE, HOU_GS], lead: null, discoveries: [], free_research: [],
    stories: [{ id: 'p', league: 'nba', game_id: '401910223', kind: 'preview', title: 'Philadelphia 76ers vs. Phoenix Suns: What to watch' },
      { id: 'r', league: 'nba', game_id: '401910222', kind: 'recap', title: 'Pistons beat Pelicans', story_time: '2026-12-31T03:10:00Z' },
      { id: 'x', league: 'nfl', game_id: '999', kind: 'preview', title: 'An NFL preview with no game on this slate' }] };
  const feed = h.games(edition, []);
  assert.deepEqual(feed.upcoming.map(i => i.game.home.abbrev), ['PHX', 'LA']);
  assert.equal(feed.upcoming[0].preview.id, 'p');
  assert.deepEqual(feed.completed.map(i => i.recap?.id), ['r']);
  assert.deepEqual(feed.live.map(i => i.key), ['nba:401910230']);
  assert.deepEqual(feed.unmatched.map(s => s.id), ['x']);
});

test('a result leads with the game compilation, then the decisive play; a live moment never uses a compilation', () => {
  const clip = (id, kind, extra = {}) => ({ league: 'nba', game_id: '401910222', clip_id: id, provider: 'espn', kind, play_id: null,
    headline: id, source_url: `https://www.espn.com/video/clip/_/id/${id}`, playback: { kind: 'link' }, published_at: '2026-12-31T03:00:00Z', ...extra });
  const reel = clip('1', 'compilation', { duration: 92 });
  const late = clip('2', 'play', { play_score: { period: 4, clock: '1:42', away: 104, home: 106, before: { away: 104, home: 104 } }, published_at: '2026-12-31T02:50:00Z' });
  const early = clip('3', 'play', { published_at: '2026-12-31T02:55:00Z' });
  assert.deepEqual(h.orderResultClips([early, late, reel]).map(c => c.clip_id), ['1', '2', '3']);
  assert.deepEqual(h.orderLiveClips([reel, early, late]).map(c => c.clip_id), ['2', '3']);
  assert.equal(h.duration(92), '1:32');
  assert.equal(h.linkable({ source_url: 'http://espn.com/x' }), false);
});

test('For You: live moments for a picked game, a stored play or a close local game; filters before the limit', () => {
  const places = h.areas(fan());
  const feed = h.games({ scoreboard: [HOU_GS, BOS_CHI, MIA_UTAH], stories: [] }, []);
  const picks = [{ key: 'nba:401910226', league: 'nba', side: 'B', teamA: 'Boston Celtics', teamB: 'Chicago Bulls', result: null }];
  const all = h.forYou({ feed, picks, places, now: NOW });
  // Celtics-Bulls: the fan's pick (a 28-point game, not close). Rockets-Warriors: close and local.
  // Miami-Utah: neither picked, nor local, nor with a play.
  assert.deepEqual(all.groups.flat().map(i => i.key), ['live:nba:401910226', 'live:nba:401910230']);
  assert.deepEqual(all.groups[0][0].pick, { name: 'Chicago Bulls', standing: 'trailing', matchKey: 'nba:401910226' });
  assert.deepEqual(all.filters, ['All', 'town', 'state:TX', 'school:s1']);
  const school = h.forYou({ feed, picks, places, filter: 'school:s1', now: NOW });
  assert.ok(school.groups.flat().some(i => h.alumniLine(i.game, places) === 'Kevin Durant played at Texas'));
  const houston = h.forYou({ feed, picks, places, filter: 'town', now: NOW });
  assert.deepEqual(houston.groups.flat().map(i => i.key), ['live:nba:401910230']);
  assert.equal(h.forYou({ feed, picks, places, filter: 'nope', now: NOW }).filter, 'All');
});

test('For You names an alumni connection from the directory, never a guess', () => {
  const ATL = game('nfl', '401772900', 'in', team('ATL', 'Atlanta Falcons', 17), team('NO', 'New Orleans Saints', 17));
  assert.equal(h.alumniLine(ATL, h.areas(fan())), 'Bijan Robinson played at Texas');
  assert.equal(h.alumniLine(MIA_UTAH, h.areas(fan())), null, 'no directory athlete: no line');
});

test('an earned card shows in For You unless its game is in Completed Games', () => {
  const card = { code: 'c1', kind: 'called_it', status: 'active', league: 'nba', gameId: '401910222', createdAt: NOW - 3600e3, teamName: 'Detroit Pistons' };
  const withFinal = h.games({ scoreboard: [NO_DET], stories: [] }, []);
  assert.equal(h.forYou({ feed: withFinal, cards: [card], now: NOW }).groups.length, 0);
  const without = h.games({ scoreboard: [], stories: [] }, []);
  assert.equal(h.forYou({ feed: without, cards: [card], now: NOW }).groups[0][0].kind, 'earned');
  assert.equal(h.forYou({ feed: without, cards: [{ ...card, createdAt: NOW - 4 * 86400e3 }], now: NOW }).groups.length, 0);
});

test('the crowd line counts other fans\' picks for this game and never invents one', () => {
  const pick = { side: 'B', teamA: 'New Orleans Pelicans', teamB: 'Detroit Pistons', result: 'win' };
  assert.equal(h.crowdLine(pick, { countA: 18, countB: 23, countDraw: 0, total: 41 }, NO_DET), 'You took the Detroit Pistons. 22 of 40 other fans did too.');
  assert.equal(h.crowdLine(pick, { countA: 0, countB: 1, countDraw: 0, total: 1 }, NO_DET), 'You were the only fan to pick this game.');
  assert.equal(h.crowdLine(pick, { total: 0 }, NO_DET), null);
  assert.equal(h.crowdLine(pick, null, NO_DET), null);
  assert.equal(h.pickResult(pick), 'Won');
});

test('Top Stories keeps the fan\'s leagues and the last two days; Around the Leagues skips what Top Stories shows', () => {
  const s = (id, league, hours, extra = {}) => ({ id, league, headline: `Story ${id}`, url: `https://example.org/${id}`, source: 'ESPN',
    published: new Date(NOW - hours * 3600e3).toISOString(), source_count: 1, sources: [{ source: 'ESPN', url: `https://example.org/${id}` }], ...extra });
  const editorial = { featured: [s(1, 'nba', 2), s(2, 'mls', 1), s(3, 'nfl', 60)],
    latest: [s(4, 'nba', 1, { url: 'https://other.org/4', sources: [{ url: 'https://example.org/1' }] }), s(5, 'ufc', 3), s(6, 'esports', 1)] };
  const top = h.topStories(editorial, { leagues: h.newsLeagues(fan()), now: NOW });
  assert.deepEqual(top.map(x => x.id), [1]);
  const around = h.aroundTheLeagues(editorial, [{ league: 'nba', headline: 'Trade', url: 'https://example.org/1', source: 'espn-nba', published: editorial.featured[0].published }], top, { now: NOW });
  assert.deepEqual(around.map(a => a.key), ['story:5']);
  assert.deepEqual(h.topStories({ featured: [] }, { now: NOW }), []);
});

test('official NBA game reel precedes external links and late turnovers matter', () => {
  const link = { ...HOU_GS, provider: 'espn', clip_id: '1', kind: 'compilation', playback: { kind: 'link' } };
  const reel = { ...link, provider: 'youtube', clip_id: 'abcdefghijk', playback: { kind: 'youtube', id: 'abcdefghijk' } };
  assert.equal(h.orderResultClips([link, reel])[0], reel);
  const play = { period: 4, before: { home: 21, away: 17 }, home: 21, away: 17, turnover: true };
  assert.equal(h.bigPlay('nfl', play), true);
  assert.equal(h.bigPlay('nfl', { ...play, before: null }), false);
});

test('Alief keeps its label while selecting the Houston market', () => {
  const town = h.areas({ ...fan(), hometown: 'Alief' })[0];
  assert.equal(town.label, 'Alief');
  assert.ok(town.teams.includes('Houston Rockets'));
  assert.ok(!town.teams.includes('Dallas Mavericks'));
});

test('picks graded in the last two days keep Home re-reading results', () => {
  const { recentlySettled, RECHECK_MS } = require('../homeFeed.cjs');
  const now = Date.parse('2026-12-30T18:00:00Z');
  assert.equal(recentlySettled([{ settledAt: now - 3600e3 }], now), true);
  assert.equal(recentlySettled([{ settledAt: now - RECHECK_MS - 1 }], now), false);
  assert.equal(recentlySettled([{ settledAt: null }, { result: null }], now), false);
  assert.equal(recentlySettled(null, now), false);
});

test('every touchdown is a highlight, but only a game-changer outranks it', () => {
  const h = require('../homeFeed.cjs');
  // CLE at BAL, 2026-12-27: Q4 1:37 fumble-return touchdown, 13-20 to 19-20; the extra point is apart.
  const ward = { period: 4, clock: '1:37', away: 19, home: 20, before: { away: 13, home: 20 }, touchdown: true,
    conversion: { points: 1, team: 'away', away: 20, home: 20 } };
  const early = { period: 1, away: 0, home: 6, before: { away: 0, home: 0 }, touchdown: true };
  assert.equal(h.highlight('nfl', ward), true);
  assert.equal(h.bigPlay('nfl', ward), false);
  assert.equal(h.highlight('nfl', early), true);
  assert.equal(h.bigPlay('nfl', early), false);
  const clip = (id, s, at) => ({ league: 'nfl', game_id: '1', provider: 'nfl', clip_id: id, kind: 'play', play_score: s, occurred_at: at });
  const tie = clip('tie', { period: 4, away: 20, home: 20, before: { away: 17, home: 20 } }, '2026-12-28T01:00:00Z');
  const td = clip('td', early, '2026-12-28T02:00:00Z');
  const plain = clip('plain', { period: 2, away: 3, home: 0, before: { away: 0, home: 0 } }, '2026-12-28T03:00:00Z');
  assert.deepEqual(h.orderLiveClips([plain, td, tie]).map(c => c.clip_id), ['tie', 'td', 'plain']);
});

test('the app writes the play score like the website, the extra point apart', () => {
  const h = require('../homeFeed.cjs');
  const g = { league: 'nfl', away: { abbrev: 'CLE' }, home: { abbrev: 'BAL' } };
  const ward = { period: 4, clock: '1:37', away: 19, home: 20, before: { away: 13, home: 20 }, touchdown: true,
    conversion: { points: 1, team: 'away', away: 20, home: 20 } };
  assert.equal(h.playLine(g, ward), 'At the play: Q4 1:37 · CLE 19–20 BAL · extra point good, 20–20');
  assert.equal(h.playLine({ ...g, league: 'nhl' }, { period: 4, clock: '2:10', away: 3, home: 2, before: { away: 2, home: 2 } }),
    'At the play: OT 2:10 · CLE 3–2 BAL · Changed the game');
  assert.equal(h.playLine(g, null), null);
});
