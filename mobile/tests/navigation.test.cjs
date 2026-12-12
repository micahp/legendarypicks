const { test } = require('node:test');
const assert = require('node:assert/strict');
const { HOME, classifyUrl, classifyNavigation } = require('../navigation.cjs');

test('first-party routes stay in the wrapper', () => {
  for (const path of ['', 'scores', 'props', 'leagues', 'news', 'esports', 'predict', 'brackets', 'player/123?league=ufc#stats']) {
    assert.equal(classifyUrl(HOME + path), 'internal');
  }
  assert.equal(classifyUrl('https://www.legendarypicks.xyz/'), 'internal');
});

test('external hosts and insecure or nonstandard first-party origins stay outside', () => {
  for (const url of ['https://example.com/news', 'https://legendarypicks.xyz.evil.example/',
    'http://legendarypicks.xyz/', 'https://legendarypicks.xyz:8443/',
    'https://evil.example/legendarypicks.xyz']) assert.equal(classifyUrl(url), 'external');
});

test('unsupported schemes and credentials are blocked', () => {
  for (const url of ['javascript:alert(1)', 'file:///etc/passwd', 'data:text/html,hello',
    'intent://example.com', 'https://legendarypicks.xyz@evil.example/',
    'https://evil.example@legendarypicks.xyz/', 'https://legendarypicks.xyz\\evil.example/',
    'https:// legendarypicks.xyz/', undefined]) assert.equal(classifyUrl(url), 'block');
});

test('external media subframes can load without opening a browser', () => {
  assert.equal(classifyNavigation({ url: 'https://www.youtube.com/embed/example', isTopFrame: false }), 'allow');
  assert.equal(classifyNavigation({ url: 'about:blank', isTopFrame: false }), 'allow');
  assert.equal(classifyNavigation({ url: 'file:///etc/passwd', isTopFrame: false }), 'block');
  assert.equal(classifyNavigation({ url: 'https://example.com/', isTopFrame: true }), 'external');
  assert.equal(classifyNavigation({ url: 'https://example.com/' }), 'external');
});

const { TABS, MORE, pathOf, tabForUrl, isRoot, destination, nativeHome, readRouteMessage, navigationScript, SHELL_SCRIPT } = require('../tabs.cjs');
test('all existing global web destinations are reachable from tabs or More', () => {
  assert.deepEqual([...TABS, ...MORE].map(t => t.path).filter(Boolean).sort(), ['/', '/brackets','/esports','/leagues','/news','/predict','/props','/scores']);
  for (const tab of TABS.filter(t => t.path)) assert.equal(tabForUrl(destination(tab.path)), tab.id);
  for (const item of MORE) assert.equal(tabForUrl(destination(item.path)), 'more');
  assert.equal(destination('/profile'), null);
  assert.equal(destination('https://evil.example/'), null);
});
test('detail and query routes highlight the matching tab', () => {
  assert.equal(tabForUrl(HOME + 'game/nfl/123'), 'scores');
  assert.equal(tabForUrl(HOME + 'player/42'), 'explore');
  assert.equal(tabForUrl(HOME + 'leagues/ufc'), 'explore');
  assert.equal(tabForUrl(HOME + 'esports/call-of-duty'), 'more');
  assert.equal(tabForUrl(HOME + 'news?league=nba#today'), 'news');
  assert.equal(tabForUrl('https://evil.example/scores'), null);
  assert.equal(pathOf(HOME + 'scores/?date=today'), '/scores');
  assert.equal(isRoot(HOME + 'scores?date=today'), true);
  assert.equal(isRoot(HOME + 'player/42'), false);
});
test('route bridge accepts only bounded first-party route reports', () => {
  const data = JSON.stringify({type:'lp-route',url:HOME+'scores'});
  assert.equal(readRouteMessage({url:HOME,data}), HOME+'scores');
  assert.equal(readRouteMessage({url:'https://evil.example/',data}), null);
  assert.equal(readRouteMessage({url:HOME,data:'{'}), null);
  assert.equal(readRouteMessage({url:HOME,data:JSON.stringify({type:'open',url:HOME})}), null);
  assert.equal(readRouteMessage({url:HOME,data:JSON.stringify({type:'lp-route',url:'https://evil.example/'})}), null);
  assert.equal(readRouteMessage({url:HOME,data:' '.repeat(8193)}), null);
});
test('injected scripts parse and reject arbitrary native destinations', () => {
  assert.doesNotThrow(() => new (require('node:vm').Script)(SHELL_SCRIPT));
  for (const item of [...TABS,...MORE].filter(t => t.path)) {
    assert.doesNotThrow(() => new (require('node:vm').Script)(navigationScript(item.path)));
  }
  assert.equal(navigationScript('/bad'), null);
});

test('native startup requests the explicit persistent shell mode', () => {
  assert.equal(nativeHome(), HOME + '?lpNativeShell=1');
  assert.match(SHELL_SCRIPT, /pushState/);
  assert.doesNotMatch(SHELL_SCRIPT, /#__next|:scope|lp-native-shell-css/);
  assert.match(navigationScript('/scores'), /\.lp-global-navigation/);
});
