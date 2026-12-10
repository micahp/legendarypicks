import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));
const manifest = JSON.parse(fs.readFileSync(path.join(root, 'playbook-evaluation-manifest.json'), 'utf8'));
const round = (value, digits = 3) => Number(value.toFixed(digits));

function analyze(entry) {
  const record = JSON.parse(fs.readFileSync(path.join(root, entry.path), 'utf8'));
  const { roster, frames, stride, hz } = record.trajectory;
  const radiusMeters = { QB: 0.315, RB: 0.306, OL: 0.350, TE: 0.326, WR: 0.302,
    DL: 0.346, LB: 0.322, DB: 0.303 };
  const roleGroup = (slot) => ['LT', 'LG', 'C', 'RG', 'RT'].includes(slot) ? 'OL'
    : ['LDE', 'RDE', 'LDT', 'RDT'].includes(slot) ? 'DL'
      : ['MIKE', 'WILL', 'SAM'].includes(slot) ? 'LB'
        : ['LCB', 'RCB', 'NB', 'SS', 'FS'].includes(slot) ? 'DB' : slot;
  const playerMotion = roster.map((player, index) => {
    let maxSpeed = 0;
    let maxAcceleration = 0;
    let maxTurnRadians = 0;
    let maxAccelerationAt = null;
    let maxAccelerationTransition = null;
    let duplicateTimestampSamples = 0;
    const path = record.native_player_trajectories?.[player.id] ?? [];
    for (let sampleIndex = 0; sampleIndex < path.length; sampleIndex++) {
      const sample = path[sampleIndex];
      maxSpeed = Math.max(maxSpeed, sample.speed);
      if (sampleIndex > 0) {
        const previous = path[sampleIndex - 1];
        const elapsed = sample.t - previous.t;
        if (elapsed <= 0) {
          duplicateTimestampSamples++;
          continue;
        }
        const ax = (sample.vx - previous.vx) / elapsed;
        const ay = (sample.vy - previous.vy) / elapsed;
        const acceleration = Math.hypot(ax, ay);
        if (acceleration > maxAcceleration) {
          maxAccelerationAt = sample.t;
          maxAccelerationTransition = {
            velocityBefore: [round(previous.vx), round(previous.vy)],
            velocityAfter: [round(sample.vx), round(sample.vy)],
            speedBefore: round(previous.speed), speedAfter: round(sample.speed),
            headingBeforeRadians: round(previous.heading), headingAfterRadians: round(sample.heading),
          };
        }
        maxAcceleration = Math.max(maxAcceleration, acceleration);
        const delta = Math.atan2(Math.sin(sample.heading - previous.heading),
          Math.cos(sample.heading - previous.heading));
        maxTurnRadians = Math.max(maxTurnRadians, Math.abs(delta));
      }
    }
    return { id: player.id, maxSpeed: round(maxSpeed), maxAcceleration: round(maxAcceleration),
      maxAccelerationAt, maxAccelerationTransition, maxTurnRadiansPerSample: round(maxTurnRadians),
      nativeSamples: path.length, duplicateTimestampSamples,
      nativeSampleRateHz: path.length > 1 ? round((path.length - 1 - duplicateTimestampSamples)
        / (path.at(-1).t - path[0].t)) : null };
  });
  let closestPair = { distance: Infinity };
  let closePairSamples = 0;
  let overlappingPairSamples = 0;
  for (let frameIndex = 0; frameIndex < frames.length; frameIndex++) {
    const frame = frames[frameIndex];
    for (let left = 0; left < roster.length; left++) {
      for (let right = left + 1; right < roster.length; right++) {
        const leftOffset = left * 6;
        const rightOffset = right * 6;
        const distance = Math.hypot(frame[leftOffset] - frame[rightOffset],
          frame[leftOffset + 1] - frame[rightOffset + 1]);
        if (distance < closestPair.distance) {
          const leftPath = record.native_player_trajectories?.[roster[left].id] ?? [];
          const rightPath = record.native_player_trajectories?.[roster[right].id] ?? [];
          closestPair = { distance, left: roster[left].id, right: roster[right].id,
            t: round(frameIndex / hz), leftEngagedWith: leftPath[frameIndex]?.engaged_with ?? null,
            rightEngagedWith: rightPath[frameIndex]?.engaged_with ?? null };
        }
        if (distance < 0.5) closePairSamples++;
        const leftRole = roster[left].roleKey.split('.').at(-1);
        const rightRole = roster[right].roleKey.split('.').at(-1);
        const requiredDistance = (radiusMeters[roleGroup(leftRole)] + radiusMeters[roleGroup(rightRole)]) / 0.9144;
        if (distance < requiredDistance) overlappingPairSamples++;
      }
    }
  }
  const event = (type) => record.events.filter((item) => item.type === type);
  const throwEvent = event('throw')[0] ?? null;
  const handoff = event('handoff')[0] ?? null;
  const tackle = event('tackle')[0] ?? null;
  const assignmentPlayers = new Set(event('assignment_executed').map((item) => item.player_id));
  const receiverEligibility = entry.family === 'pass'
    ? Object.entries(record.evaluation.input.assignments.offense).map(([slot, task]) => {
      if (task.kind !== 'route') return { slot, eligible: false, reason: `assigned ${task.kind}` };
      const playerId = `O.${slot}`;
      const released = event('protection_release').some((item) => item.player_id === playerId
        && item.t <= (throwEvent?.t ?? Infinity));
      const samples = record.native_player_trajectories[playerId] ?? [];
      const sample = samples.reduce((best, item) => Math.abs(item.t - (throwEvent?.t ?? 0))
        < Math.abs(best.t - (throwEvent?.t ?? 0)) ? item : best, samples[0]);
      if (task.check_release && !released) return { slot, route: task.route, eligible: false,
        reason: 'check-release protection has not been released by throw time' };
      if (sample?.engaged_with) return { slot, route: task.route, eligible: false,
        reason: `engaged with ${sample.engaged_with} at throw time` };
      return { slot, route: task.route, eligible: true, selected: throwEvent?.target_id === playerId,
        routeBreaks: record.events.filter((item) => item.type === 'route_break' && item.player_id === playerId).length,
        reason: throwEvent?.target_id === playerId ? 'selected target'
          : 'eligible route, not selected by the QB progression/read utility' };
    })
    : [];
  return {
    id: entry.id, family: entry.family, concept: entry.concept, seed: entry.seed,
    result: record.result, frameCount: frames.length, frameRateHz: hz, nativeEventCount: record.events.length,
    assignmentsExecuted: assignmentPlayers.size, expectedAssignments: 22,
    timing: { snapReception: event('snap_receive')[0]?.t ?? null, handoff: handoff?.t ?? null,
      throwRelease: throwEvent?.t ?? null, target: throwEvent?.target_id ?? null,
      catch: event('catch')[0]?.t ?? null, tackle: tackle?.t ?? null,
      firstBlockEngagement: event('block_engage')[0]?.t ?? null,
      firstBlockRelease: event('block_release')[0]?.t ?? null,
      firstDefenderShed: event('shed')[0]?.t ?? null },
    receiverEligibility,
    events: Object.fromEntries(['snap','snap_receive','handoff','lane_read','route_break','throw',
      'catch','pass_deflected','interception','block_engage','block_release','shed','tackle_attempt',
      'broken_tackle','fumble','fumble_recovery','whistle'].map((type) => [type, event(type).length])),
    physics: { stride, closestPlayerPair: { ...closestPair, distance: round(closestPair.distance) },
      playerPairSamplesBelowHalfYard: closePairSamples, modeledBodyOverlapSamples: overlappingPairSamples, playerMotion,
      nativeBallSamplesAt30Hz: frames.map((frame, index) => ({ t: index / hz, x: frame[roster.length * 6],
        y: frame[roster.length * 6 + 1], z: frame[roster.length * 6 + 2] })) },
    physicalWarnings: record.diagnostics.physical_warnings,
    reconciliation: record.diagnostics.reconciliation,
  };
}

