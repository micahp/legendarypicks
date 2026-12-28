const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { MORE, screenFor, nativePathFor } = require('../nativeRoutes.cjs');
const { featuredProp } = require('../homeData.cjs');
const { statLine } = require('../playerStats.cjs');
const { lightColor, lightStyles } = require('../themeColors.cjs');

test('navigate paths open the matching tab or screen', () => {
  assert.deepEqual(screenFor('/scores'), { tab: 'Scores' });
  assert.deepEqual(screenFor('/props'), { tab: 'Props' });
  assert.deepEqual(screenFor('/news'), { type: 'News' });
  assert.equal(screenFor('/news', { kind: 'recap' }).type, 'Game article');
  assert.equal(screenFor('/news', { conv_id: 1 }).type, 'News article');
  assert.deepEqual(screenFor('/leagues/ufc?tab=lineup'), { type: 'UFC', route: { tab: 'lineup' } });
  assert.deepEqual(screenFor('/player/20826'), { type: 'Player', person: { id: '20826' } });
  assert.equal(screenFor('/unknown'), null);
});

test('every More item opens a screen on top, never a tab', () => {
  assert.deepEqual(MORE.map(item => screenFor(item.path)?.type), ['Leagues', 'News', 'Predict', 'Collection', 'Esports', 'Watch', 'Bracket', 'UFC']);
});

test('every league with a game page has a route', () => {
  for (const league of ['nba', 'nfl', 'ncaaf', 'nhl', 'mlb', 'mls', 'wc', 'lcup', 'ufc', 'call-of-duty']) {
    assert.equal(screenFor('/game/' + league + '/1').type, 'Matchup', league);
    assert.equal(nativePathFor('/game/' + league + '/1'), '/game/' + league + '/1');
  }
});

test('the featured prop is hidden once its game has started', () => {
  const prop = { player: 'A', player_id: 1, matchup: { start_time: '2026-12-19T22:00:00Z' } };
  assert.equal(featuredProp({ prop }, Date.parse('2026-12-19T21:00:00Z')), prop);
  assert.equal(featuredProp({ prop }, Date.parse('2026-12-22T21:00:00Z')), null);
  assert.equal(featuredProp({ prop: { player: 'A', player_id: 1 } }, 0), null);
});

test('player stat lines use the league and fall back to published names', () => {
  assert.equal(statLine('mlb', { H: 2, HR: 1, RBI: 3, R: 0 }), '2 hits · 1 home runs · 3 RBI · 0 runs');
  assert.equal(statLine('nhl', { goals: 1, assists: 0, shots: 4, toi: '18:02' }), '1 goals · 0 assists · 4 shots');
  assert.equal(statLine('mls', { shots_on_target: 2 }), '2 shots on target');
  assert.equal(statLine('nfl', null), '');
  assert.equal(statLine('nba', { PTS: 0, REB: 0, AST: 0, MIN: 0 }), 'Did not play');
});

test('the same dark colour gets a different light colour as text and as a fill', () => {
  assert.equal(lightColor('#0f0f11', 'ink'), '#FFFFFF');
  assert.deepEqual(lightStyles({ a: { color: '#e5e5e5', backgroundColor: '#18181b', borderColor: '#27272a', padding: 4 } }),
    { a: { color: '#0B0B0C', backgroundColor: '#F5F6F8', borderColor: '#E3E3E6', padding: 4 } });
});

test('every solid dark colour in a themed screen has a light colour', () => {
  const root = path.join(__dirname, '..');
  const keep = new Set(['#fff', '#000', '#ef4444:line']);
  for (const file of fs.readdirSync(root).filter(f => f.endsWith('.js'))) {
    const source = fs.readFileSync(path.join(root, file), 'utf8');
    const sheet = source.slice(source.indexOf('= themedSheet('));
    if (!source.includes('= themedSheet(')) continue;
    for (const [, key, color] of sheet.matchAll(/(\w*[cC]olor): '(#[0-9a-f]+)'/g)) {
      const role = key === 'backgroundColor' ? 'fill' : key.startsWith('border') ? 'line' : 'ink';
      if (keep.has(color) || keep.has(color + ':' + role)) continue;
      assert.notEqual(lightColor(color, role), color, file + ' ' + key + ' ' + color);
    }
  }
});
