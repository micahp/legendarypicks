const {test}=require('node:test');
const assert=require('node:assert/strict');
const {games}=require('../pilot.cjs');
const {header,tabsFor,tabPaths,snapshotStats,collapseProps}=require('../gameDetail.cjs');
const bowl={game_id:'401874409',date:'2026-12-22T18:30Z',state:'pre',completed:false,status:'Scheduled',subtitle:'Sanders Grossman Law Puerto Rico Bowl',competition_type:'Bowl Game',away:{name:'Delaware Blue Hens',score:0,record:'6-6'},home:{name:'Miami (OH) RedHawks',score:0,record:'8-4'}};
test('published bowl name survives the active Scores mapping and the detail header',()=>{
 const game=games([bowl],'ncaaf')[0];
 assert.equal(game.subtitle,bowl.subtitle);
 assert.equal(game.id,'ncaaf/401874409');
 assert.equal(header(null,game).subtitle,bowl.subtitle);
 assert.deepEqual(header(null,game).teams.map(t=>t.score),[null,null]);
 assert.deepEqual(header(null,game).teams.map(t=>t.record),['6-6','8-4']);
});
test('direct detail uses persisted subtitle and matches names by home/away',()=>{
 const detail={state:'post',subtitle:bowl.subtitle,context:{away_team:bowl.away.name,home_team:bowl.home.name},final_score:{away:20,home:0}};
 const h=header(detail);
 assert.equal(h.subtitle,bowl.subtitle);
 assert.deepEqual(h.teams.map(t=>t.score),[20,0]);
});
test('live state never renders scheduled placeholder zeroes or postponed scores',()=>{
 const game=games([bowl],'ncaaf')[0];
 assert.deepEqual(header({state:'in'},game).teams.map(t=>t.score),[null,null]);
 assert.equal(header({state:'post',status_detail:'Postponed',final_score:{away:0,home:0}},game).played,false);
});
test('per-league tabs use existing web contracts instead of placeholder data',()=>{
 assert.deepEqual(tabsFor('ncaaf'),['Overview','Box Score','Play-by-Play','Game Info','Props']);
 assert.equal(tabPaths('ncaaf','401874409','Box Score'),'/ncaaf/game/401874409/boxscore');
 assert.equal(tabPaths('nba','1','Box Score'),'/nba/game/1/boxscore');
 assert.equal(tabPaths('nfl','1','Props'),'/game/nfl/1/props');
});
test('snapshot rows preserve zero and exclude unknown and non-stat metadata',()=>{
 assert.deepEqual(snapshotStats({team_stats:[{home_away:'away',rebounds:0,assists:null},{home_away:'home',rebounds:23,assists:null}]}),[{label:'Rebounds',away:0,home:23}]);
});
test('settled over and under collapse once, unsettled offers remain separate',()=>{
 const p={market:'points',line:10,side:'over'};
 assert.equal(collapseProps([p,{...p,side:'under'}]).length,2);
 assert.equal(collapseProps([{...p,result:{actual:12}},{...p,side:'under',result:{actual:12}}]).length,1);
});
