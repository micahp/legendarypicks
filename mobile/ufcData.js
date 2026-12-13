import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import { selectNextDraftKingsSlate } from './ufcOptimizer.cjs';

// Shared reads and writes for the UFC card, used by Home and the lineup screen.
// The picks screen keeps its own copy of the same calls.

// The next card and this device's picks. A picks failure doesn't hide the card.
export async function loadCard(signal) {
  const deviceId = await getDeviceId();
  const [upcoming, mine] = await Promise.all([
    requestJson('/ufc/upcoming', { signal }),
    requestJson('/ufc/picks/me', { headers: { 'X-Device-Id': deviceId }, signal }).catch(() => null),
  ]);
  return {
    fights: Array.isArray(upcoming?.fights) ? upcoming.fights : [],
    picks: Array.isArray(mine?.picks) ? mine.picks : [],
    picksFailed: !mine,
  };
}

export async function savePick(fightKey, side, method = null) {
  const deviceId = await getDeviceId();
  await requestJson('/ufc/picks', { method: 'POST', headers: { 'X-Device-Id': deviceId }, body: { fightKey, side, method } });
}

export function loadCrowd(fightKey, signal) {
  return requestJson('/ufc/crowd?fightKey=' + encodeURIComponent(fightKey), { signal });
}

// The published DraftKings pool for the next lock, or null when none is published.
export async function loadPool(signal) {
  const data = await requestJson('/ufc/draftkings-pool', { signal });
  return data?.slate ? selectNextDraftKingsSlate([data.slate]) : null;
}
