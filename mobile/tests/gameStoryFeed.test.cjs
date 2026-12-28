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

test('NFL recap picture keeps the site photo with credit, or the score graphic, and refuses other addresses',()=>{
 const {recapPicture}=require('../gameStoryFeed.cjs');
 const graphic={kind:'score',league:'nfl',away:{abbrev:'CLE',name:'Cleveland Browns',score:20,color:'#472a08'},home:{abbrev:'BAL',name:'Baltimore Ravens',score:23},winner:'home',stat:'Justice Hill runs for 102 yards'};
 const recap={...story,id:'game:nfl:401873149:recap',league:'nfl',game_id:'401873149',kind:'recap',
  image:{id:'commons:9000',url:'/api/editorial/recap-nfl-0123456789abcdef.jpg',focal:{x:40,y:30},credit:'All-Pro Reels, CC BY 2.0',
   license:'https://creativecommons.org/licenses/by/2.0',license_name:'CC BY 2.0',source:'https://commons.wikimedia.org/wiki/File:x.jpg',archive_caption:'File photo · Nov 7, 2024'},fallback:graphic};
 const p=recapPicture(recap,'https://legendarypicks.xyz/api');
 assert.equal(p.image.uri,'https://legendarypicks.xyz/api/editorial/recap-nfl-0123456789abcdef.jpg');
 assert.equal(p.image.caption,'File photo · Nov 7, 2024');
 assert.equal(p.fallback.home.color,null);
 assert.equal(p.fallback.away.color,'#472a08');
 assert.equal(recapPicture({...recap,image:{...recap.image,url:'https://evil.example/x.jpg'}},'https://legendarypicks.xyz/api').image,null);
 assert.equal(recapPicture({...recap,image:null},'https://legendarypicks.xyz/api').fallback.stat,'Justice Hill runs for 102 yards');
 assert.equal(recapPicture({...recap,fallback:undefined},'https://legendarypicks.xyz/api'),null);
 assert.equal(recapPicture(story,'https://legendarypicks.xyz/api'),null);
});
