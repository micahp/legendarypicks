const test = require('node:test');
const assert = require('node:assert/strict');
const { competitions, livePicks, ordinal } = require('../competitions.cjs');
const { homeLead } = require('../homeLead.cjs');
const R = require('../pickRecord.cjs');

const NOW = Date.UTC(2026, 11, 25, 15, 0);
const HOUR = 3600 * 1000;
const iso = t => new Date(t).toISOString();

const lobby = { slates: [
  { day: '2026-12-25', state: 'open', first_lock: iso(NOW + 2 * HOUR), entries: 4, entry_id: null, salary_cap: 50000, games: [{}, {}, {}, {}, {}] },
  { day: '2026-12-24', state: 'final', first_lock: iso(NOW - 20 * HOUR), entries: 3, entry_id: 'e1', games: [{}, {}] },
] };
const contests = { upcoming: [], live: [], completed: [{ day: '2026-12-24', rank: 2, points: 241.5 }] };
const slates = [{ league: 'nba', label: 'NBA', matches: [
  { matchKey: 'nba:1', startTime: NOW + 2 * HOUR }, { matchKey: 'nba:2', startTime: NOW + 4 * HOUR },
] }];

test('competitions list open contests first with rules, lock and status', () => {
  const picks = R.mergePicks({ sports: { picks: [{ matchKey: 'nba:1', league: 'nba', side: 'A', teamA: 'A', teamB: 'B', lockAt: NOW + 2 * HOUR }] } });
  const items = competitions({ lobby, contests, slates, picks, now: NOW });
  assert.deepEqual(items.map(i => [i.id, i.status]), [['dfs:2026-12-25', 'open'], ['picks:nba', 'entered'], ['dfs:2026-12-24', 'final']]);
  assert.match(items[0].rules, /5 games · 8 players · \$50,000 cap/);
  assert.match(items[0].statusLabel, /^Open · Locks at /);
  assert.match(items[1].statusLabel, /^1 of 2 picked/);
  assert.equal(items[2].statusLabel, 'Final · 2nd of 3 · 241.5 pts');
  assert.equal(ordinal(11), '11th');
});

test('home lead: live beats results beats the next lock, and nothing to say is null', () => {
  const live = R.mergePicks({ sports: { picks: [
    { matchKey: 'nba:1', league: 'nba', side: 'A', teamA: 'Spurs', teamB: 'Knicks', lockAt: NOW - HOUR, gameState: 'in', scoreA: 30, scoreB: 20 },
    { matchKey: 'nba:2', league: 'nba', side: 'A', teamA: 'Heat', teamB: 'Celtics', lockAt: NOW - HOUR, gameState: 'in', scoreA: 10, scoreB: 20 },
  ] } });
  assert.equal(livePicks(live, NOW).ahead.length, 1);
  assert.equal(homeLead({ picks: live, record: R.EMPTY, items: [], now: NOW }).title, '1 of 2 live picks are ahead');
  const results = R.mergePicks({ sports: { picks: [
    { matchKey: 'nba:3', league: 'nba', side: 'A', teamA: 'A', teamB: 'B', lockAt: NOW - 9 * HOUR, gameState: 'post', scoreA: 1, scoreB: 0, settledAt: NOW - HOUR, result: 'win' },
  ] } });
  const lead = homeLead({ picks: results, record: R.overallRecord(results), items: [], now: NOW });
  assert.equal(lead.title, 'You went 1-0 on your last picks');
  const items = competitions({ lobby, contests: {}, slates: [], picks: [], now: NOW });
  assert.equal(homeLead({ picks: [], record: R.EMPTY, items, now: NOW }).title, 'NBA Daily Fantasy · Today');
  assert.equal(homeLead({ picks: [], record: R.EMPTY, items: [], now: NOW }), null);
});

test('one live pick leads Home with the score and the standing', () => {
  const now = Date.parse('2026-12-25T00:40:00Z');
  const picks = [{ key: 'ncaaf:1', league: 'ncaaf', side: 'B', teamA: 'San Diego State Aztecs', teamB: 'UNLV Rebels',
    gameState: 'in', scoreA: 7, scoreB: 14, status: '0:35 - 1st', result: null, startTime: now - 1800000 }];
  const lead = homeLead({ picks, record: { wins: 0, losses: 0, voids: 0 }, items: [], now });
  assert.equal(lead.title, 'Rebels lead 14-7');
  assert.equal(lead.detail, "You're ahead · 0:35 - 1st");
});
