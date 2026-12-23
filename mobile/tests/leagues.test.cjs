const test = require('node:test');
const assert = require('node:assert/strict');
const { LEAGUES, standingsPath, standingsGroups, standingsValue, leadersPath, formatValue, seasonLabel } = require('../leagues.cjs');
const { screenFor } = require('../nativeRoutes.cjs');

test('every league in the list opens an app screen', () => {
  assert.deepEqual(screenFor('/leagues'), { type: 'Leagues' });
  for (const league of LEAGUES) {
    const screen = screenFor(league.path || '/leagues/' + league.id);
    assert.ok(screen, league.id);
    assert.notEqual(screen.type, 'Leagues', league.id);
  }
  assert.deepEqual(screenFor('/leagues/nba'), { type: 'League', league: 'nba' });
  assert.equal(screenFor('/leagues/pwhl').type, 'PWHL');
  assert.equal(screenFor('/leagues/unknown'), null);
});

test('MLS asks for the calendar year, other leagues take the API default', () => {
  const now = new Date(2026, 11, 22);
  assert.equal(standingsPath('mls', null, now), 'mls/standings?season=2026');
  assert.equal(standingsPath('mls', 2025, now), 'mls/standings?season=2025');
  assert.equal(standingsPath('nba', null, now), 'nba/standings');
});

test('standings read team lists and conference groups', () => {
  assert.deepEqual(standingsGroups({ teams: [{ name: 'A' }, { name: 'B' }] })[0].rows.map(r => r.rank), [1, 2]);
  assert.equal(standingsGroups({ groups: [{ group: 'East', rows: [{ rank: 4 }] }, { group: 'West', rows: [] }] }).length, 1);
  assert.deepEqual(standingsGroups(undefined), []);
  assert.equal(standingsValue({ win_pct: 0.8065 }, 'win_pct'), '.806');
  assert.equal(standingsValue({ wins: 0 }, 'wins'), '0');
  assert.equal(standingsValue({}, 'draws'), '–');
});

test('leaders build a query and format each stat', () => {
  assert.equal(leadersPath('nba'), 'nba/leaders');
  assert.equal(leadersPath('nba', { category: 'playmaking', stat: 'ast' }), 'nba/leaders?category=playmaking&stat=ast');
  assert.equal(formatValue(0.341, 'decimal_3'), '.341');
  assert.equal(formatValue(33.5, 'decimal_1'), '33.5');
  assert.equal(formatValue(null, 'integer'), '–');
  assert.equal(seasonLabel('nba', 2027), '2026-27');
  assert.equal(seasonLabel('nfl', 2026), '2026');
});
