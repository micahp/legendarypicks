const test = require('node:test');
const assert = require('node:assert/strict');
const { nativePathFor } = require('../nativeRoutes.cjs');

test('website links to native screens open the native path', () => {
  assert.equal(nativePathFor('https://legendarypicks.xyz/predict'), '/predict');
  assert.equal(nativePathFor('https://legendarypicks.xyz/esports'), '/esports');
  assert.equal(nativePathFor('https://legendarypicks.xyz/watch'), '/watch');
  assert.equal(nativePathFor('https://legendarypicks.xyz/scores/'), '/scores');
  assert.equal(nativePathFor('https://legendarypicks.xyz/brackets'), '/brackets');
  assert.equal(nativePathFor('/props'), '/props');
});

test('game links open native game detail', () => {
  assert.equal(nativePathFor('https://legendarypicks.xyz/game/nfl/401772510'), '/game/nfl/401772510');
});

test('UFC picks and optimizer tabs open the native UFC screen', () => {
  assert.equal(nativePathFor('https://legendarypicks.xyz/leagues/ufc?tab=predict'), '/leagues/ufc?tab=predict');
  assert.equal(nativePathFor('https://legendarypicks.xyz/leagues/ufc?tab=optimizer'), '/leagues/ufc?tab=optimizer');
  assert.equal(nativePathFor('https://legendarypicks.xyz/leagues/ufc'), null);
});

test('other website pages and other origins stay in the WebView', () => {
  assert.equal(nativePathFor('https://legendarypicks.xyz/brackets/cfp-2026'), null);
  assert.equal(nativePathFor('https://legendarypicks.xyz/player/123'), null);
  assert.equal(nativePathFor('https://example.com/predict'), null);
  assert.equal(nativePathFor('https://legendarypicks.xyz/game/cricket/1'), null);
});
