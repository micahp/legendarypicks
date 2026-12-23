const test=require('node:test');
const assert=require('node:assert/strict');
const c=require('../nbaWeeklyContest.cjs');

// Shapes copied from the local replay API (GET /api/nba/weekly-lineups/..., 2023-03-23 replay clock), trimmed.
const entry={id:'8a411341e843d543',contest_id:'nba-week-2023-03-20',display_name:'Guest 5FDE',
  picks:{G1:426,G2:266,F1:1,F2:205,C:88},revision:1,created_at:'2023-03-20T17:00:00Z',updated_at:'2023-03-20T17:00:00Z',
  locked:true,locks_at:'2023-03-20T23:00:00Z',account_linked:false};
const contest={id:'nba-week-2023-03-20',starts_at:'2023-03-20T04:00:00Z',locks_at:'2023-03-20T23:00:00Z',state:'live',
  entries:6,games:{total:51,final:22,live:0,upcoming:29,other:0},as_of:'2023-03-23T16:00:00Z'};
const game=(id,day,state,points,extra={})=>({id,game_id:id,day,start_at:'2023-03-21T00:00:00Z',away:false,opponent:'DAL',
  state,scoring_state:state,label:state,points,stats:null,minutes:null,team_score:null,opponent_score:null,...extra});
function live(){return {contest,entry,points:208.5,coverage_complete:true,final:false,rank:5,entries:6,
  counts:{final:7,live:0,upcoming:9,unavailable:0},
  timeline:[{day:'Mon',points:0},{day:'Tue',points:0},{day:'Wed',points:208.5},{day:'Thu',points:null}],
  slots:['G1','G2','F1','F2','C'].map((slot,i)=>({slot,player:{id:[426,266,1,205,88][i],name:`P${i}`,team:'MEM',eligible_positions:['G']},
    points:i?10:0,games_final:1,games_live:0,games_left:1,
    games:[game('401469233','Mon','dnp',0,{reason:'inactive_not_listed'}),game('401469250','Fri','scheduled',null)]}))};}

test('picks convert between app ids and canonical server ids',()=>{
  assert.deepEqual(c.toServerPicks({G1:'nba-426',G2:'nba-266',F1:'nba-1',F2:'nba-205',C:'nba-88'}),{G1:426,G2:266,F1:1,F2:205,C:88});
  assert.throws(()=>c.toServerPicks({G1:'nba-426'}),/Slot G2 is empty/);
  assert.deepEqual(c.normalizeEntry(entry).picks,{G1:'nba-426',G2:'nba-266',F1:'nba-1',F2:'nba-205',C:'nba-88'});
});
test('paths carry the contest id and nothing else',()=>{
  assert.equal(c.livePath('nba-week-2023-03-20'),'/nba/weekly-lineups/entry/live?contest=nba-week-2023-03-20');
  assert.equal(c.leaderboardPath(null),'/nba/weekly-lineups/leaderboard');
  assert.equal(c.playerPath(88,'nba-week-2023-03-20'),'/nba/weekly-lineups/players/88?contest=nba-week-2023-03-20');
});
test('current contests: open week entry and the live week',()=>{
  const r=c.normalizeCurrent({as_of:'x',open:{contest_id:'nba-week-2023-03-27',label:'Mar 27-Apr 2',entry:null},
    live:{contest_id:'nba-week-2023-03-20',label:'Mar 20-26',entry}});
  assert.equal(r.open.entry,null);
  assert.equal(r.live.entry.locked,true);
  assert.throws(()=>c.normalizeCurrent({}),/no open contest/);
});
test('live lineup keeps nulls as unknown and refuses unknown states',()=>{
  const r=c.normalizeLive(live());
  assert.equal(r.rank,5);
  assert.equal(r.slots[0].games[1].points,null);
  assert.equal(r.slots[0].games[0].reason,'inactive_not_listed');
  assert.equal(c.reasonLabel('inactive_not_listed'),'Inactive (not on the final box score)');
  assert.equal(c.reasonLabel("COACH'S DECISION"),"Coach's Decision");
  const bad=live();bad.slots[0].games[0].scoring_state='guessed';
  assert.throws(()=>c.normalizeLive(bad),/bad game row/);
  const short=live();short.slots.pop();
  assert.throws(()=>c.normalizeLive(short),/slots/);
});
test('leaderboard rows and labels',()=>{
  const r=c.normalizeLeaderboard({contest,total:2,ranks_withheld:null,finalized:null,
    rows:[{entry_id:'a',rank:1,name:'Replay A',points:371.7,final:false,you:false,player_games:{final:8}},
          {entry_id:'b',rank:5,name:'Guest 5FDE',points:208.5,final:false,you:true,player_games:{final:7}}],
    you:{entry_id:'b',rank:5,name:'Guest 5FDE',points:208.5,final:false,you:true,player_games:{final:7}}});
  assert.equal(r.rows[1].you,true);
  assert.equal(r.you.rank,5);
  assert.equal(c.pointsLabel(null),'—');
  assert.equal(c.pointsLabel(36.3),'36.3');
  assert.equal(c.contestStateLabel(contest),'22 of 51 games final');
  assert.equal(c.statLine({PTS:17,REB:4,AST:5,STL:2,BLK:1,TO:2}),'17 PTS · 4 REB · 5 AST · 2 STL · 1 BLK · 2 TO');
});
