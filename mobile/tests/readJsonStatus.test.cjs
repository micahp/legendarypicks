const test = require('node:test');
const assert = require('node:assert/strict');
const { readJson } = require('../apiClient.cjs');

const response = (status, body) => ({
  ok: status >= 200 && status < 300,
  status,
  headers: { get: () => null },
  json: async () => body,
});

test('readJson keeps the HTTP status on a 404 so screens can show "not available"', async () => {
  const fetcher = async () => response(404, { detail: 'Not Found' });
  await assert.rejects(readJson('/brackets/cfp-2026', fetcher), error => {
    assert.equal(error.status, 404);
    return true;
  });
});

test('readJson returns the body on success', async () => {
  const fetcher = async () => response(200, { ok: true });
  assert.deepEqual(await readJson('/news', fetcher), { ok: true });
});
