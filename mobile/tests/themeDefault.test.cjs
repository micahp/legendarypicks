const test = require('node:test');
const assert = require('node:assert/strict');
const { preferences } = require('../directory.cjs');

test('dark is the default theme, and a choice the person made is kept', () => {
  assert.equal(preferences().theme, 'Dark');
  // Older versions saved "System" without the person choosing it.
  assert.equal(preferences({ sports: ['NFL'], theme: 'System' }).theme, 'Dark');
  assert.equal(preferences({ sports: ['NFL'], theme: 'System', themeChosen: true }).theme, 'System');
  assert.equal(preferences({ sports: ['NFL'], theme: 'Light' }).theme, 'Light');
});