const analyses = manifest.plays.map(analyze);
fs.writeFileSync(path.join(root, 'playbook-analysis.json'), JSON.stringify({
  schema: 'gridiron.playbook-movement-analysis.v1',
  sourceManifest: 'playbook-evaluation-manifest.json',
  analyses,
}, null, 2));

const runs = analyses.filter((item) => item.family === 'run');
const gains = runs.map((item) => item.result.yards_gained);
const sorted = [...gains].sort((a, b) => a - b);
const median = sorted[Math.floor(sorted.length / 2)];
const summary = {
  passing: analyses.filter((item) => item.family === 'pass').map((item) => ({
    play: item.concept, seed: item.seed, target: item.timing.target,
    routeBreaks: item.events.route_break, result: item.result.event,
    yards: item.result.yards_gained, throwTime: item.timing.throwRelease,
    flightSeconds: item.events.throw ? JSON.parse(fs.readFileSync(path.join(root, manifest.plays.find((row) => row.id === item.id).path), 'utf8')).events.find((row) => row.type === 'throw')?.flight_seconds ?? null : null,
  })),
  rushing: { attempts: runs.length, outcomes: Object.fromEntries([...new Set(runs.map((item) => item.result.event))]
    .map((event) => [event, runs.filter((item) => item.result.event === event).length])),
    yardsSorted: sorted, medianYards: median, meanYards: round(gains.reduce((sum, value) => sum + value, 0) / gains.length),
    behindLine: runs.filter((item) => item.result.yards_gained < 0).length,
    timing: runs.map((item) => ({ seed: item.seed, yards: item.result.yards_gained,
      handoff: item.timing.handoff, firstShed: item.timing.firstDefenderShed, tackle: item.timing.tackle })) },
  execution: { runs: analyses.length, allReconciled: analyses.every((item) => item.reconciliation?.ok),
    allAssignmentsEntered: analyses.every((item) => item.assignmentsExecuted === 22),
    totalFrames: analyses.reduce((sum, item) => sum + item.frameCount, 0),
    allWarnings: analyses.flatMap((item) => item.physicalWarnings ?? []) },
};
console.log(JSON.stringify(summary, null, 2));
