// The app's sport icons must be the web's: same artwork, and every name or league code
// resolving to the same glyph as components/SportIcon.tsx. These tests read the web file
// itself, so an icon or mapping changed on one side only fails here.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { GLYPHS, LEAGUE_SLUG_TO_SPORT, SPORT_KEY_ALIASES, sportIconFor } = require('../sportIcons.cjs');
const { LEAGUES } = require('../leagues.cjs');
const { PREDICTION_COMPETITIONS, predictSportGroups } = require('../predictLogic.cjs');
const { sports: directorySports } = require('../directory.cjs');

const web = fs.readFileSync(path.join(__dirname, '../../components/SportIcon.tsx'), 'utf8');
const app = fs.readFileSync(path.join(__dirname, '../sportIconPaths.js'), 'utf8');

// The `key: 'Value'` entries of one `export const NAME ... = { ... }` block in the web file.
function webMap(name) {
  const block = web.match(new RegExp(`export const ${name}[^=]*= \\{([\\s\\S]*?)\\n\\}`));
  assert.ok(block, `${name} not found in components/SportIcon.tsx`);
  return Object.fromEntries([...block[1].matchAll(/^\s*'?([\w-]+)'?:\s*'([^']+)'/gm)].map(m => [m[1], m[2]]));
}

// Each glyph's path list, as written, from a SPORT_ICON_PATHS object.
function pathLines(source) {
  return Object.fromEntries([...source.matchAll(/^\s*'(\w+)': (\[.*\]),$/gm)].map(m => [m[1], m[2]]));
}

test('the app draws every web glyph with the same paths', () => {
  const webPaths = pathLines(web);
  const appPaths = pathLines(app);
  assert.deepEqual(Object.keys(webPaths).sort(), [...GLYPHS].sort());
  assert.deepEqual(appPaths, webPaths);
});

test('league codes and navigation keys map exactly as on the web', () => {
  assert.deepEqual(LEAGUE_SLUG_TO_SPORT, webMap('LEAGUE_SLUG_TO_SPORT'));
  assert.deepEqual(SPORT_KEY_ALIASES, webMap('SPORT_KEY_ALIASES'));
});

test('resolves like the web: glyph name, then navigation key, then league code, else trophy', () => {
  for (const glyph of GLYPHS) assert.equal(sportIconFor(glyph), glyph);
  for (const [slug, sport] of Object.entries(LEAGUE_SLUG_TO_SPORT)) assert.equal(sportIconFor(slug), sport);
  for (const [key, sport] of Object.entries(SPORT_KEY_ALIASES)) assert.equal(sportIconFor(key), sport);
  assert.equal(sportIconFor('home'), 'All');
  assert.equal(sportIconFor('not-a-league'), 'Trophy');
  assert.equal(sportIconFor(undefined), 'Trophy');
  assert.equal(sportIconFor(null), 'Trophy');
});

test('every sport the app switches between gets its own icon, not the trophy', () => {
  // Scores pills (NativeScores.js `sports` keys).
  const scoreboard = { All: 'All', Basketball: 'Basketball', Baseball: 'Baseball', Hockey: 'Hockey',
    Football: 'Football', Soccer: 'Soccer', Tennis: 'Tennis', MMA: 'MMA', Esports: 'Esports' };
  for (const [name, glyph] of Object.entries(scoreboard)) assert.equal(sportIconFor(name), glyph, name);

  // News tabs (NativeNews.js leagueOrder, plus 'home').
  const news = { home: 'All', nfl: 'Football', mlb: 'Baseball', nba: 'Basketball', nhl: 'Hockey',
    mls: 'Soccer', ncaaf: 'Football', ufc: 'MMA', tennis: 'Tennis', esports: 'Esports' };
  for (const [key, glyph] of Object.entries(news)) assert.equal(sportIconFor(key), glyph, key);

  // League directory and league headings.
  for (const league of LEAGUES) assert.notEqual(sportIconFor(league.sport), 'Trophy', league.id);

  // Predict sport chips and competition menu.
  for (const group of predictSportGroups()) assert.notEqual(sportIconFor(group.key), 'Trophy', group.key);
  for (const row of PREDICTION_COMPETITIONS) {
    assert.equal(sportIconFor(row.league), sportIconFor(row.sport), row.league);
  }

  // Welcome-screen sport picker, also opened from Profile > Favorite sports (directory.cjs names).
  const directory = { NFL: 'Football', NBA: 'Basketball', UFC: 'MMA', 'College Football': 'Football',
    MLB: 'Baseball', NHL: 'Hockey', MLS: 'Soccer', Tennis: 'Tennis', 'Liga MX': 'Soccer', Esports: 'Esports', PWHL: 'Hockey' };
  assert.deepEqual(Object.keys(directorySports).sort(), Object.keys(directory).sort());
  for (const [name, glyph] of Object.entries(directory)) assert.equal(sportIconFor(name), glyph, name);
});
