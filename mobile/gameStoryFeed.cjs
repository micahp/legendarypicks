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
module.exports = {gameStories,gameStoryLabel,gameStoryPath,feedKey,mergeFeed,homeFeed};
