import {cfpDraw, participants, scenarios, validate} from './bracketEngine.mjs'

// The contest and league analytics use the same fixed draw. No seed-based forecast.
export function matchupProbability(model, game, a, b) {
  const p = model?.probabilities || {}
  const direct = p[game.id+'|'+a+'|'+b]
  const reverse = p[game.id+'|'+b+'|'+a]
  if (direct !== undefined && reverse !== undefined && Math.abs(direct+reverse-1)>1e-9) throw Error('Conflicting matchup probabilities')
  const value = direct ?? (reverse === undefined ? undefined : 1-reverse)
  if (typeof value !== 'number' || !Number.isFinite(value) || value<0 || value>1) throw Error('Missing or invalid matchup forecast')
  return value
}

export function postseasonSummary(teams, results={}, model=null) {
  const draw=cfpDraw(teams)
  validate(draw,results)
  const rows=Object.fromEntries(teams.map(t=>[t.id,{id:t.id,seed:t.seed,eliminated:false,wins:0,opponents:[[],[],[],[]],remainingGames:[],reach:[0,0,0,0],title:0}]))
  const possible=Object.fromEntries(teams.map(t=>[t.id,[new Set(),new Set(),new Set(),new Set()]]))
  for (const game of draw) {
    if (results[game.id]===undefined) continue
    const winner=results[game.id]
    rows[winner].wins++
    for (const t of participants(game,results)) if(t!==winner) rows[t].eliminated=true
  }
  let count=0
  // Structural possibilities are independent of the model (including zero-probability outcomes).
  for (const {picks} of scenarios(draw,results)) {
    count++
    for (const game of draw) {
      if (results[game.id]!==undefined) continue
      const [a,b]=participants(game,picks)
      possible[a][game.round].add(b)
      possible[b][game.round].add(a)
    }
  }
  for (const t of teams) {
    const row=rows[t.id]
    row.opponents=possible[t.id].map(s=>Array.from(s).sort((a,b)=>rows[a].seed-rows[b].seed))
    row.remainingGames=row.opponents.map((ids,i)=>ids.length?i:null).filter(i=>i!==null)
  }
  let forecastError=null, forecastAvailable=false
  if (model) {
    try {
      let mass=0
      for (const {picks,weight} of scenarios(draw,results,(g,a,b)=>matchupProbability(model,g,a,b))) {
        mass+=weight
        for (const game of draw) for (const t of participants(game,picks)) rows[t].reach[game.round]+=weight
        rows[picks[draw[draw.length-1].id]].title+=weight
      }
      if(Math.abs(mass-1)>1e-9) throw Error('Invalid tournament probability mass')
      forecastAvailable=true
    } catch(e) { forecastError=String(e.message||e) }
  }
  for (const row of Object.values(rows)) {
    if (!forecastAvailable) {row.reach=null;row.title=null}
    else {row.reach=row.reach.map(p=>Math.min(1,Math.max(0,p)));row.title=Math.min(1,Math.max(0,row.title))}
  }
  return {draw,rows,scenarioCount:count,forecastAvailable,forecastError,champion:results[draw[draw.length-1].id]??null,remaining:draw.length-Object.keys(results).length}
}
