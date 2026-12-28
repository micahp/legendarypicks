const test = require('node:test');
const assert = require('node:assert/strict');
const R = require('../pickRecord.cjs');

const NOW = Date.UTC(2026, 11, 24, 3, 0);
const HOUR = 60 * 60 * 1000;

const bodies = {
  sports: { picks: [
    { matchKey: 'nba:1', league: 'nba', side: 'A', teamA: 'Rockets', teamB: 'Lakers', lockAt: NOW - 5 * HOUR, settledAt: NOW - 2 * HOUR, result: 'win' },
    { matchKey: 'nhl:2', league: 'nhl', side: 'B', teamA: 'Stars', teamB: 'Jets', lockAt: NOW - HOUR, settledAt: null, result: null },
    { matchKey: 'nba:3', league: 'nba', side: 'B', teamA: 'Spurs', teamB: 'Mavericks', lockAt: NOW + 2 * HOUR, settledAt: null, result: null },
  ] },
  ufc: { picks: [
    { fightKey: 'f1', side: 'home', fighterName: 'Fighter H', opponentName: 'Fighter A', lockAt: NOW - 3 * DAY(), settledAt: NOW - 3 * DAY() + HOUR, result: 'loss' },
  ] },
  esports: { picks: [
    { matchKey: 'Team X||Team Y||Valorant', side: 'A', lockAt: NOW - 4 * DAY(), settledAt: NOW - 4 * DAY() + HOUR, result: 'win' },
  ] },
};
function DAY() { return 24 * HOUR; }

test('merges every source into one list with team names and sides', () => {
  const picks = R.mergePicks(bodies);
  assert.equal(picks.length, 5);
  assert.deepEqual(picks.map(p => p.key), ['nba:3', 'nhl:2', 'nba:1', 'ufc:f1', 'esports:Team X||Team Y||Valorant']);
  const ufc = picks.find(p => p.league === 'ufc');
  assert.equal(R.teamForSide(ufc), 'Fighter H');
  const esports = picks.find(p => p.league === 'esports');
  assert.equal(esports.teamA, 'Team X');
  assert.equal(esports.title, 'Valorant');
});

test('states follow the server: open before lock, waiting after, graded only with a settle time', () => {
  const picks = R.mergePicks(bodies);
  const by = key => picks.find(p => p.key === key);
  assert.equal(R.pickState(by('nba:3'), NOW), 'open');
  assert.equal(R.pickState(by('nhl:2'), NOW), 'waiting');
  assert.equal(R.pickState(by('nba:1'), NOW), 'won');
  const unsettled = R.mergePicks({ sports: { picks: [{ matchKey: 'nba:9', league: 'nba', side: 'A', teamA: 'A', teamB: 'B', lockAt: NOW - HOUR, settledAt: null, result: 'win' }] } });
  assert.equal(R.pickState(unsettled[0], NOW), 'waiting');
});

test('record and streak run across sources by settle time', () => {
  const record = R.overallRecord(R.mergePicks(bodies));
  assert.deepEqual(record, { wins: 2, losses: 1, voids: 0, streak: 1 });
  assert.equal(R.recordText(record), '2-1');
  assert.equal(R.streakText(record), 'Won 1 in a row');
  assert.equal(R.recordText(R.EMPTY), 'No graded picks yet');
});

test('a no-result counts on its own and does not break a streak', () => {
  const picks = R.mergePicks({ sports: { picks: [
    { matchKey: 'nfl:1', league: 'nfl', side: 'A', teamA: 'A', teamB: 'B', lockAt: 1, settledAt: 30, result: 'win' },
    { matchKey: 'nfl:2', league: 'nfl', side: 'A', teamA: 'A', teamB: 'B', lockAt: 1, settledAt: 20, result: 'void' },
    { matchKey: 'nfl:3', league: 'nfl', side: 'A', teamA: 'A', teamB: 'B', lockAt: 1, settledAt: 10, result: 'win' },
    { matchKey: 'nfl:4', league: 'nfl', side: 'A', teamA: 'A', teamB: 'B', lockAt: 1, settledAt: 5, result: 'loss' },
  ] } });
  const record = R.overallRecord(picks);
  assert.deepEqual(record, { wins: 2, losses: 1, voids: 1, streak: 2 });
  assert.equal(R.recordText(record), '2-1-1');
});

