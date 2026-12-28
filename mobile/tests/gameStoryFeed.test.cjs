const {test}=require('node:test');
const assert=require('node:assert/strict');
const {gameStories, gameStoryPath, feedKey, mergeFeed, homeFeed}=require('../gameStoryFeed.cjs');
const now=Date.parse('2026-12-21T16:00:00Z');
const story={id:'game:nba:123:preview',league:'nba',game_id:'123',kind:'preview',title:'Away vs. Home',excerpt:'A preview',story_time:'2026-12-21T14:00:00Z',start_time:'2026-12-21T20:00:00Z'};
test('only valid distinct game stories and not expired previews',()=>{
 assert.deepEqual(gameStories({stories:[story,story,{...story,kind:'recap'}, {...story,id:'invalid'}]},now),[story]);
 assert.deepEqual(gameStories({stories:[story]},Date.parse(story.start_time)),[]);
 assert.deepEqual(gameStories(null,now),[]);
});
test('feed mixes conversations with native game articles and creates stable distinct keys',()=>{
 const convo={conv_id:story.id,title:'Conversation',story_time:'2026-12-21T15:00:00Z'};
 assert.deepEqual(mergeFeed([convo],[story]),[convo,story]);
 assert.notEqual(feedKey(convo),feedKey(story));
 assert.equal(gameStoryPath(story),'/news/game-stories/nba/123/preview');
 assert.deepEqual(homeFeed([convo],[story]),[convo,story]);
});
test('home shows both types even when game coverage is plentiful',()=>{
 const stories=Array.from({length:5},(_,i)=>({...story,id:String(i)}));
 const conversations=Array.from({length:5},(_,i)=>({conv_id:String(i),story_time:story.story_time}));
 const rows=homeFeed(conversations,stories);
 assert.equal(rows.length,5);
 assert.equal(rows.filter(r=>r.kind).length,3);
});
