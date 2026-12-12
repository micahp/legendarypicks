// The native application reads JSON, not HTML. All Home requests are GETs.
const DEFAULT_API_BASE = 'https://legendarypicks.xyz/api';
function resolveApiBase(value) {
  if (value === undefined || value === '') return DEFAULT_API_BASE;
  if (typeof value !== 'string') return null;
  const match = /^https:\/\/([a-z0-9.-]+)(?:\/api)?\/?$/i.exec(value);
  if (!match || match[0] !== value || !match[1].includes('.') || match[1].split('.').some(x => !x || x.startsWith('-') || x.endsWith('-'))) return null;
  return 'https://' + match[1].toLowerCase() + '/api';
}
const API_BASE = resolveApiBase(process.env.EXPO_PUBLIC_LP_API_BASE);
const HOME_PATHS = Object.freeze({
  fights: '/ufc/upcoming',
  pool: '/ufc/draftkings-pool',
  bracket: '/brackets/cfp-2026',
  featured: '/home/featured',
  news: '/news',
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
async function readJson(path, fetcher = fetch, parentSignal) {
  if (!API_BASE) throw new Error('Invalid API base. Set EXPO_PUBLIC_LP_API_BASE to an HTTPS /api URL.');
  if (!path.startsWith('/') || path.startsWith('//')) throw new Error('Invalid API path');
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (parentSignal?.aborted) abort();
  else parentSignal?.addEventListener('abort', abort, {once:true});
  const timer = setTimeout(abort, 12000);
  try {
    const response = await fetcher(API_BASE + path, {method:'GET',headers:{Accept:'application/json'},signal:controller.signal});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    if (response.headers?.get('x-lp-data-source') === 'unavailable') throw new Error('Source unavailable');
    return await response.json();
  } finally {
    clearTimeout(timer);
    parentSignal?.removeEventListener('abort',abort);
  }
}
function eligibleFights(data, now) {
  return (Array.isArray(data?.fights) ? data.fights : []).filter(f =>
    f.state === 'pre' && typeof f.fightKey === 'string' && f.home?.name && f.away?.name &&
    Number.isFinite(f.lockAt) && f.lockAt > now && f.lockAt <= now + 7*86400000);
}
function bracketAction(data) {
  if (data?.state === 'projected') return 'Practice your bracket';
  if (data?.state !== 'official') return null;
  if (data.entriesOpen && data.writesEnabled) return 'Enter bracket challenge';
  if (data.entriesOpen) return 'Explore the bracket';
  return 'View bracket & results';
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
module.exports = {API_BASE,resolveApiBase,HOME_PATHS,PREVIEW_LEAGUES,dayKey,dayBuckets,readJson,eligibleFights,bracketAction,poolOpen,conversations,gamesForToday};
