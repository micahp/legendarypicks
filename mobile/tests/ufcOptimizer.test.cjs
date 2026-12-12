const test = require('node:test');
const assert = require('node:assert/strict');
const {
  parseDraftKingsMmaCsv, optimizeUfcLineups, lineupsToCsv, selectNextDraftKingsSlate,
} = require('../ufcOptimizer.cjs');

// 12 fighters in six two-man games. Salaries are 8000 each, so any six fit under the 50000 cap.
function slate() {
  return Array.from({ length: 12 }, (_, index) => {
    const id = String(index + 1);
    const pair = Math.floor(index / 2);
    return {
      id,
      name: `Fighter ${id}`,
      salary: 8000,
      fppg: 10 + index,
      target: 10 + index,
      gameInfo: `Game ${pair} vs Other ${pair}`,
      opponentId: String(index % 2 === 0 ? index + 2 : index),
    };
  });
}

test('CSV import reads DraftKings columns and pairs opponents by game info', () => {
  const csv = [
    'Position,Name + ID,Name,ID,Roster Position,Salary,Game Info,TeamAbbrev,AvgPointsPerGame',
    'F,"Ann Smith (111)",Ann Smith,111,F,9000,"Ann Smith vs. Bo Jones 10:00PM ET",,12.5',
    'F,"Bo Jones (222)",Bo Jones,222,F,8000,"Ann Smith vs. Bo Jones 10:00PM ET",,8.0',
    'F,"Cy Lee (333)",Cy Lee,333,F,7000,"Cy Lee vs. Di Ray 10:30PM ET",,6.5',
    'F,"Di Ray (444)",Di Ray,444,F,6500,"Cy Lee vs. Di Ray 10:30PM ET",,5.0',
    'F,"Ed Fox (555)",Ed Fox,555,F,5500,"Ed Fox vs. Flo Kim 11:00PM ET",,4.0',
    'F,"Flo Kim (666)",Flo Kim,666,F,5000,"Ed Fox vs. Flo Kim 11:00PM ET",,3.0',
  ].join('\n');
  const parsed = parseDraftKingsMmaCsv(csv);
  assert.equal(parsed.fighters.length, 6);
  assert.equal(parsed.fightCount, 3);
  assert.equal(parsed.unresolvedMatchups, 0);
  assert.equal(parsed.fighters[0].opponentId, '222');
  assert.equal(parsed.fighters[0].target, 12.5);
});

test('CSV import counts fighters that do not pair into a matchup', () => {
  const csv = [
    'Name,ID,Salary,Game Info,AvgPointsPerGame',
    'A,1,8000,"A vs B",5',
    'B,2,8000,"A vs B",5',
    'C,3,8000,"C vs D",5',
    'D,4,8000,"E vs F",5',
    'E,5,8000,"E vs F",5',
    'F,6,8000,"E vs F",5',
    'G,7,8000,"G vs H",5',
  ].join('\n');
  // Seven fighters, but C and D are in different games, so the parser counts unresolved bouts.
  const parsed = parseDraftKingsMmaCsv(csv);
  assert.ok(parsed.unresolvedMatchups > 0);
});

test('lineups respect the roster size, salary cap, and every lineup is distinct', () => {
  const result = optimizeUfcLineups(slate(), { count: 5 });
  assert.equal(result.error, null);
  assert.equal(result.lineups.length, 5);
  const signatures = new Set(result.lineups.map(lineup => lineup.signature));
  assert.equal(signatures.size, 5);
  for (const lineup of result.lineups) {
    assert.equal(lineup.fighters.length, 6);
    assert.ok(lineup.salary <= 50000);
  }
});

test('the best lineup is the top six targets when nothing is locked or excluded', () => {
  const result = optimizeUfcLineups(slate(), { count: 1 });
  // Targets are 10..21 for ids 1..12, so the top six are ids 7..12.
  assert.deepEqual(result.lineups[0].fighters.map(f => f.id).sort(), ['10', '11', '12', '7', '8', '9']);
});

test('a locked fighter is in every lineup and an excluded fighter is in none', () => {
  const result = optimizeUfcLineups(slate(), { count: 4, lockedIds: ['1'], excludedIds: ['12'], minUnique: 1 });
  assert.equal(result.error, null);
  for (const lineup of result.lineups) {
    const ids = lineup.fighters.map(f => f.id);
    assert.ok(ids.includes('1'));
    assert.ok(!ids.includes('12'));
  }
});

test('minimum unique fighters limits how much any two lineups can share', () => {
  const result = optimizeUfcLineups(slate(), { count: 3, minUnique: 3 });
  for (let i = 0; i < result.lineups.length; i += 1) {
    for (let j = i + 1; j < result.lineups.length; j += 1) {
      const a = new Set(result.lineups[i].fighters.map(f => f.id));
      const overlap = result.lineups[j].fighters.filter(f => a.has(f.id)).length;
      assert.ok(6 - overlap >= 3);
    }
  }
});

test('a fighter cannot be locked and excluded at once', () => {
  const result = optimizeUfcLineups(slate(), { count: 1, lockedIds: ['3'], excludedIds: ['3'] });
  assert.equal(result.lineups.length, 0);
  assert.match(result.error, /both locked and excluded/);
});

test('the next DraftKings pool skips pools whose lock time has passed', () => {
  const past = { slateDate: '2020-01-01', fighters: [] };
  const future = { slateDate: '2099-01-01', fighters: [] };
  assert.equal(selectNextDraftKingsSlate([past, future], Date.parse('2026-01-01T00:00:00Z')), future);
  assert.equal(selectNextDraftKingsSlate([past], Date.parse('2026-01-01T00:00:00Z')), null);
});

test('CSV export has one row per lineup with six fighter columns', () => {
  const result = optimizeUfcLineups(slate(), { count: 2 });
  const lines = lineupsToCsv(result.lineups).split('\n');
  assert.equal(lines.length, 3);
  assert.equal(lines[0], 'Lineup,F1,F2,F3,F4,F5,F6,Salary,Target');
});
