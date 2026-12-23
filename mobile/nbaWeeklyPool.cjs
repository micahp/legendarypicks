// Real NBA weekly player pool from GET /api/nba/weekly-lineups/pool.
// The server owns slot eligibility: eligible_positions is used as sent, never inferred
// from the roster position label. A payload that does not match the contract is refused,
// so a broken response shows an error instead of an empty or partial pool.
const POOL_PATH = '/nba/weekly-lineups/pool';
const CONTRACT = 'nba-weekly-pool-v1';
const LINEUP_KEY = 'nba-weekly-lineup.v1';
const DAY_INDEX = {Mon:0,Tue:1,Wed:2,Thu:3,Fri:4,Sat:5,Sun:6};
const SLOT_POSITIONS = new Set(['G','F','C']);
const INJURY_STATUSES = new Set(['Out','Doubtful','Questionable','Probable','Available']);

function fail(message){throw new Error(`NBA pool response refused: ${message}`);}

function normalizePool(payload) {
  if(!payload||payload.contract!==CONTRACT)fail('unknown contract');
  const week=payload.week||{};
  if(typeof week.starts_at!=='string'||typeof week.label!=='string')fail('week missing');
  if(!Array.isArray(payload.games)||!payload.games.length)fail('no games');
  if(!Array.isArray(payload.players)||!payload.players.length)fail('no players');
  const games=new Map();
  for(const g of payload.games){
    if(typeof g?.id!=='string'||!(g.day in DAY_INDEX)||!g.home_team||!g.away_team)fail('bad game');
    games.set(g.id,g);
  }
  const players=payload.players.map(p=>{
    const positions=p?.eligible_positions;
    if(!Number.isInteger(p?.id)||typeof p.name!=='string'||!p.name||typeof p.team!=='string')fail('bad player');
    if(!Array.isArray(positions)||!positions.length||!positions.every(x=>SLOT_POSITIONS.has(x)))fail(`bad eligibility for ${p.id}`);
    if(!Array.isArray(p.game_ids)||!p.game_ids.length)fail(`no games for ${p.id}`);
    let injury=null;
    if(p.injury!=null){
      if(!INJURY_STATUSES.has(p.injury.status)||typeof p.injury.game_date!=='string')fail(`bad injury status for ${p.id}`);
      injury={status:p.injury.status,reason:p.injury.reason||null,gameDate:p.injury.game_date,matchup:p.injury.matchup||null};
    }
    return {
      id:`nba-${p.id}`, playerId:p.id, name:p.name, team:p.team, position:p.position, injury,
      eligible_positions:Object.freeze([...positions]),
      games:p.game_ids.map(id=>{
        const g=games.get(id);if(!g)fail(`unknown game ${id}`);
        const away=g.away_team===p.team;
        return {id,day:DAY_INDEX[g.day],opponent:away?g.home_team:g.away_team,away,state:g.state,startAt:g.start_at,stats:null};
      }),
    };
  });
  const byId=new Map(players.map(p=>[p.id,p]));
  if(byId.size!==players.length)fail('duplicate player');
  return Object.freeze({
    real:true, weekId:week.starts_at, players:Object.freeze(players), byId,
    week:{label:week.label,locksAt:week.locks_at||null,locked:week.locked===true},
    roster:payload.roster||null, injuryReport:payload.injury_report||null, gameCount:games.size,
  });
}

function lockLabel(iso){
  if(!iso)return 'not published';
  try{return new Date(iso).toLocaleString('en-US',{timeZone:'America/New_York',weekday:'long',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})+' ET';}
  catch{return iso;}
}

// Out players sink to the bottom; everyone else keeps the given order.
function sortOutLast(players){
  return players.map((p,i)=>[p,i]).sort((a,b)=>(isOut(a[0])-isOut(b[0]))||a[1]-b[1]).map(([p])=>p);
}
function isOut(p){return p?.injury?.status==='Out';}
// Short tag for the list. "Available" is a published word too, but it means no restriction.
function injuryTag(p){
  const s=p?.injury?.status;
  if(!s||s==='Available')return null;
  return s==='Out'?'OUT':s;
}
function injuryDetail(p){
  const i=p?.injury;if(!i)return null;
  const day=new Date(`${i.gameDate}T12:00:00Z`);
  const when=Number.isNaN(day.getTime())?i.gameDate:day.toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'});
  return `${i.status} for ${when}${i.matchup?` ${i.matchup}`:''}${i.reason?` · ${i.reason}`:''}`;
}

function rosterLabel(roster){
  if(!roster?.captured_at)return 'Roster date unknown';
  const d=new Date(roster.captured_at);
  if(Number.isNaN(d.getTime()))return 'Roster date unknown';
  const source=String(roster.source||'');
  const from=source.startsWith('nba.com')?'nba.com':source.startsWith('replay:')?'a replay of past ESPN box scores':source||'an unknown source';
  return `Rosters from ${from}, ${d.toISOString().slice(0,10)}`;
}

module.exports={POOL_PATH,CONTRACT,LINEUP_KEY,normalizePool,lockLabel,rosterLabel,sortOutLast,isOut,injuryTag,injuryDetail};
