const test = require('node:test');
const assert = require('node:assert/strict');
const {teams,nextSeries,pick,pickKey} = require('../houstonEsports.cjs');
const m = {title:'Call of Duty',teamA:'Miami Heretics',teamB:teams[0],startTime:200,psId:8};
test('live takes precedence, no cross-title or unverified games', () => {
  const live = {...m,live:true,startTime:50,psId:9};
  assert.equal(nextSeries([m,live],teams[0],100),live);
  assert.equal(nextSeries([m],teams[1],100),null);
  assert.equal(nextSeries([{...m,title:'CS2'},{...m,finished:true}],teams[0],100),null);
  assert.equal(nextSeries([m],teams[0],200),null);
  assert.equal(pick(live,m.teamA,10),null);
});
test('local picks need a fixture identity, valid side and open time', () => {
  assert.equal(pick(m,m.teamA,199).key,pickKey(m));
  assert.equal(pick(m,m.teamB,200),null);
  assert.equal(pick(m,'Other',100),null);
  assert.equal(pick({...m,psId:null},m.teamB,100),null);
});
