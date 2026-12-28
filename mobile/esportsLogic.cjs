// Live watch logic for native Esports, ported from pages/esports.tsx so the app decides which
// broadcast is on air, which is starting, and which is Up Next the same way the web page does.

// Host the players are embedded under. Twitch refuses to embed unless `parent` is the hosting site.
const PARENT_HOST = 'legendarypicks.xyz';

// A scheduled fixture can legitimately lag its listed start while the desk is still talking. These
// windows decide only whether a CONFIRMED-ONLINE broadcast gets a card; they never create a live
// match, a score or a result.
const PREGAME_LEAD_MS = 90 * 60 * 1000;
const SCHEDULE_LAG_MS = 6 * 60 * 60 * 1000;
const MAX_SEQUENCE_MS = 12 * 60 * 60 * 1000;

function embedSrcFor(s, parentHost = PARENT_HOST) {
  if (!s || s.online === false) return null; // never embed a positively-dark channel
  if (s.platform === 'youtube' && s.embedUrl) return `${s.embedUrl}${s.embedUrl.includes('?') ? '&' : '?'}autoplay=1&mute=1`;
  if (s.platform === 'kick' && s.channel) return `https://player.kick.com/${s.channel}?muted=false`;
  if (s.platform === 'twitch' && s.channel) return `https://player.twitch.tv/?channel=${s.channel}&parent=${encodeURIComponent(parentHost)}&muted=false`;
  return null;
}

function liveMatchKey(m) {
  return m.psId != null ? `ps:${m.psId}` : `${m.title}|${m.teamA}|${m.teamB}|${m.startTime ?? 'unknown'}`;
}

// A "stream" is one continuous broadcast carrying a sequence of matches. Its identity is the backend
// streamKey, or a key derived from the live watch link when the backend did not supply one.
function streamKeyOf(m) {
  if (m.streamKey) return m.streamKey;
  const w = m.watch;
  if (!w) return null;
  if (w.platform === 'youtube') {
    const id = (w.embedUrl || w.url || '').match(/(?:embed\/|watch\?v=|live\/|youtu\.be\/)([A-Za-z0-9_-]{6,})/)?.[1];
    return id ? `yt:${id}` : null;
  }
  if ((w.platform === 'twitch' || w.platform === 'kick') && w.channel) return `${w.platform}:${w.channel}`;
  return null;
}

function isEmbeddableWatch(w) {
  if (!w || w.online === false) return false;
  if (w.platform === 'youtube') return !!w.embedUrl;
  if (w.platform === 'twitch' || w.platform === 'kick') return !!w.channel;
  return false;
}

function hasConfirmedOnlineWatch(w) {
  if (!w) return false;
  return [w, ...(w.alternates || [])].some(source => source.online === true && isEmbeddableWatch(source));
}

function broadcastIdentityOf(m) {
  const streamKey = streamKeyOf(m);
  // event:<id> only says games share a series, not a broadcast. Without both identities, leave the match raw.
  if (!streamKey || streamKey.startsWith('event:') || m.eventId == null) return null;
  return `${streamKey}::ev:${m.eventId}`;
}

// Builds one card per broadcast: live, gap (FINAL held in place with Up Next), or starting.
function buildBroadcastViews(slate, liveMatches, now) {
  const groups = new Map();
  for (const m of slate) {
    const key = broadcastIdentityOf(m);
    if (!key) continue;
    const group = groups.get(key) ?? { key, matches: [], prominence: 0 };
    group.matches.push(m);
    group.prominence = Math.max(group.prominence, m.prominence ?? 0);
    groups.set(key, group);
  }

  const views = [];
  const representedLive = new Set();
  for (const group of groups.values()) {
    const ordered = [...group.matches].sort((a, b) => (a.startTime ?? Infinity) - (b.startTime ?? Infinity));
    const live = ordered.filter(m => m.live).sort((a, b) => (b.startTime ?? -Infinity) - (a.startTime ?? -Infinity))[0];
    const next = ordered.find(m => !m.live && !m.finished);
    const previous = next
      ? ordered
          .filter(m => m.finished && (next.startTime == null || (m.startTime ?? -Infinity) <= next.startTime))
          .sort((a, b) => (b.startTime ?? -Infinity) - (a.startTime ?? -Infinity))[0]
      : undefined;
    const source = [live, next, ...ordered].find(m => m && hasConfirmedOnlineWatch(m.watch));

    if (live) {
      representedLive.add(liveMatchKey(live));
      views.push({ key: group.key, match: live, state: 'live', upNext: null, watch: source?.watch ?? live.watch, prominence: group.prominence });
      continue;
    }
    if (!next || !source || next.startTime == null) continue;

    const untilStart = next.startTime - now;
    const sinceStart = now - next.startTime;
    if (untilStart <= 0 && sinceStart <= SCHEDULE_LAG_MS) {
      views.push({ key: group.key, match: next, state: 'starting', upNext: null, watch: source.watch, prominence: group.prominence });
      continue;
    }

    const sequenceGap = previous?.startTime == null ? Infinity : next.startTime - previous.startTime;
    if (previous && sequenceGap >= 0 && sequenceGap <= MAX_SEQUENCE_MS) {
      views.push({ key: group.key, match: previous, state: 'gap', upNext: next, watch: source.watch, prominence: group.prominence });
      continue;
    }

    // Before the first game there is no FINAL to hold, so show the fixture as Starting soon, but only near its start.
    if (untilStart > 0 && untilStart <= PREGAME_LEAD_MS) {
      views.push({ key: group.key, match: next, state: 'starting', upNext: null, watch: source.watch, prominence: group.prominence });
    }
  }

  // A provider-live match is never dropped just because it has no stable broadcast identity.
  for (const m of liveMatches) {
    const matchKey = liveMatchKey(m);
    if (representedLive.has(matchKey)) continue;
    views.push({ key: `match:${matchKey}`, match: m, state: 'live', upNext: null, watch: m.watch, prominence: m.prominence ?? 0 });
  }

  const stateRank = { live: 2, gap: 1, starting: 0 };
  // Rank on the stream about to be shown (its language), not the group's max prominence.
  const langRank = v => (v.watch?.language && v.watch.language !== 'en') ? 1 : 0;
  // Watchable beats unwatchable; then viewer count (unknown ranks lowest); prominence breaks ties.
  const viewerRank = v => v.watch?.viewers ?? -1;
  return views.sort((a, b) => (
    Number(isEmbeddableWatch(b.watch)) - Number(isEmbeddableWatch(a.watch))
    || langRank(a) - langRank(b)
    || viewerRank(b) - viewerRank(a)
    || b.prominence - a.prominence
    || stateRank[b.state] - stateRank[a.state]
    || (a.match.startTime ?? Infinity) - (b.match.startTime ?? Infinity)
  ));
}

