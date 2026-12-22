const { test } = require('node:test');
const assert = require('node:assert/strict');
const { HOME, resolveOrigin, classifyUrl, classifyNavigation } = require('../navigation.cjs');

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

const { rank, games } = require('../pilot.cjs');

test('Houston pilot distinguishes neighborhood, school era and explicit follows', () => {
  const p = { inputs: [{kind:'place', name:'Alief'}], interests:[], follows:[], known:[], hidden:[] };
  assert.equal(rank(p)[0].id, 'reyes');
  p.inputs[0].name = 'Buda';
  assert.ok(rank(p).every(s => !s.score));
  p.inputs.push({kind:'school',name:'UT Austin',start:'2013',end:'2017'});
  assert.equal(rank(p)[0].name, 'Jarrett Allen');
  p.hidden.push('nba:4066328');
  p.known.push('hills');
  assert.deepEqual(rank(p).filter(s=>s.score).map(s=>s.id), ['gideon']);
  assert.deepEqual(p.follows, []);
});

test('score states respect provider delays and require offset timestamps', () => {
  const g = {game_id:'1', home:{name:'A',score:0}, away:{name:'B',score:0},date:'2026-12-12T01:00Z'};
  const rows = games([{...g,state:'pre'}, {...g,state:'in'}, {...g,state:'post',completed:true},
    {...g,state:'in',status:'Delayed'}, {...g,date:'2026-12-12'}], 'nba');
  assert.deepEqual(rows.map(r=>r.state), ['Scheduled','Live','Final','Delayed']);
  assert.equal(rows[0].title,'B at A');
});

const {
  states,
  preferences,
  searchDirectory,
  schoolFor,
} = require("../directory.cjs");
const { region, scoreboard } = require("../coverage.cjs");

test("all states and DC resolve by name and abbreviation, with cities scoped to the selected state", () => {
  assert.equal(Object.keys(states).length, 51);
  for (const [code, name] of Object.entries(states)) {
    for (const query of [code.toLowerCase(), name])
      assert.equal(searchDirectory("state", query)[0].id, code);
    assert.ok(searchDirectory("city", "", code).length > 0);
  }
  for (const [code, query, name] of [
    ["TX", "hou", "Houston"],
    ["TX", "Houston, TX", "Houston"],
    ["TX", "Ft Worth", "Fort Worth"],
    ["MN", "Saint Paul", "St. Paul"],
    ["NM", "Espanola", "Española"],
    ["MN", "Minneapolis", "Minneapolis"],
    ["IL", "Springfield", "Springfield"],
    ["MO", "Springfield", "Springfield"],
  ]) {
    const first = searchDirectory("city", query, code)[0];
    assert.equal(first.name, name);
    assert.equal(first.detail, code);
  }
  assert.deepEqual(searchDirectory("city", "Minneapolis", "TX"), []);
  assert.deepEqual(searchDirectory("city", "Houston", ""), []);
});

test("school search matches campus names, mascots and acronyms across state lines", () => {
  for (const [id, queries] of Object.entries({
    228778: [
      "ut austin",
      "UT",
      "University of Texas at Austin",
      "longhorns",
      "Texas Longhorns",
    ],
    228723: ["Texas A&M", "Texas A and M", "TAMU"],
    225511: ["University of Houston", "UH", "U of H"],
    225432: ["UHD", "University of Houston Downtown"],
    229027: ["UT San Antonio", "UTSA"],
    110662: ["UCLA"],
    174066: ["Minnesota Twin Cities"],
  })) {
    for (const q of queries)
      assert.equal(searchDirectory("school", q, "TX")[0]?.id, id, q);
  }
  assert.deepEqual(searchDirectory("school", "xyzzy missing school", "TX"), []);
});

test("school and team connections follow distinct IDs and survive reloading guest preferences", () => {
  const p = preferences({
    step: "Home",
    inputs: [{ kind: "school", name: "UT Austin" }],
    interests: ["Now/Basketball"],
    follows: ["hills"],
    theme: "Dark",
  });
  assert.equal(p.inputs[0].schoolId, "228778");
  assert.deepEqual(p.sports, ["NBA"]);
  p.homeState = "MN";
  p.inputs.push(schoolFor("225511"));
  assert.deepEqual(preferences(JSON.parse(JSON.stringify(p))), p);
  const state = region(p),
    ut = region(p, p.inputs[0]),
    uh = region(p, p.inputs[1]);
  assert.ok(ut.people.some((a) => a.name === "Bijan Robinson"));
  assert.ok(ut.people.some((a) => a.name === "Kevin Durant"));
  assert.ok(!uh.people.some((a) => a.name === "Kevin Durant"));
  assert.equal(ut.people[0].league, "nba");
  const rows = [
    "Texas Longhorns",
    "Houston Cougars",
    "Minnesota Vikings",
    "Houston Texans",
  ].map((team) => ({
    teams: [team, "Opponent"],
    league: "nfl",
    state: "Final",
    time: 1,
  }));
  for (const [area, index] of [
    [state, 2],
    [ut, 0],
    [uh, 1],
  ])
    assert.deepEqual(scoreboard(rows, p, area), [rows[index]]);
});

const { TABS, SHEETS, SHEET_ITEMS, pathOf, tabForUrl, isRoot, destination, nativeHome, readRouteMessage, navigationScript, SHELL_SCRIPT } = require('../tabs.cjs');
test('all existing global web destinations are reachable from tabs or their sheets', () => {
  assert.deepEqual([...TABS, ...SHEET_ITEMS].map(t => t.path).filter(Boolean).filter(p => !p.includes('?')).sort(), ['/', '/brackets','/esports','/leagues/pwhl','/news','/predict','/props','/scores']);
  assert.deepEqual(TABS.map(t => t.id), ['home', 'scores', 'play', 'explore', 'profile']);
  for (const tab of TABS.filter(t => t.path)) assert.equal(tabForUrl(destination(tab.path)), tab.id);
  for (const tab of TABS.filter(t => t.sheet)) assert.ok(SHEETS[tab.sheet], tab.id + ' opens a sheet');
  for (const item of SHEETS.play.items) assert.equal(tabForUrl(destination(item.path)), 'play');
  for (const item of SHEETS.explore.items) assert.equal(tabForUrl(destination(item.path)), 'explore');
  assert.equal(destination('/profile'), null);
  assert.equal(destination('https://evil.example/'), null);
});
test('detail and query routes highlight the matching tab', () => {
  assert.equal(tabForUrl(HOME + 'game/nfl/123'), 'scores');
  assert.equal(tabForUrl(HOME + 'player/42'), 'explore');
  assert.equal(tabForUrl(HOME + 'leagues/ufc'), 'play');
  assert.equal(tabForUrl(HOME + 'esports/call-of-duty'), 'explore');
  assert.equal(tabForUrl(HOME + 'news?league=nba#today'), 'explore');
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
