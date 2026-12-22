const test = require('node:test');
const assert = require('node:assert/strict');
const { SKELETON_COLOR, PULSE, sectionState } = require('../skeletonSpec.cjs');

test('skeleton bars use the web skeleton fill and its pulse', () => {
  assert.equal(SKELETON_COLOR, '#27272a'); // tailwind zinc-800, docs/AGENTS-REFERENCE.md §2
  assert.deepEqual(PULSE, { from: 1, to: 0.5, durationMs: 2000 }); // tailwind animate-pulse
});

test('a section shows its preview only until something has arrived', () => {
  assert.equal(sectionState({ hasData: false, pending: true, failed: false }), 'loading');
  // A refresh keeps what is already on screen.
  assert.equal(sectionState({ hasData: true, pending: true, failed: false }), 'ready');
  assert.equal(sectionState({ hasData: false, pending: false, failed: true }), 'error');
  assert.equal(sectionState({ hasData: false, pending: false, failed: false }), 'empty');
});
