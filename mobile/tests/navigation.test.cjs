const { test } = require('node:test');
const assert = require('node:assert/strict');
const { HOME, classifyUrl, classifyNavigation } = require('../navigation.cjs');

test('first-party routes stay in the wrapper', () => {
  for (const path of ['', 'scores', 'props', 'leagues', 'news', 'esports', 'predict', 'brackets', 'player/123?league=ufc#stats']) {
    assert.equal(classifyUrl(HOME + path), 'internal');
  }
  assert.equal(classifyUrl('https://www.legendarypicks.xyz/'), 'internal');
});

test('external hosts and insecure or nonstandard first-party origins stay outside', () => {
  for (const url of ['https://example.com/news', 'https://legendarypicks.xyz.evil.example/',
    'http://legendarypicks.xyz/', 'https://legendarypicks.xyz:8443/',
    'https://evil.example/legendarypicks.xyz']) assert.equal(classifyUrl(url), 'external');
});

test('unsupported schemes and credentials are blocked', () => {
  for (const url of ['javascript:alert(1)', 'file:///etc/passwd', 'data:text/html,hello',
    'intent://example.com', 'https://legendarypicks.xyz@evil.example/',
    'https://evil.example@legendarypicks.xyz/', 'https://legendarypicks.xyz\\evil.example/',
    'https:// legendarypicks.xyz/', undefined]) assert.equal(classifyUrl(url), 'block');
});

test('external media subframes can load without opening a browser', () => {
  assert.equal(classifyNavigation({ url: 'https://www.youtube.com/embed/example', isTopFrame: false }), 'allow');
  assert.equal(classifyNavigation({ url: 'about:blank', isTopFrame: false }), 'allow');
  assert.equal(classifyNavigation({ url: 'file:///etc/passwd', isTopFrame: false }), 'block');
  assert.equal(classifyNavigation({ url: 'https://example.com/', isTopFrame: true }), 'external');
  assert.equal(classifyNavigation({ url: 'https://example.com/' }), 'external');
});
