const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const { resolveTeamLogo, logoBackground } = require('../teamLogos.cjs');
const { aliases, urls } = require('../assets/team-logos/index.json');

test('logo lookup follows league identity and reuses club and national marks across competitions', () => {
  assert.deepEqual(resolveTeamLogo('nfl', { abbrev: 'NYJ' }), { asset: 'nfl/20' });
  assert.deepEqual(resolveTeamLogo('ncaaf', { name: 'Alcorn State Braves' }), { asset: 'ncaaf/2016' });
  assert.deepEqual(resolveTeamLogo('ligamx', { name: 'Guadalajara' }),
    resolveTeamLogo('lcup', { participant: { state: 'named', clubName: 'Chivas' } }));
  assert.deepEqual(resolveTeamLogo('wc', { name: 'Côte d’Ivoire' }), { asset: 'national/ci' });
  assert.deepEqual(resolveTeamLogo('friendlies', { name: 'United States' }), { asset: 'national/us' });
  assert.deepEqual(resolveTeamLogo('pwhl', { team_code: 'MTL' }), { asset: 'pwhl/mtl' });
  assert.deepEqual(resolveTeamLogo('call-of-duty', { name: 'M80 Boston' }), { asset: 'cdl/m80boston' });
  assert.deepEqual(resolveTeamLogo('cod', { name: 'Miami Heretics' }), { asset: 'cdl/miamiheretics' });
});

test('unknown, pending and individual participants stay unbranded and new esports can use a feed URL', () => {
  assert.equal(resolveTeamLogo('wc', { name: 'USA', participant: { state: 'pending' } }), null);
  assert.equal(resolveTeamLogo('ufc', { name: 'Falcons' }), null);
  assert.equal(resolveTeamLogo('esports', { name: 'toString' }), null);
  assert.equal(resolveTeamLogo('esports', { name: 'New team', logo: 'http://example.com/logo.png' }), null);
  assert.deepEqual(resolveTeamLogo('esports', { name: 'New team', logo: 'https://example.com/logo.png' }),
    { uri: 'https://example.com/logo.png' });
});

test('marks with low contrast get a background only in the affected theme', () => {
  assert.equal(logoBackground('nfl/20', true), '#F5F6F8');
  assert.equal(logoBackground('nfl/20', false), null);
  assert.equal(logoBackground('nba/london-lions', false), '#27272A');
  assert.equal(logoBackground('nba/london-lions', true), null);
});

test('every indexed logo is a local WebP registered with Metro', () => {
  const dir = path.join(__dirname, '../assets/team-logos');
  const files = new Set([...Object.values(aliases).flatMap(Object.values), ...Object.values(urls)]);
  const registry = fs.readFileSync(path.join(dir, 'assets.js'), 'utf8');
  const registered = new Set(Array.from(registry.matchAll(/require\('\.\/([^']+)\.webp'\)/g), ([, file]) => file));
  assert.deepEqual(files, registered);
  for (const file of files) {
    const image = fs.readFileSync(path.join(dir, file + '.webp'));
    assert.equal(image.toString('ascii', 8, 12), 'WEBP', file);
  }
});
