const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const p=require('../nbaWeeklyPreview.cjs');

test('preview routes are explicit and development only by default',()=>{
  assert.equal(p.previewEnabled(false,undefined),false);
  assert.equal(p.previewEnabled(true,undefined),true);
  assert.equal(p.previewEnabled(false,'1'),true);
  assert.equal(p.previewEnabled(false,'false'),false);
  for(const stage of p.ROUTE_STAGES)assert.deepEqual(p.route(stage),{type:p.ROUTE,stage});
  assert.throws(()=>p.route('invalid'));
});
test('lineup editing refuses duplicates, wrong positions and overfilled groups',()=>{
  let picks={};
  for(const id of ['demo-shai','demo-edwards','demo-tatum','demo-giannis','demo-jokic']){
    const next=p.addPlayer(picks,id);assert.equal(next.error,null);picks=next.picks;
  }
  assert.deepEqual(picks,p.EXAMPLE);assert.equal(p.complete(picks),true);
  for(const [id,slot] of [['demo-shai','G2'],['demo-durant','C'],['demo-curry',undefined],['invalid','G1']])assert.ok(p.addPlayer(picks,id,slot).error);
  assert.equal(p.addPlayer(picks,'demo-curry','G1').picks.G1,'demo-curry');
  assert.equal(p.complete(p.removePlayer(picks,'C')),false);
  assert.equal(p.complete({...picks,C:'demo-shai'}),false);
});
test('saved preview state rejects mismatched version, week and corrupted selections',()=>{
  const state={draft:{...p.EXAMPLE},submitted:{...p.EXAMPLE}};
  assert.deepEqual(p.initialState(JSON.parse(JSON.stringify(p.serialize(state)))),state);
  assert.deepEqual(p.initialState({...p.serialize(state),version:0}),{draft:{},submitted:null});
  assert.deepEqual(p.initialState({...p.serialize(state),week:'another'}),{draft:{},submitted:null});
  assert.equal(p.initialState({...p.serialize(state),submitted:{G1:'demo-shai'}}).submitted,null);
  assert.deepEqual(p.cleanPicks({G1:'demo-shai',G2:'demo-shai',F1:'fake',C:'demo-edwards'}),{G1:'demo-shai'});
});
test('search and position filter are real, including accent-insensitive names',()=>{
  assert.equal(p.filterPlayers('jokic','C')[0].name,'Nikola Jokić');
  assert.deepEqual(p.filterPlayers('jokic','G'),[]);
  assert.equal(p.filterPlayers('OKC','All').length,1);
  assert.equal(p.filterPlayers('not a player').length,0);
});
test('sample totals conserve game contributions, timeline and scoring rules',()=>{
  assert.equal(p.fantasyTenths({PTS:25,REB:8,AST:10,STL:2,BLK:1,TO:3}),556);
  assert.throws(()=>p.fantasyTenths({PTS:25}));
  for(const phase of ['live','final']){
    const s=p.score(p.EXAMPLE,phase);
    const sum=s.rows.reduce((n,r)=>n+(r.pointsTenths??0),0);
    assert.equal(sum,s.totalTenths);assert.equal(s.chart.at(-1).pointsTenths,sum);
    assert.equal(s.played+s.live+s.remaining,s.rows.reduce((n,r)=>n+r.games.length,0));
    for(const r of s.rows)for(const g of r.games)assert.equal(g.state==='Upcoming',g.pointsTenths===null);
    if(phase==='live'){assert.equal(s.chart.length,4);assert.ok(s.remaining>0);assert.ok(s.live>0);}
    else {assert.equal(s.chart.length,7);assert.equal(s.remaining,0);assert.equal(s.live,0);assert.equal(s.totalTenths,s.projectedTenths);}
    const ranks=p.leaderboard(p.EXAMPLE,phase);
    assert.equal(ranks.find(r=>r.id==='you').totalTenths,s.totalTenths);
    assert.ok(ranks.every((r,i)=>i===0||r.totalTenths<=ranks[i-1].totalTenths));
  }
  assert.equal(p.score({}).totalTenths,null);
  assert.equal(p.points(null),'—');
});
test('actual onboarding shell reaches the feature from Play, not a production placeholder tab',()=>{
  const read=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
  const mobile=read('Mobile.js'),details=read('Details.js'),screen=read('NativeNbaWeeklyLineup.js');
  assert.match(mobile,/const nbaPreviewRecord = useNbaWeeklyPreview\(NBA_PREVIEW_ENABLED\)/);
  assert.match(mobile,/case NBA_PREVIEW_ROUTE:/);
  assert.match(mobile,/record=\{props.nbaPreviewRecord\}/);
  assert.match(details,/nbaPreviewEnabled && <Item title="NBA weekly lineup"/);
  assert.match(details,/open\(nbaPreviewRoute\(\)\)/);
  assert.doesNotMatch(mobile,/const tabs = .*NBA/);
  assert.match(screen,/EXAMPLE DATA · OFFLINE PREVIEW/);
  assert.doesNotMatch(screen,/requestJson|fetch\(/);
});
