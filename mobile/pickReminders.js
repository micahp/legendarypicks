import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';
import Storage from 'expo-sqlite/kv-store';
import { pickState, teamForSide } from './pickRecord.cjs';

// Opt-in reminders (participatory spec, Notifications): off until the person turns one on, local to
// this phone, no push permission needed to play. Two kinds only: before an open pick locks, and when
// a pick is graded. Nothing else, no urgency copy.
const KEY = 'lp_pick_reminders.v1';
const LEAD_MS = 30 * 60 * 1000;
const DEFAULTS = { beforeLock: false, onResult: false, seen: [], initialized: false };

export function readPrefs() {
  try { return { ...DEFAULTS, ...JSON.parse(Storage.getItemSync(KEY) || '{}') }; }
  catch { return { ...DEFAULTS }; }
}

export async function setPref(name, on) {
  const prefs = { ...readPrefs(), [name]: !!on };
  if (on && Platform.OS !== 'web') {
    const current = await Notifications.getPermissionsAsync().catch(() => null);
    const granted = current?.granted || (await Notifications.requestPermissionsAsync().catch(() => null))?.granted;
    if (!granted) return { ...readPrefs(), denied: true };
  }
  try { Storage.setItemSync(KEY, JSON.stringify(prefs)); } catch { /* keep going on screen */ }
  return prefs;
}

// Called after every reload of the picks. Replaces this app's scheduled lock reminders and announces
// results graded since the last look, if those reminders are on.
export async function syncReminders(picks, now = Date.now()) {
  const prefs = readPrefs();
  if (Platform.OS === 'web') return;
  const scheduled = await Notifications.getAllScheduledNotificationsAsync().catch(() => []);
  for (const n of scheduled) {
    if (n.content?.data?.kind === 'lp-pick-lock') await Notifications.cancelScheduledNotificationAsync(n.identifier).catch(() => {});
  }
  if (prefs.beforeLock) {
    for (const p of picks) {
      if (pickState(p, now) !== 'open' || !p.lockAt || p.lockAt - LEAD_MS <= now) continue;
      await Notifications.scheduleNotificationAsync({
        content: { title: 'Your pick locks in 30 minutes', body: `${p.teamA} at ${p.teamB}: you picked ${teamForSide(p)}.`, data: { kind: 'lp-pick-lock' } },
        trigger: { type: 'date', date: new Date(p.lockAt - LEAD_MS) },
      }).catch(() => {});
    }
  }
  const graded = picks.filter(p => p.result);
  const seen = new Set(prefs.seen);
  if (prefs.onResult && prefs.initialized) {
    for (const p of graded.filter(x => !seen.has(x.key))) {
      await Notifications.scheduleNotificationAsync({
        content: { title: p.result === 'win' ? 'Your pick won' : p.result === 'loss' ? 'Your pick lost' : 'No result on your pick', body: `${teamForSide(p)} · ${p.teamA} at ${p.teamB}`, data: { kind: 'lp-pick-result' } },
        trigger: null,
      }).catch(() => {});
    }
  }
  try { Storage.setItemSync(KEY, JSON.stringify({ ...prefs, initialized: true, seen: graded.map(p => p.key).slice(0, 500) })); } catch { /* fine */ }
}
