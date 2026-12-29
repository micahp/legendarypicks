const test = require('node:test');
const assert = require('node:assert/strict');
const { fromEdition, fromNbaDfs, sides } = require('../HomeEdition/scoreStrip.cjs');

test('fantasy games: Eastern start time before tip, live clock, then Final with the winner bold', () => {
  const pre = fromNbaDfs({ id: '0022600458', start_at: '2026-12-29T00:30:00Z', away_team: 'NO', home_team: 'TOR', state: 'scheduled', away_score: null, home_score: null });
  assert.equal(pre.label, '7:30 PM ET');
  assert.equal(pre.phase, 'pre');
  assert.equal(sides(pre).show, false);

  const live = fromNbaDfs({ id: '1', start_at: '2026-12-29T00:30:00Z', away_team: 'POR', home_team: 'WSH', state: 'live', status: '8:10 - 1st Quarter', away_score: 6, home_score: 11 });
  assert.deepEqual([live.phase, live.label, live.away.score, live.home.score], ['in', '8:10 - 1st Quarter', 6, 11]);
  assert.deepEqual(sides(live), { show: true, awayWon: false, homeWon: false });

  const fin = fromNbaDfs({ id: '2', start_at: '2026-12-27T00:30:00Z', away_team: 'CHA', home_team: 'ATL', state: 'final', away_score: 118, home_score: 109 });
  assert.equal(fin.label, 'Final');
  assert.deepEqual(sides(fin), { show: true, awayWon: true, homeWon: false });
});

test('homepage edition rows read like the website strip (Central time, ESPN status)', () => {
  const pre = fromEdition({ league: 'nba', game_id: 9, state: 'pre', start_time: '2026-12-28T22:00:00Z', away: { abbrev: 'IND', score: null }, home: { abbrev: 'UTAH', score: null } });
  assert.equal(pre.label, '4:00 PM');
  const half = fromEdition({ league: 'nba', game_id: 8, state: 'in', status_detail: 'Halftime', away: { abbrev: 'CHA', score: 62 }, home: { abbrev: 'ATL', score: 66 } });
  assert.deepEqual([half.label, half.home.score], ['Halftime', 66]);
  const ot = fromEdition({ league: 'nhl', game_id: 7, state: 'post', status_detail: 'Final/OT', away: { abbrev: 'VGK', score: 3 }, home: { abbrev: 'MIN', score: 2 } });
  assert.equal(ot.label, 'Final/OT');
  assert.equal(sides(ot).awayWon, true);
});

test('a postponed fantasy game says so instead of a time', () => {
  const pp = fromNbaDfs({ id: '3', start_at: '2026-12-29T00:30:00Z', away_team: 'NO', home_team: 'TOR', state: 'postponed', away_score: null, home_score: null });
  assert.equal(pp.label, 'Postponed');
  assert.equal(sides(pp).show, true);
});
