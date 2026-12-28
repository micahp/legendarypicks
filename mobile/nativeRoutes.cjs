// Which website URLs the app should draw with its own screens instead of the WebView.
const { leagueById } = require('./leagues.cjs');

const LP_ORIGIN = 'https://legendarypicks.xyz';

function parseLp(url) {
  try {
    const parsed = new URL(url, LP_ORIGIN);
    return parsed.origin === LP_ORIGIN ? parsed : null;
  } catch {
    return null;
  }
}

// '/leagues/ufc?tab=predict' -> 'predict' (also optimizer, lineup, boards), else null.
// lineup and boards exist only in the app; the website ignores those tab names.
const UFC_TABS = ['predict', 'lineup', 'boards', 'optimizer'];
function ufcTabFor(url) {
  const parsed = parseLp(url);
  if (!parsed || parsed.pathname !== '/leagues/ufc') return null;
  const tab = parsed.searchParams.get('tab');
  return UFC_TABS.includes(tab) ? tab : null;
}

// '/brackets' (the CFB Bracket Challenge hub). '/brackets/cfp-2026' and other paths stay on the web.
function isNativeBracket(url) {
  const parsed = parseLp(url);
  return !!parsed && parsed.pathname === '/brackets';
}

// Website links that should open the native screen instead of the WebView. Returns the native
// navigate() path, or null when the link stays on the web. Covers the same screens the tab bar and
// More menu open, plus native game detail and the native UFC tabs.
const NATIVE_PATHS = ['/scores', '/news', '/props', '/predict', '/esports', '/watch', '/brackets', '/collection', '/leagues/pwhl'];
const LEAGUE_PATH = /^\/leagues\/([a-z]+)$/;
const GAME_PATH = /^\/game\/(nba|nfl|ncaaf|nhl|mlb|mls|wc|lcup|ufc|call-of-duty)\/[A-Za-z0-9_.%-]+$/;

function nativePathFor(url) {
  const parsed = parseLp(url);
  if (!parsed) return null;
  const ufcTab = ufcTabFor(url);
  if (ufcTab) return '/leagues/ufc?tab=' + ufcTab;
  const path = parsed.pathname.replace(/\/+$/, '') || '/';
  if (NATIVE_PATHS.includes(path) || GAME_PATH.test(path)) return path;
  return null;
}

// The app screen for a navigate() path. `tab` switches the bottom bar; anything else opens on top.
const TAB_PATHS = { '/': 'Home', '/scores': 'Scores', '/props': 'Props' };
const SCREEN_PATHS = { '/leagues': 'Leagues', '/news': 'News', '/predict': 'Predict', '/esports': 'Esports', '/watch': 'Watch', '/brackets': 'Bracket', '/collection': 'Collection' };
function screenFor(path, item) {
  if (TAB_PATHS[path]) return { tab: TAB_PATHS[path] };
  if (path === '/news' && item) return { type: item.kind ? 'Game article' : 'News article', story: item };
  if (SCREEN_PATHS[path]) return { type: SCREEN_PATHS[path] };
  const ufcTab = ufcTabFor(path);
  if (ufcTab) return { type: 'UFC', route: { tab: ufcTab } };
  const league = leagueById(LEAGUE_PATH.exec(path)?.[1]);
  if (league && !league.path) return { type: 'League', league: league.id };
  const player = /^\/player\/([A-Za-z0-9_.%-]+)$/.exec(path);
  if (player) return { type: 'Player', person: { id: decodeURIComponent(player[1]) } };
  if (GAME_PATH.test(path)) return { type: 'Matchup', path };
  return null;
}

// The More tab opens a sheet of the screens that have no tab of their own.
const MORE = [
  { label: 'Leagues', description: 'Standings, leaders and rankings', path: '/leagues' },
  { label: 'News', description: 'Previews, recaps and conversations', path: '/news' },
  { label: 'Predict', description: 'Matchup predictions and models', path: '/predict' },
  { label: 'Your collection', description: 'Cards and packs you earned with your picks', path: '/collection' },
  { label: 'Esports', description: 'Matches, players and competitions', path: '/esports' },
  { label: 'Watch', description: 'Free official broadcasts you can play here', path: '/watch' },
  { label: 'Bracket Challenge', description: 'College football playoff bracket', path: '/brackets' },
  { label: 'UFC picks and lineups', description: 'Pick winners on the next card', path: '/leagues/ufc?tab=predict' },
];

module.exports = { MORE, screenFor, UFC_TABS, ufcTabFor, isNativeBracket, nativePathFor };
