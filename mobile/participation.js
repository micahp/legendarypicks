import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';

// Participation measurement (participatory spec, Measurement). Fire and forget: a failed send never
// shows and never blocks the app. The server stores a hash of the device id, never the id itself.
const sent = new Set();

export async function logEvent(event, surface, window) {
  try {
    const deviceId = await getDeviceId();
    await requestJson('/participation/events', {
      method: 'POST', headers: { 'X-Device-Id': deviceId },
      body: { event, surface: surface || null, window: window || null },
    });
  } catch { /* measurement is best effort */ }
}

// Once per app session per key, for "seen" events that fire on every render.
export function logOnce(key, event, surface, window) {
  if (sent.has(key)) return;
  sent.add(key);
  logEvent(event, surface, window);
}
