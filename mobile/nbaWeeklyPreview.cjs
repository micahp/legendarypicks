// Isolated, synthetic UX fixture. Never send these IDs, statistics or scores to LP APIs.
const VERSION = 1;
const STORAGE_KEY = 'nba-weekly-preview.v1';
const ROUTE = 'NBA weekly lineup preview';
const SLOTS = Object.freeze([
  { id:'G1', position:'G' }, { id:'G2', position:'G' },
  { id:'F1', position:'F' }, { id:'F2', position:'F' }, { id:'C', position:'C' },
]);
const WEIGHTS = Object.freeze({ PTS:10, REB:12, AST:15, STL:30, BLK:30, TO:-10 });
const DAYS = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
const WEEK = { id:'preview-week', label:'Dec 21–27', lock:'Monday, 12:00 PM ET' };
// Real player names are illustrative; team assignments, availability, projections,
// opponents, game counts and every scoring line are fictional example data.
const player = (id,name,team,position,days,base,eligible_positions=[position]) => ({id:`demo-${id}`,name,team,eligible_positions:Object.freeze(eligible_positions),
  games: days.map((day,i)=>({id:`demo-${id}-${i}`,day,opponent:['HOU','DAL','MIA','PHX'][i],away:i%2===1,
    stats:{PTS:base+i*2,REB:position==='C'?12:5,AST:position==='G'?7:3,STL:1,BLK:position==='C'?2:1,TO:2}}))});