// Sources that can play on this device, one per platform, in the order the backend ranked them.
function playableSources(watch) {
  const seen = new Set();
  const out = [];
  for (const s of watch ? [watch, ...(watch.alternates || [])] : []) {
    if (!s || seen.has(s.platform)) continue;
    const src = embedSrcFor(s);
    if (src) { out.push({ platform: s.platform, src }); seen.add(s.platform); }
  }
  return out;
}

// mm:ss (or h:mm:ss) until a start time: the Up Next countdown.
function fmtCountdown(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const pad = n => String(n).padStart(2, '0');
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${m}:${pad(sec)}`;
}

// Compact viewer count (38K, 1.2M), matching the web's "38K watching".
function fmtViewers(n) {
  const scaled = n >= 1e6 ? [n / 1e6, 'M'] : n >= 1e3 ? [n / 1e3, 'K'] : [n, ''];
  return `${Number(scaled[0].toFixed(1))}${scaled[1]}`;
}

function watchLabel(platform) {
  return platform === 'twitch' ? 'twitch' : platform === 'kick' ? 'kick' : platform === 'youtube' ? 'youtube' : 'watch';
}

function escapeAttr(value) {
  return String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;');
}

// A full-bleed page holding one player, loaded with the legendarypicks.xyz base URL so the
// embedded player sees the expected parent site.
function playerDocument(src) {
  return `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1"><style>html,body{margin:0;height:100%;background:#000;overflow:hidden}iframe{position:absolute;inset:0;width:100%;height:100%;border:0}</style></head><body><iframe src="${escapeAttr(src)}" allow="autoplay; fullscreen" allowfullscreen></iframe></body></html>`;
}

// Schedule & Results, ported from UpcomingSlate. Days use the device's local calendar.
function localDateKey(ms) {
  if (!ms) return '9999-99-99';
  const d = new Date(ms);
  const mo = String(d.getMonth() + 1).padStart(2, '0');
  const da = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${mo}-${da}`;
}

function groupTime(m) {
  return m.finished ? (m.endTime ?? m.startTime) : m.startTime;
}

function dayLabel(ms, now = Date.now()) {
  if (!ms) return '';
  const d = new Date(ms);
  const today = new Date(now);
  const tom = new Date(today); tom.setDate(today.getDate() + 1);
  const yest = new Date(today); yest.setDate(today.getDate() - 1);
  const same = (a, b) => a.toDateString() === b.toDateString();
  if (same(d, today)) return 'Today';
  if (same(d, tom)) return 'Tomorrow';
  if (same(d, yest)) return 'Yesterday';
  return d.toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' });
}

// One bucket per local calendar day. dir 'asc' = scheduled (Today first); 'desc' = results (latest first).
function groupByLocalDay(list, dir = 'asc', now = Date.now()) {
  const byKey = new Map();
  for (const m of list) {
    const k = localDateKey(groupTime(m));
    if (!byKey.has(k)) byKey.set(k, []);
    byKey.get(k).push(m);
  }
  const entries = Array.from(byKey.entries()).sort(([a], [b]) => (dir === 'asc' ? a.localeCompare(b) : b.localeCompare(a)));
  return entries.map(([, ms]) => ({ label: dayLabel(groupTime(ms[0]), now), matches: ms }));
}

// Scheduled = not live and not finished, soonest first. Results = finished, most recent first.
// Live matches are excluded here because they are already on the live board.
function splitSchedule(matches) {
  const results = matches.filter(m => m.finished).sort((a, b) => (b.startTime || 0) - (a.startTime || 0));
  const scheduled = matches.filter(m => !m.finished && !m.live).sort((a, b) => (a.startTime || 0) - (b.startTime || 0));
  return { scheduled, results };
}

function clockLabel(ms) {
  if (!ms) return '';
  return new Date(ms).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}

module.exports = {
  localDateKey,
  groupTime,
  dayLabel,
  groupByLocalDay,
  splitSchedule,
  clockLabel,
  PARENT_HOST,
  embedSrcFor,
  liveMatchKey,
  streamKeyOf,
  isEmbeddableWatch,
  hasConfirmedOnlineWatch,
  buildBroadcastViews,
  playableSources,
  fmtCountdown,
  fmtViewers,
  watchLabel,
  playerDocument,
};
