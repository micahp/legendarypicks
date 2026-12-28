const list = value => Array.isArray(value) ? value : [];
const time = value => Date.parse(value) || 0;
function gameStories(data, now = Date.now()) {
  const seen = new Set();
  return list(data?.stories).filter(row => {
    if (!row || !['preview','recap'].includes(row.kind) || typeof row.league !== 'string' ||
        typeof row.game_id !== 'string' || typeof row.title !== 'string' || !row.title.trim() ||
        typeof row.excerpt !== 'string' || !row.excerpt.trim() ||
        row.id !== 'game:'+row.league+':'+row.game_id+':'+row.kind ||
        !time(row.story_time) || !time(row.start_time) || time(row.story_time)>now ||
        (row.kind === 'preview' && time(row.start_time)<=now) || seen.has(row.id)) return false;
    seen.add(row.id);
    return true;
  });
}
function gameStoryLabel(row) {
  return row.kind === 'preview' ? 'Game preview' : 'Game recap';
}
function gameStoryPath(row) {
  return '/news/game-stories/'+[row.league,row.game_id,row.kind].map(encodeURIComponent).join('/');
}
function feedKey(row) { return row.kind ? row.id : 'conversation:'+row.conv_id; }
function mergeFeed(conversations, stories) {
  return [...conversations,...stories].sort((a,b)=>time(b.story_time || b.generated_at)-time(a.story_time || a.generated_at));
}
function homeFeed(conversations, stories) {
  // Reserve room for both LP game stories and the existing cross-league conversations.
  const games=stories.filter(row=>row.league!=='esports');
  const first=mergeFeed(conversations.slice(0,2),games.slice(0,3));
  return mergeFeed(first,mergeFeed(conversations.slice(2),games.slice(3)).slice(0,5-first.length));
}
// NFL recap picture (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md): the free photo the
// server chose for the headline, with its credit, or LP's score graphic. Only the site's own
// editorial paths become image addresses, and only https links are kept for credit.
const https = value => typeof value === 'string' && /^https:\/\/[^\s]+$/.test(value) ? value : null;
const side = value => value && typeof value.abbrev === 'string' && Number.isFinite(value.score)
  ? {abbrev:value.abbrev, name:typeof value.name === 'string' ? value.name : value.abbrev, score:value.score,
     color:typeof value.color === 'string' && /^#[0-9a-f]{6}$/i.test(value.color) ? value.color : null} : null;
function recapPicture(row, apiBase) {
  if (!row || row.kind !== 'recap' || row.fallback === undefined) return null;
  const {editorialUri} = require('./homeData.cjs');
  const raw = row.image, uri = raw && editorialUri(raw.url, apiBase);
  const f = row.fallback, away = side(f?.away), home = side(f?.home);
  return {
    image: uri ? {uri, id:String(raw.id || uri), focal:{x:Number.isFinite(raw.focal?.x) ? raw.focal.x : 50, y:Number.isFinite(raw.focal?.y) ? raw.focal.y : 35},
      credit:typeof raw.credit === 'string' ? raw.credit : null, caption:raw.archive_caption || raw.participant_caption || null,
      source:https(raw.source), license:https(raw.license), licenseName:raw.license_name || null, changes:raw.changes || null,
      alt:typeof raw.alt === 'string' ? raw.alt : ''} : null,
    fallback: away && home ? {league:row.league, away, home, winner:f.winner === 'away' || f.winner === 'home' ? f.winner : null,
      stat:typeof f.stat === 'string' ? f.stat : null} : null,
  };
}
module.exports = {gameStories,gameStoryLabel,gameStoryPath,feedKey,mergeFeed,homeFeed,recapPicture};
