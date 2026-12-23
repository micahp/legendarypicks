// NBA weekly lineup contest: server entries, live scoring, player breakdown and leaderboard.
// Every request carries the device id (X-Device-Id); the server keys the entry to it, so the flow
// works without sign-in. Responses are checked before use: a broken payload shows an error, never
// an empty or invented score.
const BASE = '/nba/weekly-lineups';
const CURRENT_PATH = `${BASE}/contests/current`;
const ENTRY_PATH = `${BASE}/entry`;
const DAYS = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
const SLOT_IDS = ['G1','G2','F1','F2','C'];

function fail(message){throw new Error(`NBA contest response refused: ${message}`);}
function q(contestId){return contestId?`?contest=${encodeURIComponent(contestId)}`:'';}
const livePath=contestId=>`${ENTRY_PATH}/live${q(contestId)}`;
const leaderboardPath=contestId=>`${BASE}/leaderboard${q(contestId)}`;
const playerPath=(playerId,contestId)=>`${BASE}/players/${encodeURIComponent(playerId)}${q(contestId)}`;

// App pool ids are `nba-<canonical id>`; the server takes and returns canonical integers.
function toServerPicks(picks){
  const out={};
  for(const slot of SLOT_IDS){
    const m=/^nba-(\d+)$/.exec(String(picks?.[slot]||''));
    if(!m)throw new Error(`Slot ${slot} is empty`);
    out[slot]=Number(m[1]);
  }
  return out;
}
function fromServerPicks(picks){
  const out={};
  for(const slot of SLOT_IDS){if(!Number.isInteger(picks?.[slot]))fail(`entry slot ${slot}`);out[slot]=`nba-${picks[slot]}`;}
  return out;
}
function normalizeEntry(entry){
  if(entry==null)return null;
  if(typeof entry.id!=='string'||typeof entry.contest_id!=='string')fail('entry id');
  return {id:entry.id,contestId:entry.contest_id,name:entry.display_name,picks:fromServerPicks(entry.picks),
    revision:entry.revision,updatedAt:entry.updated_at,locked:entry.locked===true,locksAt:entry.locks_at||null};
}
function normalizeCurrent(payload){
  if(!payload?.open||typeof payload.open.contest_id!=='string')fail('no open contest');
  return {asOf:payload.as_of,
    open:{contestId:payload.open.contest_id,label:payload.open.label,entry:normalizeEntry(payload.open.entry)},
    live:payload.live?{contestId:payload.live.contest_id,label:payload.live.label,final:payload.live.final===true,entry:normalizeEntry(payload.live.entry)}:null};
}
const GAME_STATES=new Set(['final','dnp','live','scheduled','delayed','stale','missing_stats','unknown','postponed','suspended','void']);
function normalizeGame(g){
  if(typeof g?.game_id!=='string'||!DAYS.includes(g.day)||!GAME_STATES.has(g.scoring_state))fail('bad game row');
  if(g.points!=null&&typeof g.points!=='number')fail('bad points');
  return {id:g.game_id,day:g.day,startAt:g.start_at,opponent:g.opponent,away:g.away===true,state:g.scoring_state,
    label:g.label,reason:g.reason||null,points:g.points,stats:g.stats||null,minutes:g.minutes||null,
    teamScore:g.team_score,opponentScore:g.opponent_score,status:g.status||null,observedAt:g.observed_at||null};
}
function normalizePlayer(p){
  if(!Number.isInteger(p?.id)||typeof p.name!=='string')fail('bad player');
  return {id:p.id,name:p.name,team:p.team,eligible_positions:p.eligible_positions||[]};
}
function normalizeContest(c){
  if(typeof c?.id!=='string'||!['open','live','final'].includes(c.state))fail('bad contest');
  return {id:c.id,state:c.state,locksAt:c.locks_at,entries:c.entries,games:c.games,asOf:c.as_of,startsAt:c.starts_at};
}
function normalizeLive(payload){
  if(!Array.isArray(payload?.slots)||payload.slots.length!==SLOT_IDS.length)fail('live lineup slots');
  return {contest:normalizeContest(payload.contest),entry:normalizeEntry(payload.entry),points:payload.points,
    rank:payload.rank,entries:payload.entries,final:payload.final===true,coverageComplete:payload.coverage_complete===true,
    counts:payload.counts||{},timeline:Array.isArray(payload.timeline)?payload.timeline:[],
    slots:payload.slots.map(s=>({slot:s.slot,player:normalizePlayer(s.player),points:s.points,
      gamesFinal:s.games_final,gamesLive:s.games_live,gamesLeft:s.games_left,games:s.games.map(normalizeGame)}))};
}
function normalizeLeaderboard(payload){
  if(!Array.isArray(payload?.rows))fail('leaderboard rows');
  const row=r=>({id:r.entry_id,rank:r.rank,name:r.name,points:r.points,final:r.final===true,you:r.you===true,
    playerGames:r.player_games||{}});
  return {contest:normalizeContest(payload.contest),rows:payload.rows.map(row),total:payload.total,
    you:payload.you?row(payload.you):null,withheld:payload.ranks_withheld||null,finalized:payload.finalized||null};
}
function normalizeBreakdown(payload){
  if(!Array.isArray(payload?.games))fail('player games');
  return {player:normalizePlayer(payload.player),points:payload.points,games:payload.games.map(normalizeGame),
    gamesFinal:payload.games_final,gamesLeft:payload.games_left};
}
function pointsLabel(value){return value==null?'—':Number(value).toFixed(1);}
const REASONS={inactive_not_listed:'Inactive (not on the final box score)',not_listed:'Not on the active list',
  not_entered:'Has not checked in yet',listed_no_stats:'No stats recorded'};
function reasonLabel(reason){
  if(!reason)return null;
  if(REASONS[reason])return REASONS[reason];
  return reason.toLowerCase().replace(/(^|\s)\S/g,c=>c.toUpperCase());
}
function statLine(stats){
  if(!stats)return null;
  return ['PTS','REB','AST','STL','BLK','TO'].map(k=>`${stats[k]} ${k}`).join(' · ');
}
function contestStateLabel(contest){
  if(!contest)return '';
  if(contest.state==='final')return 'Final';
  if(contest.state==='open')return 'Not locked yet';
  const g=contest.games||{};
  return `${g.final||0} of ${g.total||0} games final${g.live?` · ${g.live} live`:''}`;
}

module.exports={BASE,CURRENT_PATH,ENTRY_PATH,livePath,leaderboardPath,playerPath,toServerPicks,fromServerPicks,
  normalizeEntry,normalizeCurrent,normalizeLive,normalizeLeaderboard,normalizeBreakdown,pointsLabel,reasonLabel,
  statLine,contestStateLabel};
