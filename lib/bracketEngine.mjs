// Pure fixed-draw tournament engine. No network, clocks, or storage side effects.
export const CFP_ROUNDS = ['First round', 'Quarterfinals', 'Semifinals', 'Championship'];
export const CFP_POINTS = [10, 20, 40, 80];
export function cfpDraw(teams) {
  if (teams.length !== 12 || new Set(teams.map(t=>t.id)).size !== 12 || teams.some(t=>typeof t.id!=='string'||!t.id) || new Set(teams.map(t=>t.seed)).size!==12 || teams.some(t=>!Number.isInteger(t.seed)||t.seed<1||t.seed>12)) throw Error('Expected 12 unique teams and seeds 1–12');
  const seed = n => ({team: teams.find(t=>t.seed===n).id});
  const winner = game => ({game});
  return [
    ...[[8,9],[5,12],[7,10],[6,11]].map(([a,b],i)=>({id:`r1-${i}`,round:0,slots:[seed(a),seed(b)]})),
    ...[1,4,2,3].map((s,i)=>({id:`r2-${i}`,round:1,slots:[seed(s),winner(`r1-${i}`)]})),
    ...[0,2].map((i,j)=>({id:`r3-${j}`,round:2,slots:[winner(`r2-${i}`),winner(`r2-${i+1}`)]})),
    {id:'r4-0',round:3,slots:[winner('r3-0'),winner('r3-1')]}
  ];
}
export function participants(game,picks) {return game.slots.map(s=>s.team ?? picks[s.game] ?? null)}
export function validate(draw,picks,complete=false) {
  if (!picks || typeof picks !== 'object' || Array.isArray(picks)) throw Error('Invalid picks');
  const ids=new Set(draw.map(g=>g.id));
  for(const id of Object.keys(picks)) if(!ids.has(id)) throw Error(`Unknown game ${id}`);
  for(const g of draw){const p=picks[g.id], pair=participants(g,picks);if(p===undefined){if(complete)throw Error(`Missing pick ${g.id}`);continue;}if(pair.some(t=>!t)||!pair.includes(p))throw Error(`Invalid winner ${g.id}`);}
  return true;
}
export function select(draw,picks,id,team){
  validate(draw,picks);const g=draw.find(g=>g.id===id);if(!g)throw Error('Unknown game');const pair=participants(g,picks);if(pair.some(t=>!t)||!pair.includes(team))throw Error('Invalid winner');
  if(picks[id]===team)return {...picks};const next={...picks,[id]:team};
  // A changed opponent does not invalidate a still-eligible winner. Remove only impossible picks.
  for(const game of draw){const p=participants(game,next);if(next[game.id]!==undefined&&(p.some(x=>!x)||!p.includes(next[game.id])))delete next[game.id];}
  return next;
}
export function grade(draw,picks,results,points=CFP_POINTS){
  validate(draw,picks);validate(draw,results);let score=0,correct=0,wrong=0;for(const g of draw){if(results[g.id]===undefined||picks[g.id]===undefined)continue;if(results[g.id]===picks[g.id]){score+=points[g.round];correct++;}else wrong++;}return {score,correct,wrong,perfect:wrong===0&&correct===Object.keys(results).length&&Object.keys(picks).length===draw.length};
}
export function* scenarios(draw,results={},probability=null){
  validate(draw,results);if(draw.length>20)throw Error('Exact enumeration limit exceeded');
  function* walk(i,path,weight){if(i===draw.length){yield {picks:path,weight};return;}const g=draw[i],pair=participants(g,path);if(pair.some(t=>!t))throw Error('Invalid draw ordering');const known=results[g.id];if(known!==undefined){yield* walk(i+1,{...path,[g.id]:known},weight);return;}
    const p=probability?probability(g,pair[0],pair[1]):0.5;if(typeof p!=='number'||!Number.isFinite(p)||p<0||p>1)throw Error(`Missing or invalid probability for ${g.id}`);
    yield* walk(i+1,{...path,[g.id]:pair[0]},weight*p);yield* walk(i+1,{...path,[g.id]:pair[1]},weight*(1-p));}
  yield* walk(0,{},1);
}
export function pathsToVictory(draw,entries,results={},probability=null,points=CFP_POINTS){
  if(!entries.length||new Set(entries.map(e=>e.id)).size!==entries.length)throw Error('Expected unique entries');for(const e of entries)validate(draw,e.picks,true);
  const out=Object.fromEntries(entries.map(e=>[e.id,{...grade(draw,e.picks,results,points),maxPossible:0,soleWins:0,tiedWins:0,soleWinProbability:0,tiedWinProbability:0,example:null}]));let count=0,total=0;
  for(const {picks,weight} of scenarios(draw,results,probability)){count++;total+=weight;const scores=entries.map(e=>grade(draw,e.picks,picks,points).score),top=Math.max(...scores),leaders=scores.filter(s=>s===top).length;
    entries.forEach((e,i)=>{const r=out[e.id];r.maxPossible=Math.max(r.maxPossible,scores[i]);if(scores[i]===top){const sole=leaders===1;r[sole?'soleWins':'tiedWins']++;r[sole?'soleWinProbability':'tiedWinProbability']+=weight;if(!r.example)r.example=Object.fromEntries(Object.entries(picks).filter(([id])=>results[id]===undefined));}});}
  return {scenarioCount:count,weight:total,probabilityBasis:probability?'supplied matchup probabilities':'equal-outcome baseline (not a forecast)',entries:out};
}
export function modelBracket(draw,probability){if(typeof probability!=='function')throw Error('Model probabilities required');let picks={};for(const g of draw){const [a,b]=participants(g,picks);const p=probability(g,a,b);if(typeof p!=='number'||!Number.isFinite(p)||p<0||p>1)throw Error('Unavailable matchup forecast');picks[g.id]=p>=0.5?a:b;}return picks;}
export function compareEntries(draw,a,b,results={}){validate(draw,a,true);validate(draw,b,true);validate(draw,results);return draw.filter(g=>a[g.id]!==b[g.id]).map(g=>({game:g.id,round:g.round,a:a[g.id],b:b[g.id],actual:results[g.id]??null}));}
