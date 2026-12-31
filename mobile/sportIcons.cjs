// Which sport glyph a name, league code or navigation key wears: the app's copy of
// sportIconFor in components/SportIcon.tsx, so a sport carries the same icon on the web
// and in the app. The artwork itself lives in sportIconPaths.js. tests/sportIcons.test.cjs
// reads the web file and fails if these maps drift from it.

const GLYPHS = ['All', 'Basketball', 'Baseball', 'Hockey', 'Football', 'Soccer', 'Tennis', 'MMA', 'Esports', 'Trophy'];

// League code to sport: LEAGUE_SLUG_TO_SPORT on the web.
const LEAGUE_SLUG_TO_SPORT = {
  nba: 'Basketball',
  mlb: 'Baseball',
  nhl: 'Hockey',
  nfl: 'Football',
  ncaaf: 'Football',
  soccer: 'Soccer',
  mls: 'Soccer',
  lcup: 'Soccer',
  ccc: 'Soccer',
  campeones: 'Soccer',
  usoc: 'Soccer',
  wc: 'Soccer',
  atp: 'Tennis',
  wta: 'Tennis',
  tennis: 'Tennis',
  ufc: 'MMA',
  cod: 'Esports',
  esports: 'Esports',
};

// Lowercase navigation sport keys and the News tab's 'home': SPORT_KEY_ALIASES on the web.
const SPORT_KEY_ALIASES = {
  basketball: 'Basketball',
  baseball: 'Baseball',
  hockey: 'Hockey',
  football: 'Football',
  mma: 'MMA',
  tennis: 'Tennis',
  soccer: 'Soccer',
  esports: 'Esports',
  all: 'All',
  home: 'All',
};

// App-only sport names with no web twin: the welcome screen's sport picker uses
// 'College Football', 'Liga MX' and 'PWHL' (directory.cjs). NFL, NBA, UFC and the rest resolve through their
// league codes once lowercased.
const APP_ALIASES = {
  'college football': 'Football',
  'liga mx': 'Soccer',
  pwhl: 'Hockey',
};

// Same order as the web: a glyph name, then a navigation key, then a league code; anything
// else is the trophy, never nothing.
function sportIconFor(value) {
  const raw = String(value ?? '');
  if (GLYPHS.includes(raw)) return raw;
  const key = raw.trim().toLowerCase();
  return SPORT_KEY_ALIASES[key] || LEAGUE_SLUG_TO_SPORT[key] || APP_ALIASES[key] || 'Trophy';
}

module.exports = { GLYPHS, LEAGUE_SLUG_TO_SPORT, SPORT_KEY_ALIASES, APP_ALIASES, sportIconFor };
