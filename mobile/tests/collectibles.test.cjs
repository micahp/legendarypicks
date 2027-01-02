const test = require('node:test');
const assert = require('node:assert/strict');
const c = require('../collectibles.cjs');

// Shaped like GET /api/collectibles/me for the real VGK at MIN game on 2026-12-28.
const card = {
  code: 'abc_123', kind: 'called_it', league: 'nhl', gameId: '401893012', subject: 'athlete',
  name: 'Rieger Lorenz', team: 'MIN', jersey: '61', ribbon: 'Next goal scorer', away: 'VGK', home: 'MIN',
  gameDate: '2026-12-28', lockedAt: 1798486319000, eventAt: 1798488982000, eventLabel: 'Goal scored',
  rarity: { count: 2, total: 3, percent: null, text: '2 of 3 fans called it' }, status: 'active', createdAt: 5,
};

test('card date and footer read like the mockup', () => {
  assert.equal(c.cardDate('2026-12-28'), 'DEC 28 2026');
  assert.equal(c.cardDate('bad'), '');
  assert.equal(c.footer(card), 'VGK vs MIN · DEC 28 2026');
});

test('names split into a first line and a big last line', () => {
  assert.deepEqual(c.nameLines(card), { first: 'Rieger', last: 'Lorenz' });
  assert.deepEqual(c.nameLines({ name: 'Connor McDavid' }), { first: 'Connor', last: 'McDavid' });
  assert.deepEqual(c.nameLines({ name: 'Minnesota Wild', subject: 'team' }), { first: 'Minnesota', last: 'Wild' });
});

test('banner and timeline', () => {
  assert.equal(c.bannerLine(card), 'Lorenz scored next');
  assert.equal(c.bannerLine({ subject: 'team', teamName: 'Minnesota Wild' }), 'Minnesota Wild won');
  const rows = c.timeline(card, 'en-US');
  assert.deepEqual(rows.map(r => r.label), ['Pick locked', 'Goal scored']);
  assert.match(rows[0].time, /\d{1,2}:\d{2}/);
  assert.deepEqual(c.timeline({ eventAt: 1, eventLabel: 'Final' }).map(r => r.label), ['Final']);
});

test('rarity shows a percent only when the server sent one', () => {
  assert.deepEqual(c.rarityHeadline(card), { big: null, text: '2 of 3 fans called it' });
  assert.deepEqual(c.rarityHeadline({ rarity: { percent: 2.8, text: '137 of 4,821 fans called it' } }),
    { big: '2.8%', text: '137 of 4,821 fans called it' });
  assert.equal(c.rarityHeadline({}), null);
});

test('share link and message', () => {
  assert.equal(c.shareUrl(card), 'https://legendarypicks.xyz/c/abc_123');
  assert.equal(c.shareMessage(card), 'I called Rieger Lorenz to score next (VGK vs MIN · DEC 28 2026). https://legendarypicks.xyz/c/abc_123');
});

test('game cards skip voided cards and other games, called-it first', () => {
  const night = { ...card, code: 'n', kind: 'game_night', createdAt: 9 };
  const voided = { ...card, code: 'v', status: 'void' };
  const other = { ...card, code: 'o', gameId: '1' };
  assert.deepEqual(c.gameCards({ cards: [night, voided, other, card] }, 'nhl', '401893012').map(x => x.code), ['abc_123', 'n']);
});

test('next-goal state on the game page', () => {
  assert.equal(c.nextGoalState(null).kind, 'loading');
  assert.equal(c.nextGoalState({ state: 'in', picks: [] }).kind, 'open');
  assert.equal(c.nextGoalState({ state: 'in', picks: [{ settledAt: null }] }).kind, 'locked');
  assert.equal(c.nextGoalState({ state: 'post', picks: [] }).kind, 'final');
  assert.equal(c.pickResultText({ result: 'loss', goalScorer: 'Mark Stone' }), 'Mark Stone scored');
  assert.equal(c.pickResultText({ result: 'void', voidReason: 'no_goal_after_lock' }), 'No goal after your pick');
});

test('packs', () => {
  assert.equal(c.packSubtitle({ picksCorrect: 3, picksTotal: 3 }), '3 of 3 picks correct');
  assert.equal(c.packSubtitle({ picksCorrect: 0, picksTotal: 0, kind: 'welcome' }), 'Free welcome pack');
  assert.equal(c.welcomeGameLine({ away: 'VGK', home: 'MIN', awayScore: 3, homeScore: 4, gameDate: '2026-12-28' }), 'VGK 3, MIN 4 · DEC 28 2026');
  assert.deepEqual(c.sealedPacks({ packs: [{ code: 'a' }, { code: 'b', openedAt: 1 }] }).map(p => p.code), ['a']);
});

test('standard packs never claim the collector predicted the team win', () => {
  const sample = { kind: 'standard', subject: 'team', name: 'Warriors', code: 'a' };
  assert.equal(c.headline(sample), 'Standard pack');
  assert.equal(c.packSubtitle(sample), 'Three game winners');
  assert.doesNotMatch(c.shareMessage(sample), /called/i);
});