const PLAYERS = Object.freeze([
  player('shai','Shai Gilgeous-Alexander','OKC','G',[0,2,4,6],30),
  player('edwards','Anthony Edwards','MIN','G',[1,3,5],27,['G','F']),
  player('brunson','Jalen Brunson','NYK','G',[0,3,5,6],25),
  player('curry','Stephen Curry','GSW','G',[1,3,6],26),
  player('tatum','Jayson Tatum','BOS','F',[0,2,5],28),
  player('giannis','Giannis Antetokounmpo','MIL','F',[1,3,5,6],30),
  player('durant','Kevin Durant','HOU','F',[0,2,4],26),
  player('lebron','LeBron James','LAL','F',[1,3,5],24),
  player('jokic','Nikola Jokić','DEN','C',[0,3,6],27),
  player('wemby','Victor Wembanyama','SAS','C',[1,3,5],23),
  player('sabonis','Domantas Sabonis','SAC','C',[0,2,5,6],19,['F','C']),
]);
const POOL = new Map(PLAYERS.map(p=>[p.id,p]));
// The demo pool. Real pools from nbaWeeklyPool.cjs have the same {players, byId, weekId} shape.
const DEMO = Object.freeze({players:PLAYERS,byId:POOL,weekId:WEEK.id});
const EXAMPLE = Object.freeze({G1:'demo-shai',G2:'demo-edwards',F1:'demo-tatum',F2:'demo-giannis',C:'demo-jokic'});
const COMPETITORS = [
  {id:'demo-a',name:'Demo team A',picks:{G1:'demo-shai',G2:'demo-brunson',F1:'demo-giannis',F2:'demo-durant',C:'demo-jokic'}},
  {id:'demo-b',name:'Demo team B',picks:{G1:'demo-curry',G2:'demo-edwards',F1:'demo-lebron',F2:'demo-tatum',C:'demo-wemby'}},
  {id:'demo-c',name:'Demo team C',picks:{G1:'demo-brunson',G2:'demo-curry',F1:'demo-durant',F2:'demo-lebron',C:'demo-sabonis'}},
];
const ROUTE_STAGES = ['hub','create','review','roster','live','player','leaderboard','rules'];
function route(stage='hub',params={}) {
  if(!ROUTE_STAGES.includes(stage)) throw Error('Unknown NBA preview stage');
  return {...params,type:ROUTE,stage};
}
function previewEnabled(dev,flag){return dev===true||flag==='1';}
// Consume the server-shaped grouped eligibility array; never infer it from a display label.
function canFillSlot(player,position) {
  const positions=player?.eligible_positions;
  return Array.isArray(positions)&&positions.length>0&&
    positions.every(p=>['G','F','C'].includes(p))&&positions.includes(position);
}
function cleanPicks(value,pool=DEMO) {
  const result={},seen=new Set();
  if(!value || typeof value!=='object' || Array.isArray(value)) return result;
  for(const slot of SLOTS){const id=value[slot.id],p=pool.byId.get(id);
    if(canFillSlot(p,slot.position) && !seen.has(id)){result[slot.id]=id;seen.add(id);}}
  return result;
}
function complete(picks,pool=DEMO){return Object.keys(cleanPicks(picks,pool)).length===SLOTS.length;}
function initialState(value,pool=DEMO){
  if(!value||value.version!==VERSION||value.week!==pool.weekId)return {draft:{},submitted:null};
  return {draft:cleanPicks(value.draft,pool),submitted:complete(value.submitted,pool)?cleanPicks(value.submitted,pool):null};
}
function serialize(state,pool=DEMO){return {version:VERSION,week:pool.weekId,draft:cleanPicks(state.draft,pool),submitted:complete(state.submitted,pool)?cleanPicks(state.submitted,pool):null};}
function addPlayer(picks,id,slotId,pool=DEMO){
  const next=cleanPicks(picks,pool),p=pool.byId.get(id);
  if(!p)return {picks:next,error:'Player unavailable this week.'};
  if(Object.values(next).includes(id))return {picks:next,error:'This player is already in your lineup.'};
  const target=slotId?SLOTS.find(s=>s.id===slotId):SLOTS.find(s=>canFillSlot(p,s.position)&&!next[s.id]);
  if(!target||!canFillSlot(p,target.position))return {picks:next,error:'Choose an eligible open slot.'};
  return {picks:{...next,[target.id]:id},slotId:target.id,error:null};
}
function removePlayer(picks,slotId,pool=DEMO){const next=cleanPicks(picks,pool);delete next[slotId];return next;}
function filterPlayers(query='',position='All',pool=DEMO){
  const q=String(query).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
  return pool.players.filter(p=>(position==='All'||canFillSlot(p,position))&&`${p.name} ${p.team}`.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().includes(q));
}
function fantasyTenths(stats){return Object.entries(WEIGHTS).reduce((sum,[key,w])=>{
  if(!Number.isInteger(stats?.[key])||stats[key]<0)throw Error(`Invalid example stat: ${key}`);
  return sum+stats[key]*w;
},0);}
function points(tenths){return tenths===null||tenths===undefined?'—':(tenths/10).toFixed(1);}
function projectedTenths(p){return p.games.reduce((sum,g)=>sum+fantasyTenths(g.stats),0);}
function playerGames(p,phase='live'){
  if(!['live','final'].includes(phase)) throw Error('Unknown example scoring phase');
  return p.games.map(g=>{
    const state=phase==='final'||g.day<3?'Final':g.day===3?'Live':'Upcoming';
    const stats=state==='Upcoming'?null:state==='Live'?Object.fromEntries(Object.entries(g.stats).map(([k,v])=>[k,Math.floor(v*.6)])):g.stats;
    return {...g,state,stats,pointsTenths:stats?fantasyTenths(stats):null};
  });
}
function score(picks,phase='live'){
  const roster=SLOTS.map(s=>({slot:s,player:POOL.get(cleanPicks(picks)[s.id])||null}));
  const rows=roster.map(({slot,player:p})=>{
    const games=p?playerGames(p,phase):[],scored=games.filter(g=>g.pointsTenths!==null);
    return {slot,player:p,games,pointsTenths:scored.length?scored.reduce((n,g)=>n+g.pointsTenths,0):null,
      played:games.filter(g=>g.state==='Final').length,live:games.filter(g=>g.state==='Live').length,remaining:games.filter(g=>g.state==='Upcoming').length};
  });
  const scored=rows.flatMap(r=>r.games).filter(g=>g.pointsTenths!==null);
  const through=phase==='final'?6:3;
  let running=0;
  const chart=DAYS.slice(0,through+1).map((day,i)=>{running+=scored.filter(g=>g.day===i).reduce((n,g)=>n+g.pointsTenths,0);return {day,pointsTenths:running};});
  return {rows,totalTenths:scored.length?scored.reduce((n,g)=>n+g.pointsTenths,0):null,chart,
    played:rows.reduce((n,r)=>n+r.played,0),remaining:rows.reduce((n,r)=>n+r.remaining,0),live:rows.reduce((n,r)=>n+r.live,0),
    projectedTenths:complete(picks)?rows.reduce((n,r)=>n+projectedTenths(r.player),0):null};
}
function leaderboard(picks,phase='live'){
  if(!complete(picks))return [];
  const entries=[{id:'you',name:'Your example lineup',picks:cleanPicks(picks)},...COMPETITORS];
  const rows=entries.map(e=>({...e,totalTenths:score(e.picks,phase).totalTenths})).sort((a,b)=>(b.totalTenths??0)-(a.totalTenths??0)||a.id.localeCompare(b.id));
  return rows.map((r,i)=>({...r,rank:i&&r.totalTenths===rows[i-1].totalTenths?rows.findIndex(x=>x.totalTenths===r.totalTenths)+1:i+1}));
}
module.exports={DEMO,VERSION,STORAGE_KEY,ROUTE,ROUTE_STAGES,SLOTS,WEEK,PLAYERS,POOL,EXAMPLE,WEIGHTS,route,previewEnabled,canFillSlot,cleanPicks,complete,initialState,serialize,addPlayer,removePlayer,filterPlayers,points,projectedTenths,playerGames,score,leaderboard,fantasyTenths};
