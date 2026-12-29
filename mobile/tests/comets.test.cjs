const test = require('node:test');
const assert = require('node:assert/strict');
const { opener, years, recordPick } = require('../comets.cjs');
test('the four title years and Chicago-time cutoff', () => {
  assert.deepEqual(Object.keys(years), ['1997','1998','1999','2000']);
  assert.equal(new Date(opener).toISOString(), '2027-05-07T23:30:00.000Z');
  for (const team of ['Houston','New York']) {
    assert.equal(recordPick(team,opener-1).team,team);
    assert.equal(recordPick(team,opener),null);
  }
  assert.equal(recordPick('other',0),null);
});
