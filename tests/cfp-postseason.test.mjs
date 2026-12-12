import test from 'node:test'
import assert from 'node:assert/strict'
import {postseasonSummary} from '../lib/cfpPostseason.mjs'
import {modelBracket,cfpDraw,scenarios,participants} from '../lib/bracketEngine.mjs'
const teams=Array.from({length:12},(_,i)=>({id:'t'+(i+1),seed:i+1}))
const draw=cfpDraw(teams)
const probabilities={}
for(const {picks} of scenarios(draw))for(const g of draw){const [a,b]=participants(g,picks);probabilities[g.id+'|'+a+'|'+b]=.5}
const model={probabilities}
test('no forecast means no invented probabilities; actual paths follow seed crossover',()=>{
 const x=postseasonSummary(teams)
 assert.equal(x.scenarioCount,2048);assert.equal(x.remaining,11);assert.equal(x.rows.t1.title,null)
 assert.deepEqual(x.rows.t5.opponents[0],['t12']);assert.deepEqual(x.rows.t5.opponents[1],['t4']);assert.deepEqual(x.rows.t1.opponents[1],['t8','t9'])
 assert.equal(x.rows.t1.remainingGames.length,3);assert.equal(x.rows.t5.remainingGames.length,4)
})
test('exact probabilities normalize; bye and non-bye reach correct rounds',()=>{
 const x=postseasonSummary(teams,{},model)
 assert.equal(x.forecastAvailable,true);assert.equal(x.rows.t1.reach[1],1);assert.equal(x.rows.t5.reach[1],.5);assert.equal(x.rows.t1.title,.125);assert.equal(x.rows.t5.title,.0625)
 assert.ok(Math.abs(Object.values(x.rows).reduce((a,r)=>a+r.title,0)-1)<1e-12)
})
test('condition on final; eliminated opponent disappears from all future paths',()=>{
 const x=postseasonSummary(teams,{'r1-0':'t9'},model)
 assert.equal(x.remaining,10);assert.equal(x.scenarioCount,1024);assert.equal(x.rows.t8.eliminated,true);assert.equal(x.rows.t8.title,0);assert.deepEqual(x.rows.t8.remainingGames,[])
 assert.deepEqual(x.rows.t1.opponents[1],['t9']);assert.equal(x.rows.t9.reach[1],1)
})
test('complete results leave one champion, no remaining matches',()=>{
 const results=modelBracket(draw,()=>.5);const x=postseasonSummary(teams,results,model)
 assert.equal(x.remaining,0);assert.equal(x.scenarioCount,1);assert.equal(x.rows[x.champion].title,1);assert.equal(Object.values(x.rows).filter(r=>!r.eliminated).length,1)
})
test('incomplete forecast suppresses all percentages, but paths remain',()=>{
 const x=postseasonSummary(teams,{}, {probabilities:{}})
 assert.equal(x.forecastAvailable,false);assert.ok(x.forecastError);assert.equal(x.rows.t1.title,null);assert.equal(x.scenarioCount,2048)
})
test('contradictory outcomes fail closed',()=>assert.throws(()=>postseasonSummary(teams,{'r2-0':'t9'})))
