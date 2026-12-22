const {test}=require('node:test');
const assert=require('node:assert/strict');
const h=require('../homeData.cjs');
test('native API defaults to public JSON API without a web origin',()=>{
 assert.equal(h.resolveApiBase(undefined),'https://legendarypicks.xyz/api');
 assert.equal(h.resolveApiBase('https://dev.example.com/api/'),'https://dev.example.com/api');
 assert.equal(h.resolveApiBase('http://localhost:8000'),null);
 assert.equal(h.resolveApiBase('https://evil.example/path'),null);
});
test('fight, pool and bracket actions honor availability',()=>{
 const now=Date.now(), fight={fightKey:'1',home:{name:'A'},away:{name:'B'},state:'pre',lockAt:now+1000};
 assert.deepEqual(h.eligibleFights({fights:[fight,{...fight,state:'post'},{...fight,lockAt:now-1}]},now),[fight]);
 assert.equal(h.bracketAction({state:'official',entriesOpen:true,writesEnabled:false}),'Enter bracket challenge');
 assert.equal(h.bracketAction({state:'official',entriesOpen:true,writesEnabled:true}),'Enter bracket challenge');
 assert.equal(h.bracketAction({state:'awaiting_field'}),null);
 assert.equal(h.poolOpen({slate:{lockAt:new Date(now-1000).toISOString(),fighters:Array(6).fill({}),unresolvedMatchups:0}},now),false);
});
test('news uses story time and omits excluded league',()=>{
 const a={conv_id:'a',title:'A',league:'nfl',story_time:'2026-12-10T00:00:00Z'};
 const b={...a,conv_id:'b',story_time:'2026-12-11T00:00:00Z'};
 assert.deepEqual(h.conversations({conversations:[a,b,{...b,league:'esports'}]}),[b,a]);
});
test('score preview deduplicates and excludes expired scheduled events',()=>{
 const date=new Date('2026-12-12T18:00:00Z'),g={game_id:'g',home:{name:'A'},away:{name:'B'},date:'2026-12-12T19:00:00Z',state:'pre'};
 const rows=[{league:'nba',games:[g,g,{...g,game_id:'past',date:'2026-12-12T17:00:00Z'}]}];
 assert.equal(h.gamesForToday(rows,date).length,1);
});
test('request reads JSON directly and distinguishes source outage',async()=>{
 let url;
 const result=await h.readJson('/news',async(u,opts)=>{url=u;assert.equal(opts.method,'GET');return {ok:true,headers:{get:()=>null},json:async()=>({conversations:[]})};});
 assert.equal(url,h.API_BASE+'/news');assert.deepEqual(result,{conversations:[]});
 await assert.rejects(h.readJson('/news',async()=>({ok:true,headers:{get:()=> 'unavailable'}})),/Source unavailable/);
});
