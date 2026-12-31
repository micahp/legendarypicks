// The website's homepage edition (GET /home/edition, backend/home_edition.py) as the app's Home
// draws it, in the website's phone order: score strip, featured games, free research today,
// research today's props, previews, discoveries, trending, live games,
// around the leagues, final scores. Every number comes from the edition; a piece that is missing
// or empty is left out, never filled with a placeholder. No network, no React.

const { editionStory } = require('./homeData.cjs');
const LEAGUE_LABEL = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'NCAAF', mlb: 'MLB' };
const CT = 'America/Chicago';

const num = v => (Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10));
const list = v => (Array.isArray(v) ? v : []);

function clockCT(iso) {
  const t = Date.parse(iso || '');
  if (!Number.isFinite(t)) return '';
  return new Date(t).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: CT });
}

function stampCT(iso) {
  const t = Date.parse(iso || '');
  if (!Number.isFinite(t)) return '';
  return new Date(t).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: CT }) + ' CT';
}

function ago(iso, now = Date.now()) {
  const t = Date.parse(iso || '');
  if (!Number.isFinite(t)) return '';
  const m = Math.max(0, Math.round((now - t) / 60000));
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  return h < 24 ? `${h} hr ago` : `${Math.round(h / 24)} d ago`;
}

// The edition links to website paths ("/player/25701?league=nhl&market=shots&line=2.5",
// "/game/nhl/401893013#props"). The app opens players by id and games by path, so the query and
// fragment are dropped; anything that is not a site path is refused.
function appPath(link) {
  if (typeof link !== 'string' || !link.startsWith('/') || link.startsWith('//')) return null;
  return link.split(/[?#]/)[0].replace(/\/+$/, '') || '/';
}

// Keep the day, without printing the same line twice. Only split the generated
// suffix when the featured market and the first sentence confirm the value.
function previewHeading(title, line) {
  const suffix = /\. (Today|Tonight|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)['’]s line is (\d+(?:\.\d+)?)\.$/.exec(title);
  if (suffix && Number.isFinite(line) && Number(suffix[2]) === line) {
    const first = title.slice(0, suffix.index + 1);
    if (first.split(/\s+/).includes(suffix[2])) return { title: first, day: suffix[1] };
  }
  return { title, day: null };
}

const providerShort = p => String(p || '').replace(/ \(via RotoWire\)$/, '');

const rateText = pct => Number.isFinite(pct) ? `${pct}%` : '—';

function windowResult(window, league) {
  const pushes = league === 'nfl' ? window.pushes ?? 0 : 0;
  const graded = window.games - pushes;
  // Frozen windows keep their original percentage alongside the push count.
  const pct = pushes ? (graded ? Math.round(100 * window.cleared / graded) : null) : window.pct;
  return { pct, graded, pushes };
}

// "L5 100% · L20 35%": the shortest and longest window, as the website's lists show them.
function windowSummary(windows, league) {
  const w = list(windows);
  const w5 = w.find(x => x.games === 5), wl = w[w.length - 1];
  return w5 && wl ? { pct5: windowResult(w5, league).pct, longest: wl.games,
    pctLong: windowResult(wl, league).pct } : null;
}

const completeCard = c => !!(c && c.player && c.team && Number.isFinite(c.line) && list(c.chart).length && list(c.windows).length);

function featuredGames(edition, freeCards) {
  const slides = new Map();
  for (const game of [edition.lead, ...list(edition.discoveries)]) {
    const story = editionStory(game);
    if (!story || game.game_id == null) continue;
    const key = game.league + '/' + game.game_id;
    if (slides.has(key)) continue;
    const f = game.featured;
    const card = freeCards.find(c => c.league === game.league && c.game_id === game.game_id &&
      c.player_id === f.player_id && c.market === f.market && c.line === f.line);
    slides.set(key, {
      key, story, card: card || null,
      path: appPath(game.links?.props) || '/game/' + game.league + '/' + encodeURIComponent(game.game_id),
    });
  }
  return [...slides.values()];
}

const RESEARCH_ROWS = 8;

// The edition is built once a day. Yesterday's stays up until the next one, with today's scores,
// and a lead's state follows its game.
function withLiveScores(edition, live, now = Date.now()) {
  if (!edition || !live?.day || live.day < edition.day || !Array.isArray(live.scoreboard)) return edition;
  const failed = new Set(list(live.failed));
  const scoreboard = live.scoreboard.filter(g => g && !failed.has(g.league))
    .concat(list(edition.scoreboard).filter(g => g && failed.has(g.league)));
  const states = new Map(scoreboard.map(g => [g.league + '/' + g.game_id, g.state]));
  const begun = iso => Date.parse(iso) <= now;
  const update = l => {
    if (!l || l.state === 'post') return l;
    const state = states.get(l.league + '/' + l.game_id) || (begun(l.start_time) ? 'post' : l.state);
    return state === l.state ? l : { ...l, state, frozen: l.frozen || state !== 'pre' };
  };
  const out = { ...edition, scoreboard };
  if (edition.lead) out.lead = update(edition.lead);
  if (edition.discoveries) out.discoveries = list(edition.discoveries).map(update);
  if (edition.stories) out.stories = list(edition.stories).filter(s => s && (s.kind !== 'preview' ||
    states.has(s.league + '/' + s.game_id) || !begun(s.start_time)));
  if (edition.research) out.research = { ...edition.research, rows: list(edition.research.rows).filter(r => !begun(r.start_time)) };
  return out;
}

function editionFeed(e, { rows = RESEARCH_ROWS } = {}) {
  if (!e || typeof e !== 'object') return null;
  const scoreboard = list(e.scoreboard).filter(g => g && g.home && g.away && g.league && g.game_id);
  const stories = list(e.stories).filter(s => s && s.title);
  const research = e.research && typeof e.research === 'object' ? e.research : null;
  const discoveries = list(e.discoveries).filter(l => l && l.headline && l.featured && list(l.featured.chart).length);
  const freeCards = list(e.free_research).filter(completeCard);
  return {
    scoreboard,
    featuredGames: featuredGames(e, freeCards),
    freeCards,
    research: research && list(research.rows).length ? {
      total: Number.isFinite(research.total) ? research.total : list(research.rows).length,
      free: Number.isFinite(research.free) ? research.free : list(research.rows).filter(r => r.free).length,
      leagues: list(research.leagues),
      rows: list(research.rows).slice(0, rows),
    } : null,
    previews: stories.filter(s => s.kind !== 'recap'),
    recaps: stories.filter(s => s.kind === 'recap'),
    discoveries,
    trending: list(e.trending).filter(t => t && t.market_label),
    live: scoreboard.filter(g => g.state !== 'post'),
    around: list(e.around).filter(a => a && a.headline && /^https:\/\//.test(a.url || '')),
  };
}

// The status text of one game, as the website's strip and Today's games read it.
function gameStatus(g) {
  if (g.state === 'pre') return { text: clockCT(g.start_time), live: false };
  if (g.state === 'in') return { text: g.status_detail || 'Live', live: true };
  return { text: /^Final/.test(g.status_detail || '') ? g.status_detail : 'Final', live: false };
}

module.exports = { previewHeading, withLiveScores, LEAGUE_LABEL, num, clockCT, stampCT, ago, appPath, providerShort, rateText, windowResult, windowSummary, editionFeed, gameStatus, RESEARCH_ROWS };
