// The device side of discovery measurement and activity ranking (MOBILE-ONBOARDING.md, "Learn
// from activity across the app" and "Server agent verification").
//
// - The activity log stays on this phone, one log per guest or signed-in account, so signing out
//   never shows one person's history to another. Clearing it keeps explicit follows.
// - Measurement events go to POST /api/discovery/events in small batches. They carry a typed
//   entity, the surface and, for recommendations, the introduction id, reason code, rank and
//   ranking version. Never a place, school, search text, stake or pick side.
// - A failed write never blocks browsing: events wait in an outbox and are sent later.
import { useEffect, useState } from 'react';
import Storage from 'expo-sqlite/kv-store';
import { requestJson, getJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import { makeEvent, record, scores } from './activity.cjs';
import { armFor, verifyPwhl } from './discovery.cjs';

const OUTBOX = 'discovery.outbox.v1';
const MAX_OUTBOX = 300;
let owner = 'guest';
// Set by the app shell from the saved choices, so screens that do not hold them (Watch, picks)
// still respect "Use my activity" being off.
const prefs = { activityOff: false, arm: null };
export function setActivityPrefs({ activityOff, arm }) { prefs.activityOff = !!activityOff; prefs.arm = arm || null; }
let deviceId = null;
let flushing = false;
const listeners = new Set();

const logKey = () => 'activity.v1.' + owner;
function read(key, fallback) {
  try { return JSON.parse(Storage.getItemSync(key) || 'null') ?? fallback; } catch { return fallback; }
}
function write(key, value) {
  try { Storage.setItemSync(key, JSON.stringify(value)); } catch { /* storage full: measurement is best effort */ }
}

// The account that owns the activity log. AuthContext reports sign-in and sign-out.
export function setOwner(accountId) {
  const next = accountId ? 'account.' + accountId : 'guest';
  if (next === owner) return;
  owner = next;
  listeners.forEach((fn) => fn());
}
export function activityLog() { return read(logKey(), []); }
export function clearActivity() { write(logKey(), []); listeners.forEach((fn) => fn()); }

// Scores for the ranker, recomputed when the log changes (next refresh or visit).
export function useActivity(off) {
  const [value, set] = useState(() => (off ? null : scores(activityLog())));
  useEffect(() => {
    const update = () => set(off ? null : scores(activityLog()));
    update();
    listeners.add(update);
    return () => listeners.delete(update);
  }, [off]);
  return value;
}
export function useArm() {
  const [arm, set] = useState('baseline');
  useEffect(() => { getDeviceId().then((id) => set(armFor(id))).catch(() => {}); }, []);
  return arm;
}

// One deliberate action. Engagement goes to the local log unless activity is off; every event
// also goes to measurement so the 7- and 30-day report sees follows and returns.
export function track(fields, { activityOff = prefs.activityOff, arm = prefs.arm } = {}) {
  const event = makeEvent(fields);
  if (!event) return;
  if (!activityOff && ['open', 'read', 'watch', 'research', 'pick', 'mute', 'less'].includes(event.action)) {
    write(logKey(), record(activityLog(), event));
    listeners.forEach((fn) => fn());
  }
  send({ ...event, arm: arm || null });
}
// Onboarding and session events are measurement only.
export function measure(name, fields = {}) {
  send({ id: fields.id || Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8),
    at: Date.now(), action: name, ...fields });
}
function send(event) {
  const box = read(OUTBOX, []);
  if (!box.some((e) => e.id === event.id)) write(OUTBOX, [...box, event].slice(-MAX_OUTBOX));
  flush();
}
export async function flush() {
  if (flushing) return;
  flushing = true;
  try {
    deviceId = deviceId || await getDeviceId();
    let box = read(OUTBOX, []);
    while (box.length) {
      const batch = box.slice(0, 50);
      await requestJson('/discovery/events', { method: 'POST', headers: { 'X-Device-Id': deviceId }, body: { events: batch } });
      const sent = new Set(batch.map((e) => e.id));
      box = read(OUTBOX, []).filter((e) => !sent.has(e.id));
      write(OUTBOX, box);
    }
  } catch {
    // Offline or not released yet: keep the outbox for the next try.
  } finally {
    flushing = false;
  }
}

// Live checks against Legendary Picks' own PWHL data. Results are kept for the session; a check
// that times out or fails counts as not verified, so nothing unverified is ever shown.
const results = {};
const pending = {};
const TIMEOUT_MS = 4000;
async function runCheck(check) {
  const [kind, ref] = check.split(':');
  const [teamId] = String(ref).split('/');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    if (kind === 'pwhl-team') return verifyPwhl(check, { standings: await getJson('/pwhl/standings', { signal: controller.signal, maxAgeMs: 600000 }) });
    if (kind === 'pwhl-player') return verifyPwhl(check, { roster: await getJson('/pwhl/teams/' + teamId + '/roster', { signal: controller.signal, maxAgeMs: 600000 }) });
    return false;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}
// `revision` changes with every answer. A check that comes back after the answers changed only
// updates the map; what shows is always computed from the current answers.
export function useVerified(checks, revision) {
  const [state, set] = useState({ revision, verified: { ...results } });
  const key = checks.join(',');
  useEffect(() => {
    let active = true;
    set((old) => ({ revision, verified: { ...old.verified, ...results } }));
    for (const check of checks) {
      if (check in results) continue;
      pending[check] = pending[check] || runCheck(check).then((ok) => { results[check] = ok; delete pending[check]; return ok; });
      pending[check].then(() => { if (active) set((old) => ({ revision: old.revision, verified: { ...old.verified, ...results } })); });
    }
    return () => { active = false; };
  }, [key, revision]); // eslint-disable-line react-hooks/exhaustive-deps
  return state.verified;
}
