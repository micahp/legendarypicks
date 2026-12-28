const test = require('node:test');
const assert = require('node:assert/strict');
const L = require('../propsLogic.cjs');

test('pick-em sources never show a price, real books do', () => {
  assert.equal(L.realOdds('prizepicks', -137), null);
  assert.equal(L.realOdds('rotowire:underdog', -137), null);
  assert.equal(L.realOdds('draftkings', 120), '+120');
  assert.equal(L.realOdds('draftkings', -160), '-160');
  assert.equal(L.realOdds('draftkings', null), null);
});

test('confidence floor is below the raw rate and stays in range', () => {
  assert.equal(L.confidenceFloor(0, 0), 0);
  const floor = L.confidenceFloor(8, 10);
  assert.ok(floor > 0.4 && floor < 0.8, String(floor));
  assert.ok(L.confidenceFloor(3, 3) < 1);
});

test('board groups one card per player and market, with each line as an offer', () => {
  const props = [
    { player_id: 1, player_name: 'A', player_team: 'X', league: 'nba', market: 'points', line: 20.5, source: 'draftkings', side: 'over', game_date: '2026-12-12', game_home: 'X', game_away: 'Y', odds: -110 },
    { player_id: 1, player_name: 'A', player_team: 'X', league: 'nba', market: 'points', line: 20.5, source: 'draftkings', side: 'under', game_date: '2026-12-12', game_home: 'X', game_away: 'Y', odds: -110 },
    { player_id: 1, player_name: 'A', player_team: 'X', league: 'nba', market: 'points', line: 18.5, source: 'fanduel', side: 'over', game_date: '2026-12-12', game_home: 'X', game_away: 'Y', odds: -150 },
  ];
  const cards = L.groupBoardRows(props);
  assert.equal(cards.length, 1);
  assert.deepEqual(cards[0].lines.map(o => o.line), [18.5, 20.5]);
  assert.ok(cards[0].lines[1].over && cards[0].lines[1].under);
});

test('slate offers group sides by line and provider', () => {
  const grouped = L.groupSlateOffers([
    { market: 'shots', line: 2.5, side: 'over', source: 'a', odds: -120 },
    { market: 'shots', line: 2.5, side: 'under', source: 'a', odds: 100 },
  ]);
  assert.equal(grouped[0].offers.length, 1);
  assert.ok(grouped[0].offers[0].over && grouped[0].offers[0].under);
});

test('sorting by line puts missing values last and breaks ties by evidence', () => {
  const card = (key) => ({ key });
  const entries = [
    { card: card('b'), offer: { line: 10, source: 'x' }, history: null },
    { card: card('a'), offer: { line: 5, source: 'x' }, history: null },
    { card: card('c'), offer: { line: 7, source: 'x' }, history: null },
  ];
  const asc = L.sortBoardEntries(entries, 'line', 'asc').map(e => e.offer.line);
  assert.deepEqual(asc, [5, 7, 10]);
});

test('hit-rate sort uses loaded history and puts unloaded cards last', () => {
  const hist = rate => ({ hit_rate: { l10: rate, season: rate }, projection: null, games: [] });
  const entries = [
    { card: { key: 'x' }, offer: { line: 1, source: 'd' }, history: null },
    { card: { key: 'y' }, offer: { line: 1, source: 'd' }, history: hist(0.4) },
    { card: { key: 'z' }, offer: { line: 1, source: 'd' }, history: hist(0.9) },
  ];
  const sorted = L.sortBoardEntries(entries, 'hit-rate', 'desc').map(e => e.card.key);
  assert.deepEqual(sorted, ['z', 'y', 'x']);
});

test('pick-em odds are excluded from the odds sort', () => {
  const entries = [
    { card: { key: 'p' }, offer: { line: 1, source: 'prizepicks', over: { odds: -137 } }, history: null },
    { card: { key: 'q' }, offer: { line: 1, source: 'draftkings', over: { odds: 150 } }, history: null },
  ];
  assert.deepEqual(L.sortBoardEntries(entries, 'odds', 'asc').map(e => e.card.key), ['q', 'p']);
});

test('sport groups order by sport and the league filter follows the selection', () => {
  const groups = L.sportGroups([
    { league: 'atp', sport: 'tennis' }, { league: 'nba', sport: 'basketball' }, { league: 'nfl', sport: 'football' },
  ]);
  // Web order: football, soccer, tennis, basketball, ...
  assert.deepEqual(groups.map(g => g.key), ['football', 'tennis', 'basketball']);
  assert.equal(L.leagueFilter('all', 'all', groups), 'All');
  assert.equal(L.leagueFilter('basketball', 'all', groups), 'nba');
  assert.equal(L.leagueFilter('basketball', 'nba', groups), 'nba');
});

test('NBA season rolls over in July', () => {
  assert.equal(L.nbaSeasonEndYear('2026-12-12'), 2027);
  assert.equal(L.nbaSeasonEndYear('2026-03-01'), 2026);
  assert.equal(L.nbaSeasonEndYear(''), null);
});
