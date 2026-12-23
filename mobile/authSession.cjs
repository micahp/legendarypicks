// One account session for the whole app. Profile, brackets and future
// contests read the same state, so sign-in no longer lives inside one screen.
// The storage key is unchanged, so people already signed in stay signed in.
const SESSION_KEY = 'lp_competition_session';
const PUSH_KEY = 'lp_push_token';
const AUTH_BASE = '/compete';

function createAuth({ storage, request }) {
  let state = { status: 'loading', token: null, me: null, error: '' };
  const listeners = new Set();
  const set = change => {
    state = { ...state, ...change };
    listeners.forEach(fn => fn(state));
  };

  const clearLocal = async error => {
    await storage.deleteItemAsync(SESSION_KEY).catch(() => {});
    set({ status: 'signedOut', token: null, me: null, error });
  };

  // Every signed-in request goes through here. A 401 on the current session
  // ends it once, for every screen.
  async function call(path, method = 'GET', body, token = state.token) {
    try {
      return await request(AUTH_BASE + path, { method, body, headers: token ? { Authorization: 'Bearer ' + token } : {} });
    } catch (e) {
      if (e.status === 401 && token && token === state.token) await clearLocal('Session expired. Sign in again.');
      throw e;
    }
  }

  async function loadMe(token) {
    try {
      const me = await call('/me', 'GET', undefined, token);
      if (state.token !== token) return;
      set({ status: 'signedIn', me, error: '' });
    } catch (e) {
      if (state.token !== token) return;
      if (e.status !== 401) set({ status: 'error', error: e.message || 'Could not load your account.' });
    }
  }

  async function init() {
    let token;
    try { token = await storage.getItemAsync(SESSION_KEY); }
    catch { set({ status: 'signedOut', error: 'Secure session storage is unavailable.' }); return; }
    if (!token) { set({ status: 'signedOut' }); return; }
    set({ token, status: 'loading', error: '' });
    await loadMe(token);
  }

  async function start(kind, value) {
    const r = await call('/auth/start', 'POST', { kind, value: value.trim() }, null);
    return r.challenge;
  }

  async function verify(kind, value, challenge, code) {
    const r = await call('/auth/verify', 'POST', { kind, value: value.trim(), challenge, code }, null);
    await storage.setItemAsync(SESSION_KEY, r.token);
    set({ token: r.token, status: 'loading', me: null, error: '' });
    await loadMe(r.token);
  }

  // A session the server already ended (401) is cleared here too.
  // Any other failure leaves the account signed in and throws.
  async function signOut({ remove = false } = {}) {
    if (state.token) {
      const push = await storage.getItemAsync(PUSH_KEY).catch(() => null);
      try {
        if (push && !remove) await call('/push', 'DELETE', { token: push });
        await call(remove ? '/me' : '/auth/logout', remove ? 'DELETE' : 'POST');
      } catch (e) {
        if (e.status !== 401) throw e;
      }
    }
    await storage.deleteItemAsync(PUSH_KEY).catch(() => {});
    await clearLocal(remove ? 'Account deleted.' : 'Signed out.');
  }

  async function rename(name) {
    const r = await call('/me', 'PATCH', { name: name.trim() });
    set({ me: { ...state.me, name: r.name } });
    return r.name;
  }

  function retry() {
    if (!state.token) return Promise.resolve();
    set({ status: 'loading', error: '' });
    return loadMe(state.token);
  }

  return {
    getState: () => state,
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    init, start, verify, signOut, rename, retry, call,
  };
}

module.exports = { SESSION_KEY, PUSH_KEY, AUTH_BASE, createAuth };
