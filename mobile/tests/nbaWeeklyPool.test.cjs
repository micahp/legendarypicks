const test=require('node:test');
const assert=require('node:assert/strict');
const pool=require('../nbaWeeklyPool.cjs');
const p=require('../nbaWeeklyPreview.cjs');

// Shape copied from a real dev response of GET /api/nba/weekly-lineups/pool (2026-12-22),
// trimmed to one game and one player per eligibility group.
function payload(){return {
  contract:'nba-weekly-pool-v1',
  week:{starts_at:'2026-12-28T05:00:00Z',ends_at:'2027-01-04T05:00:00Z',label:'Dec 28-Jan 3',locks_at:'2026-12-29T00:30:00Z',locked:false},
  slots:[{id:'G1',position:'G'},{id:'G2',position:'G'},{id:'F1',position:'F'},{id:'F2',position:'F'},{id:'C',position:'C'}],
  games:[
    {id:'0022600458',start_at:'2026-12-29T00:30:00Z',day:'Mon',away_team:'NO',home_team:'TOR',state:'scheduled',status_text:'7:30 pm ET',away_score:null,home_score:null},
    {id:'0022600468',start_at:'2026-12-30T00:30:00Z',day:'Tue',away_team:'BKN',home_team:'NO',state:'scheduled',status_text:'7:30 pm ET',away_score:null,home_score:null},
  ],
  players:[
    {id:1,name:'Guard One',team:'NO',position:'G',jersey:'1',eligible_positions:['G'],game_ids:['0022600458','0022600468']},
    {id:2,name:'Guard Two',team:'TOR',position:'G',jersey:'2',eligible_positions:['G'],game_ids:['0022600458']},
    {id:3,name:'Wing Three',team:'BKN',position:'GF',jersey:'3',eligible_positions:['G','F'],game_ids:['0022600468']},
    {id:4,name:'Forward Four',team:'NO',position:'F',jersey:'4',eligible_positions:['F'],game_ids:['0022600458','0022600468']},
    {id:5,name:'Big Five',team:'TOR',position:'FC',jersey:'5',eligible_positions:['F','C'],game_ids:['0022600458']},
    {id:6,name:'Center Six',team:'BKN',position:'C',jersey:'6',eligible_positions:['C'],game_ids:['0022600468']},
  ],
  roster:{source:'nba.com:team-roster',captured_at:'2026-12-22T21:22:17.120270Z',age_days:0,members:6,eligible:6,excluded:{}},
};}

