const { test } = require('node:test');
const assert = require('node:assert/strict');
const { HOME, ORIGIN, classifyUrl, classifyNavigation, resolveOrigin } = require('../navigation.cjs');

test('first-party routes stay in the wrapper', () => {
  for (const path of ['', 'scores', 'props', 'leagues', 'news', 'esports', 'predict', 'brackets', 'player/123?league=ufc#stats']) {
    assert.equal(classifyUrl(HOME + path), 'internal');
  }
  assert.equal(classifyUrl('https://www.legendarypicks.xyz/'), ORIGIN === 'https://legendarypicks.xyz' || ORIGIN === 'https://www.legendarypicks.xyz' ? 'internal' : 'external');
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

const { TABS, SHEETS, SHEET_ITEMS, pathOf, tabForUrl, isRoot, destination, nativeHome, readRouteMessage, navigationScript, SHELL_SCRIPT } = require('../tabs.cjs');
test('all existing global web destinations are reachable from tabs or their sheets', () => {
  assert.deepEqual([...TABS, ...SHEET_ITEMS].map(t => t.path).filter(Boolean).filter(p => !p.includes('?')).sort(), ['/', '/brackets','/esports','/leagues/pwhl','/news','/predict','/props','/scores']);
  assert.deepEqual(TABS.map(t => t.id), ['home', 'scores', 'props', 'compete', 'profile']);
  for (const tab of TABS.filter(t => t.path)) assert.equal(tabForUrl(destination(tab.path)), tab.id);
  for (const tab of TABS.filter(t => t.sheet)) assert.ok(SHEETS[tab.sheet], tab.id + ' opens a sheet');
  for (const item of SHEETS.compete.items) assert.equal(tabForUrl(destination(item.path)), 'compete');
  for (const item of SHEETS.profile.items.filter(i => i.path !== '/news')) assert.equal(tabForUrl(destination(item.path)), 'profile');
  assert.equal(tabForUrl(destination('/news')), 'home');  // News is part of Home
  assert.equal(destination('/profile'), null);
  assert.equal(destination('https://evil.example/'), null);
});
test('detail and query routes highlight the matching tab', () => {
  assert.equal(tabForUrl(HOME + 'game/nfl/123'), 'scores');
  assert.equal(tabForUrl(HOME + 'player/42'), 'props');
  assert.equal(tabForUrl(HOME + 'leagues/ufc'), 'compete');
  assert.equal(tabForUrl(HOME + 'esports/call-of-duty'), 'profile');
  assert.equal(tabForUrl(HOME + 'news?league=nba#today'), 'home');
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
  for (const item of [...TABS,...SHEET_ITEMS].filter(t => t.path)) {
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


test('preview origin validation rejects unsafe or ambiguous values', () => {
  assert.equal(resolveOrigin('https://preview.example.com/'), 'https://preview.example.com');
  for (const value of ['http://preview.example.com', 'https://preview.example.com:8443',
    'https://preview.example.com/path', 'https://preview.example.com?x=1',
    'https://user@preview.example.com', 'https://preview..example.com',
    'https://preview.example.com#fragment', 'https://preview.example.com\n']) {
    assert.equal(resolveOrigin(value), null);
  }
});

test('configured development origin owns startup, tabs, route reports and scripts', () => {
  const { spawnSync } = require('node:child_process');
  const script = [
    "global.__DEV__=true;",
    "const assert=require('node:assert/strict');",
    "const n=require('./navigation.cjs'); const t=require('./tabs.cjs');",
    "assert.equal(n.HOME,'https://preview.example.com/');",
    "assert.equal(n.configError,null);",
    "assert.equal(n.classifyUrl('https://legendarypicks.xyz/'),'external');",
    "assert.equal(n.classifyUrl(n.HOME+'scores'),'internal');",
    "assert.equal(t.nativeHome(),n.HOME+'?lpNativeShell=1');",
    "assert.equal(t.destination('/scores'),n.HOME+'scores');",
    "assert.equal(t.tabForUrl(n.HOME+'scores'),'scores');",
    "assert.equal(t.readRouteMessage({url:n.HOME,data:JSON.stringify({type:'lp-route',url:n.HOME+'scores'})}),n.HOME+'scores');",
    "const vm=require('node:vm'); const messages=[]; const window={addEventListener(){},ReactNativeWebView:{postMessage:x=>messages.push(x)}};window.top=window;",
    "const ctx={window,location:{origin:n.ORIGIN,href:n.HOME,assign:x=>{window.assigned=x}},document:{addEventListener(){},querySelector(){return null}},history:{pushState(){},replaceState(){}}};",
    "vm.runInNewContext(t.SHELL_SCRIPT,ctx);assert.equal(messages.length,1);",
    "vm.runInNewContext(t.navigationScript('/scores'),ctx);assert.equal(window.assigned,n.HOME+'scores');",
    "ctx.location.origin='https://legendarypicks.xyz';vm.runInNewContext(t.SHELL_SCRIPT,ctx);assert.equal(messages.length,1);",
    "delete window.assigned;vm.runInNewContext(t.navigationScript('/scores'),ctx);assert.equal(window.assigned,undefined);",
  ].join('\n');
  const result = spawnSync(process.execPath, ['-e', script], {
    cwd: require('node:path').join(__dirname, '..'),
    env: {...process.env, EXPO_PUBLIC_LP_WEB_ORIGIN:'https://preview.example.com'},
    encoding:'utf8',
  });
  assert.equal(result.status,0,result.stderr);
});

test('development without a legacy origin does not block startup', () => {
  const { spawnSync } = require('node:child_process');
  const env = {...process.env};
  delete env.EXPO_PUBLIC_LP_WEB_ORIGIN;
  const result = spawnSync(process.execPath, ['-e',
    "global.__DEV__=true; const n=require('./navigation.cjs'); require('node:assert/strict').equal(n.configError,null);"], {
    cwd: require('node:path').join(__dirname,'..'), env, encoding:'utf8',
  });
  assert.equal(result.status,0,result.stderr);
});

test('native home links resolve to the intended existing tools',()=>{
 for(const p of ['/leagues/ufc?tab=predict','/leagues/ufc?tab=optimizer','/player/123','/game/ufc/456']) assert.equal(destination(p),HOME.slice(0,-1)+p);
 assert.equal(destination('//evil.example'),null);
});
