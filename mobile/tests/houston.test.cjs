const test = require('node:test');
const assert = require('node:assert/strict');
const { isHouston } = require('../houston.cjs');
const { preferences } = require('../directory.cjs');
test('Houston discovery uses the actual home city and preserves opt-ins after reload', () => {
  for (const city of ['Houston','Alief',' houston ']) {
    const p = preferences({sports:[],homeState:'TX',hometown:city, savedStory:true});
    assert.ok(isHouston(p) && p.savedStory);
    assert.equal(isHouston({...p,homeState:'MO'}),false);
  }
  for (const hometown of ['', 'Austin','South Houston']) assert.equal(isHouston({homeState:'TX',hometown}),false);
});
