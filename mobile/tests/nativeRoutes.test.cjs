const test = require('node:test');
const assert = require('node:assert/strict');
const { ufcTabFor, isNativeBracket } = require('../nativeRoutes.cjs');

test('UFC picks and optimizer URLs map to native tabs', () => {
  assert.equal(ufcTabFor('/leagues/ufc?tab=predict'), 'predict');
  assert.equal(ufcTabFor('https://legendarypicks.xyz/leagues/ufc?tab=optimizer'), 'optimizer');
  assert.equal(ufcTabFor('/leagues/ufc?tab=lineup'), 'lineup');
  assert.equal(ufcTabFor('/leagues/ufc?tab=boards'), 'boards');
});

test('other UFC tabs and other sites stay on the WebView', () => {
  assert.equal(ufcTabFor('/leagues/ufc'), null);
  assert.equal(ufcTabFor('/leagues/ufc?tab=model'), null);
  assert.equal(ufcTabFor('/leagues/nfl?tab=predict'), null);
  assert.equal(ufcTabFor('https://evil.example/leagues/ufc?tab=predict'), null);
});

test('the bracket challenge hub is native; bracket subpages stay on the web', () => {
  assert.equal(isNativeBracket('/brackets'), true);
  assert.equal(isNativeBracket('https://legendarypicks.xyz/brackets'), true);
  assert.equal(isNativeBracket('/brackets/cfp-2026'), false);
  assert.equal(isNativeBracket('https://evil.example/brackets'), false);
});
