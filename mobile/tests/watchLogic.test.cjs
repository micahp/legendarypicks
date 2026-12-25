const test = require('node:test');
const assert = require('node:assert/strict');
const W = require('../watchLogic.cjs');
const { MORE, screenFor } = require('../nativeRoutes.cjs');

// Same shape as backend/routers/watch_registry.py public_broadcasts().
const ended = {
  id: 'fiba-u18-asia-2026-chn-phi', sourceId: 'fiba-youtube', title: 'China v Philippines',
  competition: 'FIBA U18 Asia Cup 2026', videoId: 'WhVHB8C9mPY', status: 'ended', checkedAt: '2026-08-21T17:00:00Z',
};
const live = { ...ended, id: 'pwhl-live', sourceId: 'pwhl-youtube', title: 'Boston v Ottawa', competition: 'PWHL', videoId: 'abcdefghijk', status: 'live' };

test('Watch is its own More item and screen, separate from Esports', () => {
  const watch = MORE.find(item => item.label === 'Watch');
  assert.ok(watch);
  assert.equal(watch.path, '/watch');
  assert.deepEqual(screenFor('/watch'), { type: 'Watch' });
  assert.deepEqual(screenFor('/esports'), { type: 'Esports' });
  assert.equal(MORE.indexOf(watch), MORE.findIndex(item => item.label === 'Esports') + 1);
});

test('view states follow the website: error, loading, empty, list', () => {
  assert.equal(W.watchView({ payload: null, error: true }).kind, 'error');
  assert.equal(W.watchView({ payload: null, error: false }).kind, 'loading');
  assert.equal(W.watchView({ payload: { broadcasts: [] } }).kind, 'empty');
  const list = W.watchView({ payload: { broadcasts: [ended] } });
  assert.equal(list.kind, 'list');
  assert.equal(list.live, 0);
  assert.equal(list.noneLive, true);
  const withLive = W.watchView({ payload: { broadcasts: [live, ended] } });
  assert.equal(withLive.live, 1);
  assert.equal(withLive.noneLive, false);
  assert.equal(withLive.note, null);
  assert.match(list.note, /Verified completed broadcasts remain available below/);
  const next = { ...ended, id: 'pwhl-next', status: 'upcoming', startsAt: '2026-12-26T18:45:00Z' };
  assert.equal(W.watchView({ payload: { broadcasts: [next, ended] } }).note, 'No verified broadcast is live right now. The next ones are below.');
  // A failed refresh keeps the last good list on screen.
  assert.equal(W.watchView({ payload: { broadcasts: [ended] }, error: true }).kind, 'list');
});

test('rows outside the broadcast contract are dropped, never repaired', () => {
  const bad = [
    { ...ended, id: 'a', videoId: 'https://youtube.com/watch?v=x' },
    { ...ended, id: 'b', status: 'maybe' },
    { ...ended, id: 'c', checkedAt: 'yesterday' },
    { ...ended, id: '' },
    null,
  ];
  assert.deepEqual(W.broadcastsFrom({ broadcasts: [...bad, ended, { ...ended }] }).map(b => b.id), [ended.id]);
  assert.deepEqual(W.broadcastsFrom({}), []);
  assert.deepEqual(W.broadcastsFrom({ broadcasts: 'x' }), []);
});

test('status, source and verified labels', () => {
  assert.equal(W.statusLabel('live'), 'Live now');
  assert.equal(W.statusLabel('upcoming'), 'Upcoming');
  assert.equal(W.statusLabel('ended'), 'Broadcast ended · replay');
  assert.equal(W.sourceLabel('fiba-youtube'), 'Official FIBA YouTube');
  assert.equal(W.sourceLabel('somebody-else'), 'Official YouTube');
  assert.equal(W.sourceLabel('pwhl-youtube', "Professional Women's Hockey League"), "Official Professional Women's Hockey League YouTube");
  const next = { ...ended, status: 'upcoming', startsAt: '2026-12-26T18:45:00Z' };
  assert.equal(W.startLabel(next, 'en-US', 'America/Chicago'), 'Starts Sat, Dec 26, 12:45 PM CST');
  assert.equal(W.startLabel({ ...next, status: 'ended' }, 'en-US', 'America/Chicago'), '');
  assert.equal(W.startLabel({ ...next, startsAt: null }, 'en-US', 'America/Chicago'), '');
  assert.match(W.verifiedLabel('2026-08-21T17:00:00Z', 'en-US'), /^Last verified Aug 21, 2026/);
  assert.equal(W.verifiedLabel('nope'), '');
});

test('embed is the website player and only takes a real video id', () => {
  assert.equal(W.embedSrc('WhVHB8C9mPY'), 'https://www.youtube.com/embed/WhVHB8C9mPY?rel=0&playsinline=1&origin=https%3A%2F%2Flegendarypicks.xyz');
  assert.equal(W.embedSrc('"><script>'), null);
  const html = W.playerDocument(W.embedSrc('WhVHB8C9mPY'), 'A "quoted" <title>');
  assert.match(html, /iframe src="https:\/\/www\.youtube\.com\/embed\/WhVHB8C9mPY\?rel=0&amp;playsinline=1/);
  assert.match(html, /title="A &quot;quoted&quot; &lt;title>"/);
});

test('two columns from the website lg breakpoint', () => {
  assert.equal(W.columnsFor(393), 1);
  assert.equal(W.columnsFor(1023), 1);
  assert.equal(W.columnsFor(1024), 2);
  assert.equal(W.columnsFor(1440), 2);
});