test('a real pool keeps server eligibility, opponents and home or away',()=>{
  const r=pool.normalizePool(payload());
  assert.equal(r.weekId,'2026-12-28T05:00:00Z');
  assert.equal(r.players.length,6);
  const wing=r.byId.get('nba-3');
  assert.deepEqual([...wing.eligible_positions],['G','F']);
  assert.deepEqual(wing.games,[{id:'0022600468',day:1,opponent:'NO',away:true,state:'scheduled',startAt:'2026-12-30T00:30:00Z',stats:null}]);
  assert.equal(r.byId.get('nba-1').games[0].opponent,'TOR');
  assert.equal(r.byId.get('nba-1').games[0].away,true);
  assert.equal(r.byId.get('nba-2').games[0].away,false);
});
test('lineup rules run on the real pool: combo players fill one slot only',()=>{
  const r=pool.normalizePool(payload());
  let picks={};
  for(const [id,slot] of [['nba-1'],['nba-3','G2'],['nba-4'],['nba-5','F2'],['nba-6']]){
    const next=p.addPlayer(picks,id,slot,r);assert.equal(next.error,null,id);picks=next.picks;
  }
  assert.equal(p.complete(picks,r),true);
  assert.ok(p.addPlayer(picks,'nba-3','F1',r).error,'no duplicate');
  assert.ok(p.addPlayer(p.removePlayer(picks,'C',r),'nba-4','C',r).error,'F only cannot play C');
  assert.equal(p.addPlayer(p.removePlayer(picks,'C',r),'nba-5','C',r).error,'This player is already in your lineup.');
  assert.ok(p.addPlayer({},'demo-shai',undefined,r).error,'demo ids are not in the real pool');
  assert.deepEqual(p.filterPlayers('','C',r).map(x=>x.id),['nba-5','nba-6']);
  const saved=p.serialize({draft:picks,submitted:picks},r);
  assert.equal(saved.week,r.weekId);
  assert.deepEqual(p.initialState(saved,r).submitted,picks);
  assert.deepEqual(p.initialState({...saved,week:'2026-12-21T05:00:00Z'},r),{draft:{},submitted:null},'last week is not reused');
});
test('a broken pool response is refused, not shown as empty',()=>{
  const cases=[
    x=>{x.contract='other';},
    x=>{x.games=[];},
    x=>{x.players=[];},
    x=>{x.players[0].eligible_positions=[];},
    x=>{x.players[0].eligible_positions=['PG'];},
    x=>{delete x.players[0].eligible_positions;},
    x=>{x.players[0].game_ids=['missing'];},
    x=>{x.players[1].id=1;},
    x=>{x.games[0].day='Someday';},
  ];
  for(const change of cases){const x=payload();change(x);assert.throws(()=>pool.normalizePool(x),/refused/);}
});
test('labels say the roster date and the lock time in ET',()=>{
  assert.equal(pool.rosterLabel({source:'nba.com:team-roster',captured_at:'2026-12-22T21:22:17.120270Z'}),'Rosters from nba.com, 2026-12-22');
  assert.equal(pool.rosterLabel({source:'replay:espn-box-athletes',captured_at:'2023-03-19T16:00:00Z'}),'Rosters from a replay of past ESPN box scores, 2023-03-19');
  assert.equal(pool.rosterLabel({captured_at:'2026-12-22T21:22:17.120270Z'}),'Rosters from an unknown source, 2026-12-22');
  assert.equal(pool.rosterLabel(null),'Roster date unknown');
  assert.match(pool.lockLabel('2026-12-29T00:30:00Z'),/Monday, Dec 28.*7:30.*PM ET/);
  assert.equal(pool.lockLabel(null),'not published');
});
test('injury status is kept as published, Out players sort last and show OUT',()=>{
  const x=payload();
  x.players[0].injury={status:'Out',reason:'Injury/Illness - Left Knee Surgery',game_date:'2026-12-22',matchup:'TOR@WAS',report_published_at:'2026-12-22T22:45:00+00:00'};
  x.players[2].injury={status:'Questionable',reason:'Injury/Illness - Right Knee Contusion / Bone Bruise',game_date:'2026-12-23',matchup:'CLE@WAS',report_published_at:'2026-12-22T22:45:00+00:00'};
  x.players[3].injury={status:'Available',reason:'Injury/Illness - Right Toe Soreness',game_date:'2026-12-22',matchup:'TOR@WAS',report_published_at:'2026-12-22T22:45:00+00:00'};
  x.injury_report={source:'NBA official injury report',latest_published_at:'2026-12-22T22:45:00+00:00',teams_covered:30};
  const r=pool.normalizePool(x);
  const out=r.byId.get('nba-1'),q=r.byId.get('nba-3'),ok=r.byId.get('nba-4'),none=r.byId.get('nba-2');
  assert.equal(pool.injuryTag(out),'OUT');
  assert.equal(pool.injuryTag(q),'Questionable');
  assert.equal(pool.injuryTag(ok),null,'Available carries no tag');
  assert.equal(pool.injuryTag(none),null,'not on the report carries no tag');
  assert.equal(pool.injuryDetail(out),'Out for Dec 22 TOR@WAS · Injury/Illness - Left Knee Surgery');
  assert.deepEqual(pool.sortOutLast(r.players).map(p=>p.id),['nba-2','nba-3','nba-4','nba-5','nba-6','nba-1']);
  assert.equal(r.injuryReport.teams_covered,30);
  // Out players can still be picked; the screen marks them, the rules do not hide them.
  assert.equal(p.addPlayer({},'nba-1',undefined,r).error,null);
  const bad=payload();bad.players[0].injury={status:'Injured',game_date:'2026-12-22'};
  assert.throws(()=>pool.normalizePool(bad),/refused/);
});