test('home summary counts the last day and what is still ahead', () => {
  const summary = R.homeSummary(R.mergePicks(bodies), NOW);
  assert.deepEqual(summary, { recentWins: 1, recentLosses: 0, open: 1, waiting: 1 });
  assert.equal(R.summaryText(summary), 'Last day 1-0 · 1 waiting for a final · 1 still open');
});

test('game screen keys and sides match the pick API', () => {
  const game = { league: 'nba', game_id: '401', teams: ['Rockets', 'Lakers'] };
  assert.equal(R.matchKeyFor(game), 'nba:401');
  assert.equal(R.sideForTeam(game, 'Rockets'), 'A');
  assert.equal(R.sideForTeam(game, 'Lakers'), 'B');
  assert.equal(R.sideForTeam(game, 'Spurs'), null);
});

test('phone-only picks: future games can be sent, past ones are listed as not graded', () => {
  const server = R.mergePicks(bodies);
  const phone = {
    'nba/3': { team: 'Mavericks', game: { league: 'nba', game_id: '3', teams: ['Spurs', 'Mavericks'], time: NOW + HOUR } },
    'nba/7': { team: 'Heat', game: { league: 'nba', game_id: '7', teams: ['Heat', 'Bulls'], time: NOW + HOUR } },
    'nfl/8': { team: 'Texans', game: { league: 'nfl', game_id: '8', teams: ['Texans', 'Colts'], time: NOW - DAY() } },
  };
  const { send, ungraded } = R.phoneOnlyPicks(phone, server, NOW);
  assert.deepEqual(send.map(e => e.game.game_id), ['7']);
  assert.deepEqual(ungraded.map(e => e.game.game_id), ['8']);
});

test('live standing, final line and per-league record use the stored score', () => {
  const picks = R.mergePicks({ sports: { picks: [
    { matchKey: 'nba:1', league: 'nba', side: 'A', teamA: 'San Antonio Spurs', teamB: 'New York Knicks', lockAt: NOW - HOUR, gameState: 'in', scoreA: 54, scoreB: 50, status: '6:10 - 2nd' },
    { matchKey: 'nba:2', league: 'nba', side: 'B', teamA: 'Miami Heat', teamB: 'Boston Celtics', lockAt: NOW - HOUR, gameState: 'in', scoreA: 60, scoreB: 52 },
    { matchKey: 'nba:3', league: 'nba', side: 'A', teamA: 'Houston Rockets', teamB: 'Philadelphia 76ers', lockAt: NOW - DAY(), gameState: 'post', scoreA: 124, scoreB: 97, settledAt: NOW - HOUR, result: 'win' },
    { matchKey: 'nhl:4', league: 'nhl', side: 'A', teamA: 'Dallas Stars', teamB: 'Winnipeg Jets', lockAt: NOW - DAY(), gameState: 'post', scoreA: 2, scoreB: 3, settledAt: NOW - HOUR, result: 'loss' },
  ] } });
  const by = key => picks.find(p => p.key === key);
  assert.equal(R.pickState(by('nba:1'), NOW), 'live');
  assert.equal(R.liveText(by('nba:1')), "Spurs lead 54-50 · you're ahead · 6:10 - 2nd");
  assert.equal(R.liveText(by('nba:2')), "Heat leads 60-52 · you're behind");
  assert.equal(R.finalText({ gameState: 'post', teamA: 'Wyoming Cowboys', teamB: 'Tulane Green Wave', scoreA: 34, scoreB: 26 }),
    'Final: Cowboys 34, Green Wave 26');
  assert.equal(R.finalText(by('nba:3')), 'Final: Rockets 124, 76ers 97');
  assert.equal(R.liveText(by('nba:3')), null);
  assert.deepEqual(R.recordByLeague(picks).map(r => [r.label, r.wins, r.losses]), [['NBA', 1, 0], ['NHL', 0, 1]]);
  assert.match(R.lockText(NOW + HOUR, NOW), /^Locks at /);
});
