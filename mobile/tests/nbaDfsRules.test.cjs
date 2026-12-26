const test = require('node:test');
const assert = require('node:assert/strict');
const R = require('../nbaDfsRules.cjs');

const future = '2099-01-01T00:00:00Z', past = '2000-01-01T00:00:00Z';
const P = (id, positions, salary, game = 'g1', extra = {}) => ({ id, name: `P${id}`, team: 'T', opponent: 'O', home: true,
  positions, position_label: positions.join('/'), salary, game_id: game, start_at: future, injury: null, ...extra });
function pool(players) { return R.normalizePool({ slate: { salary_cap: 50000, state: 'open', games: [] }, players }); }

test('slots fill the most specific open slot first, as DraftKings does', () => {
  const pg1 = P(1, ['PG'], 5000), pg2 = P(2, ['PG'], 5000), pg3 = P(3, ['PG'], 5000), pg4 = P(4, ['PG'], 5000), pl = pool([pg1, pg2, pg3, pg4]);
  let picks = {};
  for (const p of [pg1, pg2, pg3]) picks = R.addPlayer(picks, p, pl).picks;
  assert.deepEqual(picks, { PG: 1, G: 2, UTIL: 3 });
  assert.equal(R.addPlayer(picks, pg4, pl).error, 'No open slot for a PG.');
  const swing = P(5, ['SG', 'SF'], 4000);
  assert.equal(R.autoSlot({}, swing), 'SG');
  assert.equal(R.autoSlot({ SG: 9, SF: 8 }, swing), 'G');
});

test('salary math: remaining, average per open slot, and the cap', () => {
  const a = P(1, ['C'], 11000), b = P(2, ['PF'], 11000), c = P(3, ['SF'], 11000), d = P(4, ['SG'], 11000), e = P(5, ['PG'], 7000);
  const pl = pool([a, b, c, d, e]);
  const picks = { C: 1, PF: 2, SF: 3, SG: 4 };
  assert.equal(R.remaining(picks, pl), 6000);
  assert.equal(R.avgRemaining(picks, pl), 1500);
  assert.equal(R.addBlock(picks, e, pl), 'Over the cap by $1,000.');
});

test('Out and started players cannot be added', () => {
  const out = P(1, ['PG'], 3000, 'g1', { injury: { status: 'Out', letter: 'O' } });
  const started = P(2, ['PG'], 3000, 'g1', { start_at: past });
  const q = P(3, ['PG'], 3000, 'g1', { injury: { status: 'Questionable', letter: 'Q' } });
  const pl = pool([out, started, q]);
  assert.match(R.addBlock({}, out, pl), /Out/);
  assert.equal(R.addBlock({}, started, pl), 'His game has started.');
  assert.equal(R.addBlock({}, q, pl), null);
});

test('late swap keeps locked slots and frees the rest', () => {
  const locked = P(1, ['PG'], 3000, 'g1', { start_at: past }), later = P(2, ['SG'], 3000, 'g2'), other = P(3, ['SG'], 3000, 'g2');
  const pl = pool([locked, later, other]);
  const original = { PG: 1, SG: 2 };
  assert.equal(R.removePlayer(original, 'PG', pl, { original }).error, 'PG is locked.');
  const freed = R.removePlayer(original, 'SG', pl, { original });
  assert.equal(freed.error, null);
  assert.deepEqual(R.addPlayer(freed.picks, other, pl, { original }).picks, { PG: 1, SG: 3 });
});

test('a full lineup needs every slot, the cap and two games', () => {
  const players = ['PG', 'SG', 'SF', 'PF', 'C', 'PG', 'SF', 'C'].map((pos, i) => P(i + 1, [pos], 6000, 'g1'));
  const pl = pool(players);
  let picks = {};
  for (const p of players) picks = R.addPlayer(picks, p, pl).picks;
  assert.deepEqual(Object.keys(picks).sort(), [...R.SLOTS].sort());
  assert.equal(R.lineupProblem(picks, pl), 'Use players from at least two games.');
  pl.byId.get(8).game_id = 'g2';
  assert.equal(R.lineupProblem(picks, pl), null);
  assert.equal(R.lineupProblem({ PG: 1 }, pl), 'Fill SG, SF, PF, C, G, F, UTIL.');
});

test('paths, labels and the stored draft', () => {
  assert.equal(R.poolPath('2026-12-24'), '/nba/dfs/slates/2026-12-24/pool');
  assert.throws(() => R.entryPath('../x'));
  assert.equal(R.fpts(293.75), '293.75');
  assert.equal(R.fpts(65.5), '65.5');
  assert.equal(R.fpts(30), '30');
  assert.equal(R.money(50000), '$50,000');
  assert.equal(R.statLine({ PTS: 24, '3PM': 3, REB: 4, AST: 11, STL: 2, BLK: 1, TO: 2 }), '24 PTS, 3 3PM, 4 REB, 11 AST, 2 STL, 1 BLK, 2 TO');
  assert.equal(R.ordinal(1), '1st');
  assert.equal(R.ordinal(12), '12th');
  assert.equal(R.ordinal(22), '22nd');
  const pl = pool([P(1, ['PG'], 3000), P(2, ['C'], 3000)]);
  assert.deepEqual(R.cleanDraft({ PG: 1, SG: 2, C: 2, G: 1 }, pl), { PG: 1, C: 2 });
  assert.deepEqual(R.route('draft', { day: '2026-12-24' }), { day: '2026-12-24', type: R.ROUTE, stage: 'draft' });
});

test('today is the Eastern day, so the slate posted the night before is not labelled Today', () => {
  assert.equal(R.etDay('2026-12-25T00:45:39Z'), '2026-12-24');
  assert.equal(R.dayLabel('2026-12-25', R.etDay('2026-12-25T00:45:39Z')), 'Fri, Dec 25');
  assert.equal(R.dayLabel('2026-12-25', R.etDay('2026-12-25T14:00:00Z')), 'Today · Fri, Dec 25');
});

test('My Contests opens on the first tab with a contest, live first', () => {
  assert.equal(R.contestTab({ upcoming: [1], live: [], completed: [1] }), 'Upcoming');
  assert.equal(R.contestTab({ upcoming: [1], live: [1], completed: [] }), 'Live');
  assert.equal(R.contestTab({ upcoming: [], live: [], completed: [1] }), 'Completed');
  assert.equal(R.contestTab(null), 'Live');
});

test('the lobby names an Out player you drafted and says if a swap is still possible', () => {
  const p = { name: 'Rui Hachimura', start_at: '2026-12-26T22:00:00Z' };
  assert.equal(R.outWarning({ ...p, locked: false }), 'Rui Hachimura is Out. Swap before 5:00 PM ET.');
  assert.equal(R.outWarning({ ...p, locked: true }), 'Rui Hachimura is Out. Too late to swap.');
});

test('the screens show only in a development build that opts in', () => {
  assert.equal(R.previewEnabled(false, undefined), false);
  assert.equal(R.previewEnabled(true, undefined), false);
  assert.equal(R.previewEnabled(true, '1'), true);
  assert.equal(R.previewEnabled(false, '1'), false);
  assert.equal(R.previewEnabled(false, 'false'), false);
});
