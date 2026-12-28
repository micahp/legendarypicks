const test = require('node:test');
const assert = require('node:assert/strict');
const {
  cardFights, heroFight, pickProgress, crowdShare, normalizeName, poolFighterFor, picksToPool,
  lineupFromPicks, lineupSummary, addableFighters, lineupStorageKey, readSavedLineup, bracketLine,
} = require('../forYou.cjs');

const NOW = Date.UTC(2026, 11, 12, 18);
const HOUR = 3600000;
const fight = (key, home, away, segment, lockAt, extra = {}) => ({
  fightKey: key, event: 'UFC 335', cardSegment: segment, state: 'pre', lockAt,
  home: { name: home, record: '' }, away: { name: away, record: '' }, ...extra,
});
const CARD = [
  fight('p1', 'Bo Nickal', 'Jacob Pyfer', 'Prelims', NOW + 2 * HOUR),
  fight('m3', 'Brandon Moreno', 'Kyler Johnson', 'Main Card', NOW + 4 * HOUR),
  fight('m2', 'Sergei Pavlovich', 'Alex Pereira', 'Main Card', NOW + 5 * HOUR),
  fight('m1', 'Charles Oliveira', 'Diego Lopes', 'Main Card', NOW + 6 * HOUR),
];
const pool = [
  { id: 'rw:1', name: 'Charles Oliveira', salary: 9400, target: 92.4, opponentId: 'rw:2' },
  { id: 'rw:2', name: 'Diego Lopes', salary: 8100, target: 70, opponentId: 'rw:1' },
  { id: 'rw:3', name: 'Alex Pereira', salary: 9600, target: 88.1, opponentId: 'rw:4' },
  { id: 'rw:4', name: 'Sergei Pavlovich', salary: 6600, target: 60, opponentId: 'rw:3' },
  { id: 'rw:5', name: 'Brandon Moreno', salary: 8700, target: 79.6, opponentId: 'rw:6' },
  { id: 'rw:6', name: 'Kyler Johnson', salary: 7500, target: null, opponentId: 'rw:5' },
  { id: 'rw:7', name: 'Bo Nickal', salary: 8300, target: 75, opponentId: 'rw:8' },
  { id: 'rw:8', name: 'Jacob Pyfer', salary: 7900, target: 70.2, opponentId: 'rw:7' },
];

test('the hero is the main event: the last open fight on the main card', () => {
  assert.equal(heroFight(CARD, NOW).fightKey, 'm1');
});

test('the hero skips locked fights and returns null with nothing open this week', () => {
  const locked = CARD.map(f => f.fightKey === 'm1' ? { ...f, lockAt: NOW - 1 } : f);
  assert.equal(heroFight(locked, NOW).fightKey, 'm2');
  assert.equal(heroFight(CARD.map(f => ({ ...f, lockAt: NOW + 9 * 86400000 })), NOW), null);
  assert.equal(heroFight([], NOW), null);
  assert.equal(heroFight(null, NOW), null);
});

test('the hero falls back to the last open fight when no segment says main', () => {
  const plain = CARD.map(f => ({ ...f, cardSegment: '' }));
  assert.equal(heroFight(plain, NOW).fightKey, 'm1');
});

test('only fights from the first event count toward the card', () => {
  const two = [...CARD, fight('x1', 'A B', 'C D', 'Main Card', NOW + 30 * HOUR, { event: 'UFC Fight Night' })];
  assert.equal(cardFights(two).length, 4);
  assert.deepEqual(pickProgress(two, [{ fightKey: 'm1' }, { fightKey: 'x1' }, { fightKey: 'old' }]), { picked: 1, total: 4 });
});

test('crowd share never invents a split', () => {
  assert.equal(crowdShare(null), null);
  assert.equal(crowdShare({ total: 0, shareHome: null }), null);
  assert.deepEqual(crowdShare({ total: 12, shareHome: 0.583 }), { home: 58, away: 42, total: 12 });
});

test('names compare without accents, punctuation or suffixes', () => {
  assert.equal(normalizeName('José Aldo Jr.'), 'jose aldo');
  assert.equal(normalizeName("Kai Kara-France"), 'kai kara france');
});

