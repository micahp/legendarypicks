const test = require('node:test');
const assert = require('node:assert/strict');
const { morning, gameKey, headline } = require('../homeMorning.cjs');
const { LEAGUE_CHOICES, personalizeFeed, upgrade } = require('../discovery.cjs');
const { preferences } = require('../directory.cjs');
const game = (league, state='post', game_id='1') => ({
  league, game_id, state, away: { abbrev:'HOU', score:105 }, home: { abbrev:'GS', score:106 },
});
const finals = [game('nba'),game('nhl')];
const next = game('nfl','pre');
const live = game('nba','in','2');

test('10 and noon change priority without removing recaps or moving a live game behind them', () => {
  for (const hour of [0,7,9,10,11,12,23]) {
    const model = morning([next,live],finals,[],hour);
    assert.deepEqual(model.strip, hour<10 ? [live,...finals,next] : hour<12 ? [live,finals[0],next,finals[1]] : [live,next]);
    assert.deepEqual(model.finals, finals);
  }
});

test('only published scores and graded picks for those exact events count', () => {
  const m = morning([next], [...finals,...finals,game('nfl'),{...game('mlb'),flag:'canceled'},
    {...game('mls'),away:{abbrev:'A',score:null}}], [
    {key:'nba:1',result:'win'}, {matchKey:'nhl:1',result:'loss'},
    {key:'nba:2',result:'loss'}, {key:'nhl:1',result:'void'}], 9);
  assert.equal(m.record,'1–1');
  assert.equal(headline(m.finals[0]), 'GS beat HOU 106–105');
  assert.deepEqual(m.finals,finals);
  assert.equal(morning([],null,[],8).record,null);
});

test('every onboarding league and every three-league selection keeps the same events in each phase', () => {
  const ids = LEAGUE_CHOICES.map(x => x.id);
  const groups = ids.map(id => [id]);
  for (let i=0;i<ids.length;i++) for(let j=i+1;j<ids.length;j++) for(let k=j+1;k<ids.length;k++)
    groups.push([ids[i],ids[j],ids[k]]);
  const rows = ids.map(l => game(l));
  const expected = rows.map(gameKey).sort();
  for (const leagues of groups) {
    const prefs = {...upgrade(preferences({})), leagues};
    const ordered = personalizeFeed({scoreboard:rows},prefs).scoreboard;
    for (const hour of [7,10,12]) {
      const m = morning([live],ordered,[],hour);
      assert.deepEqual(m.finals.map(gameKey).sort(),expected);
      assert.equal(m.strip[0],live);
    }
  }
});
