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