test('pool lookup uses the exact name, then a last name confirmed by the opponent', () => {
  assert.equal(poolFighterFor(pool, 'Charles Oliveira', 'Diego Lopes').id, 'rw:1');
  assert.equal(poolFighterFor(pool, 'Charles Do Bronx Oliveira', 'Diego Lopes').id, 'rw:1');
  assert.equal(poolFighterFor(pool, 'C. Oliveira', 'Someone Else'), null);
  assert.equal(poolFighterFor(pool, 'Nobody Here', 'Diego Lopes'), null);
});

test('picks map to the winner they chose, and a missing pool fighter stays visible as null', () => {
  const picks = [{ fightKey: 'm1', side: 'home' }, { fightKey: 'm2', side: 'away' }, { fightKey: 'gone', side: 'home' }];
  const short = pool.filter(f => f.id !== 'rw:3');
  const matches = picksToPool(CARD, picks, short);
  assert.deepEqual(matches.map(m => [m.name, m.fighter && m.fighter.id]), [['Charles Oliveira', 'rw:1'], ['Alex Pereira', null]]);
});

test('the starting lineup uses matched picks and respects the roster and the cap', () => {
  const matches = [
    { fighter: pool[0] }, { fighter: pool[2] }, { fighter: null }, { fighter: pool[0] }, { fighter: pool[4] },
  ];
  assert.deepEqual(lineupFromPicks(matches), ['rw:1', 'rw:3', 'rw:5']);
  assert.deepEqual(lineupFromPicks(matches, 19000), ['rw:1', 'rw:3']);
  assert.deepEqual(lineupFromPicks(matches, 18000), ['rw:1']);
  assert.deepEqual(lineupFromPicks(matches, 50000, 2), ['rw:1', 'rw:3']);
});

test('the summary adds salary and only totals a full lineup with every target', () => {
  const three = lineupSummary(['rw:1', 'rw:3', 'rw:5'], pool);
  assert.equal(three.salary, 27700);
  assert.equal(three.spotsLeft, 3);
  assert.equal(three.remaining, 22300);
  assert.equal(three.target, null);
  assert.equal(three.complete, false);
  const six = lineupSummary(['rw:1', 'rw:3', 'rw:5', 'rw:7', 'rw:8', 'rw:4'], pool);
  assert.equal(six.salary, 50500);
  assert.equal(six.overCap, true);
  assert.equal(six.complete, false);
  const withNull = lineupSummary(['rw:1', 'rw:2', 'rw:3', 'rw:4', 'rw:5', 'rw:6'], pool);
  assert.equal(withNull.target, null);
  const full = lineupSummary(['rw:1', 'rw:2', 'rw:4', 'rw:5', 'rw:7', 'rw:8'], pool);
  assert.equal(full.complete, true);
  assert.equal(Math.round(full.target * 10) / 10, 447.2);
});

test('addable fighters exclude the lineup and flag what no longer fits', () => {
  const list = addableFighters(['rw:1', 'rw:3', 'rw:5', 'rw:7'], pool, 43000);
  assert.ok(!list.some(x => x.fighter.id === 'rw:1'));
  assert.equal(list.find(x => x.fighter.id === 'rw:4').affordable, true);
  assert.equal(list.find(x => x.fighter.id === 'rw:2').affordable, false);
  assert.equal(list[0].affordable, true);
});

test('saved lineups are tied to their slate and drop fighters no longer in the pool', () => {
  assert.equal(lineupStorageKey({ lockAt: '2026-12-13T01:00:00+00:00' }), 'lp_ufc_lineup:2026-12-13T01:00:00+00:00');
  assert.equal(lineupStorageKey(null), null);
  assert.deepEqual(readSavedLineup(JSON.stringify({ ids: ['rw:1', 'rw:99', 'rw:1', 'rw:3'] }), pool), ['rw:1', 'rw:3']);
  assert.equal(readSavedLineup('not json', pool), null);
  assert.equal(readSavedLineup(JSON.stringify({ ids: ['rw:99'] }), pool), null);
});

test('the bracket row says what the endpoint actually reports', () => {
  assert.deepEqual(bracketLine(null, 404), { text: 'Not in the app yet', live: false });
  assert.equal(bracketLine(null, 500).live, false);
  assert.equal(bracketLine(null, undefined), null);
  assert.match(bracketLine({ state: 'projected' }).text, /Projected/);
  assert.match(bracketLine({ state: 'official', entriesOpen: true, writesEnabled: true }).text, /entries open$/);
  assert.match(bracketLine({ state: 'official', entriesOpen: false }).text, /closed/);
  assert.equal(bracketLine({ state: 'pending' }).live, false);
});
