const test = require('node:test');
const assert = require('node:assert/strict');
const P = require('../predictLogic.cjs');

test('a match locks when live, finished, unscheduled, or started', () => {
  const now = Date.parse('2026-12-12T20:00:00Z');
  const open = { live: false, finished: false, startTime: now + 3600000 };
  assert.equal(P.isLocked(open, now), false);
  assert.equal(P.isLocked({ ...open, live: true }, now), true);
  assert.equal(P.isLocked({ ...open, finished: true }, now), true);
  assert.equal(P.isLocked({ ...open, startTime: null }, now), true);
  assert.equal(P.isLocked({ ...open, startTime: now }, now), true);
});

test('matches group by day in the display zone and keep their order', () => {
  // 02:00 UTC on the 13th is still the 12th in New York.
  const late = Date.parse('2026-12-13T02:00:00Z');
  const early = Date.parse('2026-12-12T18:00:00Z');
  const groups = P.groupMatchesByDay([
    { matchKey: 'a', startTime: early },
    { matchKey: 'b', startTime: late },
    { matchKey: 'c', startTime: early },
  ]);
  assert.equal(groups.length, 1);
  assert.deepEqual(groups[0].matches.map(m => m.matchKey), ['a', 'b', 'c']);
  assert.equal(P.dayKey(late), P.dayKey(early));
  assert.equal(P.dayKey(null), 'unscheduled');
});

test('record counts wins, losses and voids; a void does not break a streak', () => {
  const t = 'Valorant';
  const pick = (result, settledAt) => ({ matchKey: `A||B||${t}||ev`, result, settledAt });
  const picks = [pick('win', 5), pick('void', 4), pick('win', 3), pick('loss', 2), pick('win', 1)];
  assert.deepEqual(P.recordForTitle(picks, t), { wins: 3, losses: 1, voids: 1, streak: 2 });
  // Unsettled picks are not counted.
  assert.deepEqual(P.recordForTitle([{ matchKey: `A||B||${t}||ev`, result: null, settledAt: null }], t),
    { wins: 0, losses: 0, voids: 0, streak: 0 });
});

test('a UFC slate adapts fights to the shared match shape', () => {
  const slate = P.adaptUfcSlate({ fights: [{
    fightKey: 'f1', away: { name: 'Away' }, home: { name: 'Home' }, event: 'UFC 1', lockAt: 123, state: 'pre',
  }] });
  assert.equal(slate.matches[0].matchKey, 'f1');
  assert.equal(slate.matches[0].teamA, 'Away');
  assert.equal(slate.matches[0].teamB, 'Home');
  assert.equal(slate.matches[0].live, false);
  assert.equal(slate.matches[0].finished, false);
});

test('UFC picks and crowd map away/home onto A/B', () => {
  const [pick] = P.normalizeUfcPicks({ picks: [{ fightKey: 'f1', side: 'home', fighterName: 'Home', opponentName: 'Away', createdAt: 1, lockAt: 2, settledAt: null, result: null, points: null }] });
  assert.equal(pick.side, 'B');
  assert.equal(pick.teamB, 'Home');
  assert.equal(pick.teamA, 'Away');
  assert.deepEqual(P.normalizeUfcCrowd({ countAway: 3, countHome: 1, total: 4 }), { countA: 3, countB: 1, total: 4, shareA: 0.75 });
});

test('crowd favorite needs at least five picks, and includes the draw when allowed', () => {
  const match = { teamA: 'X', teamB: 'Y', allowDraw: true };
  assert.equal(P.crowdFavorite(match, null), null);
  assert.deepEqual(P.crowdFavorite(match, { countA: 1, countB: 1, countDraw: 1, total: 3 }), { tooFew: true });
  const fav = P.crowdFavorite(match, { countA: 2, countB: 1, countDraw: 2, total: 5 });
  assert.equal(fav.name, 'X');
  assert.equal(fav.pct, 40);
  assert.equal(P.crowdFavorite({ ...match, allowDraw: false }, { countA: 1, countB: 3, total: 5 }).name, 'Y');
});

test('pick sides and team names resolve for draws and match keys', () => {
  const match = { teamA: 'Alpha', teamB: 'Beta' };
  assert.equal(P.pickSideName('A', match), 'Alpha');
  assert.equal(P.pickSideName('B', match), 'Beta');
  assert.equal(P.pickSideName('D', match), 'Draw');
  assert.deepEqual(P.pickTeams({ matchKey: 'Alpha||Beta||Valorant' }), { teamA: 'Alpha', teamB: 'Beta', title: 'Valorant' });
});

test('settled picks narrow to the selected esports title unless All is chosen', () => {
  const picks = [
    { matchKey: 'a||b||Valorant', settledAt: 2 },
    { matchKey: 'c||d||Dota 2', settledAt: 3 },
    { matchKey: 'e||f||Valorant', settledAt: null },
  ];
  assert.equal(P.settledPicks(picks, { isEsports: true, titleLabel: 'Valorant', allEsports: false }).length, 1);
  assert.equal(P.settledPicks(picks, { isEsports: true, titleLabel: 'Valorant', allEsports: true }).length, 2);
  assert.equal(P.settledPicks(picks, { isEsports: false }).length, 2);
});

test('league query uses league= for one competition and leagues= for several', () => {
  assert.equal(P.leagueQuery(['nba']), 'league=nba');
  assert.equal(P.leagueQuery(['mls', 'lcup']), 'leagues=mls%2Clcup');
});

test('predict sport groups cover the prediction competitions', () => {
  const groups = P.predictSportGroups();
  assert.ok(groups.some(g => g.key === 'esports'));
  assert.ok(groups.find(g => g.key === 'soccer').competitions.length === 3);
});
