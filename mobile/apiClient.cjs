const DEFAULT_API_BASE = 'https://legendarypicks.xyz/api';
function resolveApiBase(value) {
  if (value === undefined || value === '') return DEFAULT_API_BASE;
  if (typeof value !== 'string') return null;
  const match = /^https:\/\/([a-z0-9.-]+)(?:\/api)?\/?$/i.exec(value);
  if (!match || match[0] !== value || !match[1].includes('.') || match[1].split('.').some(x => !x || x.startsWith('-') || x.endsWith('-'))) return null;
  return 'https://' + match[1].toLowerCase() + '/api';
}
const API_BASE = resolveApiBase(process.env.EXPO_PUBLIC_LP_API_BASE);

const cache = new Map();
const MAX_CACHE_ENTRIES = 64;

// The signed-in account's session, set by AuthProvider. Sent with GET requests so an account
// with Legendary Pro (bought on the web) gets full prop history in the app. Cached responses are
// kept per session, so signing in or out never serves the other state's history.
let authToken = null;
function setAuthToken(token) {
  if (token !== authToken) cache.clear();
  authToken = token || null;
}

async function readJson(path, fetcher = fetch, parentSignal) {
  if (!API_BASE) throw new Error('Invalid API base. Set EXPO_PUBLIC_LP_API_BASE to an HTTPS /api URL.');
  if (!path.startsWith('/') || path.startsWith('//')) throw new Error('Invalid API path');
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (parentSignal?.aborted) abort();
  else parentSignal?.addEventListener('abort', abort, {once:true});
  const timer = setTimeout(abort, 12000);
  try {
    const headers = {Accept:'application/json'};
    if (authToken) headers.Authorization = 'Bearer ' + authToken;
    const response = await fetcher(API_BASE + path, {method:'GET',headers,signal:controller.signal});
    if (!response.ok) {
      const error = new Error('HTTP ' + response.status);
      error.status = response.status;
      throw error;
    }
    if (response.headers?.get('x-lp-data-source') === 'unavailable') throw new Error('Source unavailable');
    return await response.json();
  } finally {
    clearTimeout(timer);
    parentSignal?.removeEventListener('abort',abort);
  }
}

async function getJson(path, { signal, maxAgeMs = 0 } = {}) {
  if (signal?.aborted) throw new Error('Request canceled');
  const entry = cache.get(path);
  if (maxAgeMs > 0 && entry && Date.now() - entry.receivedAt < maxAgeMs) {
    return entry.value;
  }
  const value = await readJson(path, fetch, signal);
  if (signal?.aborted) throw new Error('Request canceled');
  cache.delete(path);
  cache.set(path, { value, receivedAt: Date.now() });
  if (cache.size > MAX_CACHE_ENTRIES) cache.delete(cache.keys().next().value);
  return value;
}

// Request with a body or extra headers (UFC picks need POST and X-Device-Id).
// Not cached: writes and per-device reads must always hit the server.
async function requestJson(path, { method = 'GET', body, headers = {}, signal } = {}) {
  if (!API_BASE) throw new Error('Invalid API base. Set EXPO_PUBLIC_LP_API_BASE to an HTTPS /api URL.');
  if (!path.startsWith('/') || path.startsWith('//')) throw new Error('Invalid API path');
  if (signal?.aborted) throw new Error('Request canceled');
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, {once:true});
  const timer = setTimeout(abort, 12000);
  const init = {method, headers:{Accept:'application/json', ...headers}, signal:controller.signal};
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  try {
    const response = await fetch(API_BASE + path, init);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = data && data.detail && typeof data.detail === 'object' ? data.detail : null;
      const message = data && (typeof data.error === 'string' ? data.error : typeof data.detail === 'string' ? data.detail
        : detail && typeof detail.message === 'string' ? detail.message : null);
      const error = new Error(message || 'HTTP ' + response.status);
      error.status = response.status;
      if (detail && typeof detail.code === 'string') error.code = detail.code;
      throw error;
    }
    return data;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
  }
}

module.exports = { API_BASE, resolveApiBase, readJson, getJson, requestJson, setAuthToken };
