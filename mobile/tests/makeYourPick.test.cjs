// "Make your pick" must open Predict on the card's own league. Before this fix every button that
// opened Predict without a league landed on UFC once the person had picked a fight on the next card.
const test = require('node:test');
const assert = require('node:assert/strict');
const fixture = require('./fixtures/make-your-pick-2026-12-29.json');
const { mergePicks } = require('../pickRecord.cjs');
const { pickItems } = require('../competitions.cjs');
const { homeLead } = require('../homeLead.cjs');
const { PREDICTION_COMPETITIONS, predictStartLeague } = require('../predictLogic.cjs');
const { screenFor, nativePathFor, predictPath } = require('../nativeRoutes.cjs');

// The leagues Home's Up next card and Play offer picks for (PICK_SLATE_LEAGUES in PickRecord.js).
const SLATE_LEAGUES = ['nba', 'nhl', 'nfl', 'ncaaf'];
const LABELS = { nba: 'NBA', nhl: 'NHL', nfl: 'NFL', ncaaf: 'College football' };
const HOUR = 3600 * 1000;

// A person who picked a fight on the next UFC card (prod /ufc/upcoming, locks Jan 16) and, more
// recently, one game tonight. Shaped as /ufc/picks/me and /sports/picks/me return them.
function picksWithUfc(now) {
  const fight = fixture.ufcFight;
  const tonight = fixture.sportsPredict.matches.find(m => m.league === 'nba');
  return mergePicks({
    ufc: { picks: [{ fightKey: fight.fightKey, side: 'away', fighterName: fight.away.name, opponentName: fight.home.name, lockAt: fight.lockAt, createdAt: now - 2 * HOUR }] },
    sports: { picks: [{ matchKey: tonight.matchKey, league: 'nba', side: 'A', teamA: tonight.teamA, teamB: tonight.teamB, lockAt: tonight.startTime, createdAt: now - HOUR }] },
  });
}

// What the app does when a button navigates: path -> screen -> the league Predict opens on.
function opensOn(path, picks) {
  const screen = screenFor(path);
  assert.equal(screen.type, 'Predict', `${path} opens Predict`);
  return predictStartLeague(screen.league, picks);
}

test('the stored pick list puts the UFC card first, which is what Predict used to open on', () => {
  const now = fixture.sportsPredict.matches[0].startTime - HOUR;
  const picks = picksWithUfc(now);
  assert.equal(picks[0].league, 'ufc');
  // Pick records have no startTime, so the old sort on it kept this order and chose picks[0].
  const old = [...picks].sort((a, b) => (b.startTime || 0) - (a.startTime || 0))[0];
  assert.equal(old.league, 'ufc');
});

for (const league of SLATE_LEAGUES) {
  test(`Home Up next "Make your picks" on the ${LABELS[league]} card opens ${league}, not UFC`, () => {
    const match = fixture.sportsPredict.matches.find(m => m.league === league);
    const now = match.startTime - 2 * HOUR;
    const picks = picksWithUfc(now);
    // Only this league's slate is open, so it is the Up next card.
    const items = pickItems(SLATE_LEAGUES.map(l => ({ league: l, label: LABELS[l], matches: l === league ? [match] : [] })), picks, now);
    const lead = homeLead({ picks: [], record: { wins: 0, losses: 0, voids: 0 }, items, now });
    assert.equal(lead.kind, 'next');
    assert.equal(lead.action, 'play');
    assert.equal(lead.title, `${LABELS[league]} winners`);
    assert.equal(lead.league, league);
    // NativeHome calls onPicks(lead.league); Mobile.js navigates to predictPath(league).
    assert.equal(opensOn(predictPath(lead.league), picks), league);
  });

  test(`Play's "Make picks" on the ${LABELS[league]} card opens ${league}`, () => {
    const match = fixture.sportsPredict.matches.find(m => m.league === league);
    const now = match.startTime - 2 * HOUR;
    const [item] = pickItems([{ league, label: LABELS[league], matches: [match] }], [], now);
    assert.equal(item.league, league);
    assert.equal(predictStartLeague(item.league, picksWithUfc(now)), league);
  });
}

test('every league Predict offers opens on itself from a path, with a UFC pick on record', () => {
  const now = fixture.sportsPredict.matches[0].startTime - HOUR;
  const picks = picksWithUfc(now);
  for (const { league } of PREDICTION_COMPETITIONS) {
    assert.equal(opensOn(predictPath(league), picks), league, league);
  }
});

test('Esports "Make Picks" opens esports, not UFC', () => {
  const now = fixture.sportsPredict.matches[0].startTime - HOUR;
  assert.equal(opensOn(predictPath('esports'), picksWithUfc(now)), 'esports');
});

test('a live or results card on one league opens that league; mixed leagues fall back', () => {
  const now = fixture.sportsPredict.matches[0].startTime + HOUR;
  const live = { key: 'nhl:1', league: 'nhl', side: 'A', teamA: 'A', teamB: 'B', gameState: 'in', scoreA: 2, scoreB: 1, lockAt: now - HOUR, result: null };
  assert.equal(homeLead({ picks: [live], record: { wins: 0, losses: 0, voids: 0 }, items: [], now }).league, 'nhl');
  const won = { key: 'nba:1', league: 'nba', side: 'A', teamA: 'A', teamB: 'B', result: 'win', settledAt: now - HOUR };
  const lost = { key: 'nfl:1', league: 'nfl', side: 'B', teamA: 'A', teamB: 'B', result: 'loss', settledAt: now - HOUR };
  assert.equal(homeLead({ picks: [won], record: { wins: 1, losses: 0, voids: 0 }, items: [], now }).league, 'nba');
  assert.equal(homeLead({ picks: [won, lost], record: { wins: 1, losses: 1, voids: 0 }, items: [], now }).league, null);
});

test('Predict with no league opens on the pick made last, not the game furthest away', () => {
  const now = fixture.sportsPredict.matches[0].startTime - HOUR;
  assert.equal(predictStartLeague(undefined, picksWithUfc(now)), 'nba');
  assert.equal(predictStartLeague(undefined, []), null);
  assert.equal(predictStartLeague('cricket', []), null);
});

test('website Predict links keep their league in the app', () => {
  assert.equal(nativePathFor('https://legendarypicks.xyz/predict?sport=basketball'), '/predict?sport=basketball');
  assert.equal(nativePathFor('https://legendarypicks.xyz/predict?sport=football&league=ncaaf'), '/predict?sport=football&league=ncaaf');
  assert.equal(nativePathFor('https://legendarypicks.xyz/predict?sport=nhl'), '/predict?sport=hockey');
  assert.equal(nativePathFor('https://legendarypicks.xyz/predict'), '/predict');
  assert.deepEqual(screenFor('/predict'), { type: 'Predict' });
  assert.deepEqual(screenFor('/predict?sport=football&league=nfl'), { type: 'Predict', league: 'nfl' });
  assert.deepEqual(screenFor('/predict?sport=mma'), { type: 'Predict', league: 'ufc' });
});
