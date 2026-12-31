const { test } = require('node:test');
const assert = require('node:assert/strict');
const { previewHeading, appPath } = require('../homeEdition.cjs');
const { games } = require('../homeFeed.cjs');

test('the unplaced preview keeps its day and link and states the line once', () => {
  const first = 'Justice Hill cleared 38.5 rushing yards in 4 of the last five games.';
  const story = { league: 'nfl', game_id: '401873156', kind: 'preview',
    title: first + ' Thursday’s line is 38.5.', link: '/game/nfl/401873156?story=lead' };
  const { unmatched } = games({ stories: [story], scoreboard: [] });
  assert.deepEqual(previewHeading(unmatched[0].title, 38.5), { title: first, day: 'Thursday' });
  assert.equal(appPath(unmatched[0].link), '/game/nfl/401873156');
  const game = { ...story, state: 'pre', away: {}, home: {} };
  assert.equal(games({ stories: [story], scoreboard: [game] }).unmatched.length, 0);
});

test('do not lose a changed line, a different value, an unverified quote or editorial text', () => {
  for (const [title, line] of [
    ['He cleared 38.5 yards. Tonight’s line is 39.5.', 39.5],
    ['He cleared 138.5 yards. Today’s line is 38.5.', 38.5],
    ['He cleared 38.5 yards. Today’s line is 38.5.', null],
    ['He cleared 38.5 yards. Today’s line is 38.5.', 37.5],
    ['He cleared 38.5 yards. Today’s line is 38.5. Why?', 38.5],
  ]) assert.deepEqual(previewHeading(title, line), { title, day: null });
});
