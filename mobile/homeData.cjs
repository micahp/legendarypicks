const { API_BASE, resolveApiBase, readJson } = require('./apiClient.cjs');

const HOME_PATHS = Object.freeze({
  fights: '/ufc/upcoming',
  pool: '/ufc/draftkings-pool',
  bracket: '/brackets/cfp-2026',
  featured: '/home/featured',
  news: '/news',
  gameStories: '/news/game-stories?limit=5',
  edition: '/home/edition',
  live: '/home/live',
});
const PREVIEW_LEAGUES = ['nba','nfl','ncaaf','nhl','ufc'];
function dayKey(date) {
  return [date.getFullYear(), String(date.getMonth()+1).padStart(2,'0'), String(date.getDate()).padStart(2,'0')].join('-');
}
function dayBuckets(date) {
  const local = new Date(date.getFullYear(),date.getMonth(),date.getDate());
  const end = new Date(date.getFullYear(),date.getMonth(),date.getDate()+1);
  return [...new Set([local.toISOString().slice(0,10),new Date(end.getTime()-1).toISOString().slice(0,10)])];
}
function eligibleFights(data, now) {
  return (Array.isArray(data?.fights) ? data.fights : []).filter(f =>
    f.state === 'pre' && typeof f.fightKey === 'string' && f.home?.name && f.away?.name &&
    Number.isFinite(f.lockAt) && f.lockAt > now && f.lockAt <= now + 7*86400000);
}
function bracketAction(data) {
  if (data?.state === 'projected') return 'Practice your bracket';
  if (data?.state !== 'official') return null;
  if (data.entriesOpen) return 'Enter bracket challenge';
  return 'View bracket & results';
}
// The prop stays featured only until its game starts.
function featuredProp(data, now) {
  const prop = data?.prop;
  return prop?.player && prop.player_id != null && Date.parse(prop.matchup?.start_time) > now ? prop : null;
}
function poolOpen(data, now) {
  const lock = Date.parse(data?.slate?.lockAt);
  return Number.isFinite(lock) && lock > now && lock <= now + 7*86400000 &&
    Array.isArray(data.slate.fighters) && data.slate.fighters.length >= 6 && data.slate.unresolvedMatchups === 0;
}
function conversations(data) {
  return (Array.isArray(data?.conversations) ? data.conversations : []).filter(c =>
    c.conv_id && c.league !== 'esports' && typeof c.title === 'string' && Number.isFinite(Date.parse(c.story_time)))
    .sort((a,b)=>Date.parse(b.story_time)-Date.parse(a.story_time)).slice(0,5);
}
function gamesForToday(rows, date) {
  const seen = new Map();
  for (const {league, bucket, games} of rows) {
    for (const g of Array.isArray(games) ? games : []) {
      if (!g.game_id || !g.home?.name || !g.away?.name || !['pre','in','post'].includes(g.state)) continue;
      if (/cancel|postpon|suspend|delay|tbd/i.test(String(g.status||''))) continue;
      const timestamp = Date.parse(g.date);
      const localDay = /^\d{4}-\d{2}-\d{2}$/.test(g.date||'') ? g.date : Number.isFinite(timestamp) ? dayKey(new Date(timestamp)) : null;
      if (localDay !== dayKey(date) && g.state !== 'in') continue;
      if (g.state === 'pre' && (!Number.isFinite(timestamp) || g.date_precision === 'day' || timestamp < date.getTime())) continue;
      const key = league+':'+g.game_id;
      seen.set(key,{...g,league});
    }
  }
  const rank={in:0,pre:1,post:2};
  return [...seen.values()].sort((a,b)=>rank[a.state]-rank[b.state] ||
    (a.state==='post' ? Date.parse(b.date)-Date.parse(a.date) : Date.parse(a.date)-Date.parse(b.date)) ||
    String(a.game_id).localeCompare(String(b.game_id))).slice(0,8);
}
// The homepage edition's lead (GET /home/edition, backend/home_edition.py), as the app draws it.
// image is the library's approved picture for the phone slot, or null: then the card shows the
// team logo on the team color, as the website does. The library serves paths like
// /editorial/x.jpg from the site, so the address is the API's own origin plus that path, and
// any other kind of path is refused.
const EDITORIAL_PATH = /^\/(?:api\/)?editorial\/[A-Za-z0-9][A-Za-z0-9._-]*\.(?:jpe?g|png|webp)$/i;
// When the library has no photo of a player yet, the edition sends their ESPN headshot. Only that
// exact address shape is accepted from another site.
const HEADSHOT = /^https:\/\/a\.espncdn\.com\/i\/headshots\/[a-z-]+\/players\/full\/\d+\.png$/;
const headshotUri = image => image && image.kind === 'headshot' && typeof image.url === 'string' && HEADSHOT.test(image.url) ? image.url : null;
function editorialUri(path, apiBase = API_BASE) {
  if (typeof path !== 'string' || !EDITORIAL_PATH.test(path) || path.includes('..') || !apiBase) return null;
  return apiBase.replace(/\/api$/, '') + path;
}
const percent = value => Number.isFinite(value) ? Math.min(100, Math.max(0, value)) : null;
function editionLead(data, apiBase = API_BASE) {
  return editionStory(data?.lead, apiBase);
}

function editionStory(lead, apiBase = API_BASE) {
  const f = lead?.featured;
  if (!lead?.headline || !lead.league || !f?.team) return null;
  const raw = lead.images?.mobile || null;
  const headshot = headshotUri(raw);
  const uri = headshot || (raw && editorialUri(raw.url, apiBase));
  const x = percent(raw?.focal?.x), y = percent(raw?.focal?.y);
  return {
    league: lead.league, team: f.team, player: f.player || null,
    playerId: f.player_id != null ? String(f.player_id) : null,
    headline: lead.headline, body: lead.body || '', header: lead.header || '',
    startTime: lead.start_time || null, state: lead.state || null, frozen: !!lead.frozen,
    image: uri ? {
      uri, focal: { x: x ?? 50, y: y ?? 35 }, credit: raw.credit || null,
      testOnly: !!raw.test_only, disclosure: raw.disclosure || null,
      caption: raw.archive_caption || null, ...(headshot ? { headshot: true } : {}),
    } : null,
  };
}
module.exports = {API_BASE,resolveApiBase,HOME_PATHS,editorialUri,headshotUri,editionLead,editionStory,PREVIEW_LEAGUES,dayKey,dayBuckets,readJson,eligibleFights,bracketAction,featuredProp,poolOpen,conversations,gamesForToday};
