// Native Watch logic, ported from pages/watch.tsx. The backend (/api/watch/broadcasts) lists only
// official, free YouTube videos that passed an embed check, so the app shows exactly those rows and
// never guesses a stream. A row that does not match the contract is dropped, not repaired.

const PLAYER_ORIGIN = 'https://legendarypicks.xyz';
const STATUS = ['live', 'upcoming', 'ended'];
const STATUS_COPY = { live: 'Live now', upcoming: 'Upcoming', ended: 'Broadcast ended · replay' };
const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;

// Publisher label for the footnote, by registry source id. Unknown sources say only "Official YouTube".
const SOURCE_LABELS = {
  'fiba-youtube': 'Official FIBA YouTube',
  'pwhl-youtube': 'Official PWHL YouTube',
};

function isBroadcast(row) {
  return !!row && typeof row === 'object'
    && typeof row.id === 'string' && row.id !== ''
    && typeof row.title === 'string' && row.title !== ''
    && typeof row.competition === 'string'
    && typeof row.videoId === 'string' && VIDEO_ID.test(row.videoId)
    && STATUS.includes(row.status)
    && typeof row.checkedAt === 'string' && !Number.isNaN(Date.parse(row.checkedAt));
}

// The payload's broadcasts in server order (newest verification first), valid rows only.
function broadcastsFrom(payload) {
  const rows = Array.isArray(payload?.broadcasts) ? payload.broadcasts : [];
  const seen = new Set();
  return rows.filter(row => {
    if (!isBroadcast(row) || seen.has(row.id)) return false;
    seen.add(row.id);
    return true;
  });
}

function liveCount(broadcasts) {
  return broadcasts.filter(b => b.status === 'live').length;
}

// What the screen shows above the cards: 'error', 'loading', 'empty', or the list.
function watchView({ payload, error }) {
  if (error && !payload) return { kind: 'error' };
  if (!payload) return { kind: 'loading' };
  const broadcasts = broadcastsFrom(payload);
  if (broadcasts.length === 0) return { kind: 'empty' };
  const live = liveCount(broadcasts);
  const upcoming = broadcasts.filter(b => b.status === 'upcoming').length;
  return { kind: 'list', broadcasts, live, upcoming, noneLive: live === 0, note: live === 0 ? noneLiveNote(upcoming) : null };
}

// The line above the cards when nothing is on air, same copy as the website.
function noneLiveNote(upcoming) {
  return upcoming > 0
    ? 'No verified broadcast is live right now. The next ones are below.'
    : 'No verified embeddable broadcast is live right now. Verified completed broadcasts remain available below.';
}

function statusLabel(status) {
  return STATUS_COPY[status] || '';
}

// "Official <publisher> YouTube": the collector's publisher when it sent one, else the registry id.
function sourceLabel(sourceId, publisher) {
  if (typeof publisher === 'string' && publisher.trim()) return `Official ${publisher.trim()} YouTube`;
  return SOURCE_LABELS[sourceId] || 'Official YouTube';
}

// "Starts Sat, Dec 26, 12:45 PM CST" for an upcoming broadcast with a published start, else ''.
function startLabel(broadcast, locale, timeZone) {
  if (broadcast?.status !== 'upcoming' || typeof broadcast.startsAt !== 'string') return '';
  const ms = Date.parse(broadcast.startsAt);
  if (Number.isNaN(ms)) return '';
  return 'Starts ' + new Date(ms).toLocaleString(locale, {
    weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short', timeZone,
  });
}

// "Last verified Aug 21, 2026, 12:00 PM" in the device's own time zone.
function verifiedLabel(checkedAt, locale) {
  const ms = Date.parse(checkedAt);
  if (Number.isNaN(ms)) return '';
  const when = new Date(ms).toLocaleString(locale, {
    month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
  });
  return `Last verified ${when}`;
}

// Same embed the website uses: no related videos from other channels, plays inline on iPhone.
function embedSrc(videoId, origin = PLAYER_ORIGIN) {
  if (!VIDEO_ID.test(String(videoId))) return null;
  return `https://www.youtube.com/embed/${videoId}?rel=0&playsinline=1&origin=${encodeURIComponent(origin)}`;
}

// Two columns from 1024px (the website's lg breakpoint), one below.
function columnsFor(width) {
  return width >= 1024 ? 2 : 1;
}

function escapeAttr(value) {
  return String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
}

// A full-bleed page holding one player, loaded with the legendarypicks.xyz base URL so YouTube
// sees the same embedding site as on the web.
function playerDocument(src, title = '') {
  return `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1"><style>html,body{margin:0;height:100%;background:#000;overflow:hidden}iframe{position:absolute;inset:0;width:100%;height:100%;border:0}</style></head><body><iframe src="${escapeAttr(src)}" title="${escapeAttr(title)}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe></body></html>`;
}

module.exports = {
  PLAYER_ORIGIN,
  STATUS_COPY,
  broadcastsFrom,
  columnsFor,
  embedSrc,
  isBroadcast,
  liveCount,
  noneLiveNote,
  playerDocument,
  sourceLabel,
  startLabel,
  statusLabel,
  verifiedLabel,
  watchView,
};
