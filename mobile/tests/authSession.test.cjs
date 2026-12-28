const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createAuth, SESSION_KEY, PUSH_KEY } = require('../authSession.cjs');

function fakeStorage(initial = {}, { failRead = false } = {}) {
  const data = { ...initial };
  return {
    data,
    async getItemAsync(k) { if (failRead) throw new Error('no keychain'); return data[k] ?? null; },
    async setItemAsync(k, v) { data[k] = v; },
    async deleteItemAsync(k) { delete data[k]; },
  };
}
const httpError = (status, message = 'HTTP ' + status) => Object.assign(new Error(message), { status });

function fakeServer(routes) {
  const calls = [];
  const request = async (p, opts) => {
    calls.push({ path: p, method: opts.method, auth: opts.headers.Authorization || null, body: opts.body });
    const handler = routes[opts.method + ' ' + p];
    if (!handler) throw httpError(404);
    return handler(opts);
  };
  return { calls, request };
}

test('the existing session key is kept so signed-in users stay signed in', () => {
  assert.equal(SESSION_KEY, 'lp_competition_session');
  assert.equal(PUSH_KEY, 'lp_push_token');
});

test('init with a stored session loads the account', async () => {
  const storage = fakeStorage({ [SESSION_KEY]: 'tok' });
  const srv = fakeServer({ 'GET /compete/me': () => ({ id: 'u1', name: 'Ann' }) });
  const auth = createAuth({ storage, request: srv.request });
  const seen = [];
  auth.subscribe(s => seen.push(s.status));
  await auth.init();
  assert.equal(auth.getState().status, 'signedIn');
  assert.deepEqual(auth.getState().me, { id: 'u1', name: 'Ann' });
  assert.equal(srv.calls[0].auth, 'Bearer tok');
  assert.deepEqual(seen, ['loading', 'signedIn']);
});

test('init with no session is signed out, and a keychain failure says so', async () => {
  const a = createAuth({ storage: fakeStorage(), request: fakeServer({}).request });
  await a.init();
  assert.equal(a.getState().status, 'signedOut');
  const b = createAuth({ storage: fakeStorage({}, { failRead: true }), request: fakeServer({}).request });
  await b.init();
  assert.equal(b.getState().status, 'signedOut');
  assert.match(b.getState().error, /unavailable/);
});

test('an expired session is cleared from storage', async () => {
  const storage = fakeStorage({ [SESSION_KEY]: 'old' });
  const auth = createAuth({ storage, request: fakeServer({ 'GET /compete/me': () => { throw httpError(401); } }).request });
  await auth.init();
  assert.equal(auth.getState().status, 'signedOut');
  assert.equal(storage.data[SESSION_KEY], undefined);
  assert.match(auth.getState().error, /expired/);
});

test('a server error keeps the session and offers a retry', async () => {
  let fail = true;
  const storage = fakeStorage({ [SESSION_KEY]: 'tok' });
  const auth = createAuth({ storage, request: fakeServer({
    'GET /compete/me': () => { if (fail) throw httpError(503, 'Down'); return { id: 'u1', name: 'Ann' }; },
  }).request });
  await auth.init();
  assert.equal(auth.getState().status, 'error');
  assert.equal(storage.data[SESSION_KEY], 'tok');
  fail = false;
  await auth.retry();
  assert.equal(auth.getState().status, 'signedIn');
});

test('verify stores the session and loads the account', async () => {
  const storage = fakeStorage();
  const srv = fakeServer({
    'POST /compete/auth/start': () => ({ challenge: 'c1' }),
    'POST /compete/auth/verify': () => ({ token: 'new' }),
    'GET /compete/me': () => ({ id: 'u2', name: 'Player' }),
  });
  const auth = createAuth({ storage, request: srv.request });
  await auth.init();
  const challenge = await auth.start('email', ' a@b.co ');
  assert.equal(challenge, 'c1');
  assert.equal(srv.calls[0].auth, null);
  assert.deepEqual(srv.calls[0].body, { kind: 'email', value: 'a@b.co' });
  await auth.verify('email', 'a@b.co', 'c1', '123456');
  assert.equal(storage.data[SESSION_KEY], 'new');
  assert.equal(auth.getState().status, 'signedIn');
  assert.equal(srv.calls.at(-1).auth, 'Bearer new');
});

test('a 401 on any signed-in call ends the session for every screen', async () => {
  const storage = fakeStorage({ [SESSION_KEY]: 'tok' });
  const auth = createAuth({ storage, request: fakeServer({
    'GET /compete/me': () => ({ id: 'u1', name: 'Ann' }),
    'GET /compete/bracket': () => { throw httpError(401); },
  }).request });
  await auth.init();
  await assert.rejects(auth.call('/bracket'));
  assert.equal(auth.getState().status, 'signedOut');
  assert.equal(storage.data[SESSION_KEY], undefined);
});

test('sign out removes the push token on the server, then clears the session', async () => {
  const storage = fakeStorage({ [SESSION_KEY]: 'tok', [PUSH_KEY]: 'push1' });
  const srv = fakeServer({
    'GET /compete/me': () => ({ id: 'u1', name: 'Ann' }),
    'DELETE /compete/push': () => ({ ok: true }),
    'POST /compete/auth/logout': () => ({ ok: true }),
  });
  const auth = createAuth({ storage, request: srv.request });
  await auth.init();
  await auth.signOut();
  assert.deepEqual(srv.calls.slice(1).map(c => c.method + ' ' + c.path), ['DELETE /compete/push', 'POST /compete/auth/logout']);
  assert.deepEqual(storage.data, {});
  assert.equal(auth.getState().status, 'signedOut');
});

test('a failed delete keeps the account signed in', async () => {
  const storage = fakeStorage({ [SESSION_KEY]: 'tok' });
  const auth = createAuth({ storage, request: fakeServer({
    'GET /compete/me': () => ({ id: 'u1', name: 'Ann' }),
    'DELETE /compete/me': () => { throw httpError(500, 'Server error'); },
  }).request });
  await auth.init();
  await assert.rejects(auth.signOut({ remove: true }), /Server error/);
  assert.equal(auth.getState().status, 'signedIn');
  assert.equal(storage.data[SESSION_KEY], 'tok');
});

test('rename updates the shared account name', async () => {
  const auth = createAuth({ storage: fakeStorage({ [SESSION_KEY]: 'tok' }), request: fakeServer({
    'GET /compete/me': () => ({ id: 'u1', name: 'Player' }),
    'PATCH /compete/me': ({ body }) => ({ name: body.name }),
  }).request });
  await auth.init();
  await auth.rename(' Ann ');
  assert.equal(auth.getState().me.name, 'Ann');
});

test('screens read the shared session, not their own', () => {
  const read = f => fs.readFileSync(path.join(__dirname, '..', f), 'utf8');
  const panel = read('CompetitionPanel.js');
  assert.match(panel, /useAuth\(\)/);
  assert.doesNotMatch(panel, /lp_competition_session|auth\/verify|requestJson/);
  const shell = read('Mobile.js');
  assert.match(shell, /<AuthProvider>/);
  assert.match(shell, /<AccountPanel \/>/);
});
