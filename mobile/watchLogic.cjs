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
  return { kind: 'list', broadcasts, live, noneLive: live === 0 };
}

function statusLabel(status) {
  return STATUS_COPY[status] || '';
}

function sourceLabel(sourceId) {
  return SOURCE_LABELS[sourceId] || 'Official YouTube';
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

// The Home highlight player: the same page, but built with YouTube's iframe API so the app hears
// an error. 101 and 150 mean the owner turned off playback on other sites; any other code, or
// no player within 20 seconds, counts as a failure that may be retried.
function reelDocument(videoId, title = '') {
  if (!VIDEO_ID.test(String(videoId))) return null;
  const vars = JSON.stringify({ rel: 0, playsinline: 1, autoplay: 1, origin: PLAYER_ORIGIN });
  return `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1"><title>${escapeAttr(title)}</title><style>html,body{margin:0;height:100%;background:#000;overflow:hidden}#p,iframe{position:absolute;inset:0;width:100%;height:100%;border:0}</style></head><body><div id="p"></div><script>
var sent=false;function say(m){if(sent)return;sent=true;window.ReactNativeWebView&&window.ReactNativeWebView.postMessage(JSON.stringify(m));}
var t=setTimeout(function(){say({type:'reel',state:'failed'});},20000);
function onYouTubeIframeAPIReady(){new YT.Player('p',{videoId:'${videoId}',playerVars:${vars},events:{
onStateChange:function(e){if(e.data===1){clearTimeout(t);}},
onError:function(e){clearTimeout(t);say({type:'reel',state:'failed',code:e.data});}}});}
</script><script src="https://www.youtube.com/iframe_api" onerror="say({type:'reel',state:'failed'})"></script></body></html>`;
}

// What a message from reelDocument means: 'refused' (show the publisher link), 'failed' (offer
// Retry and the link) or null for anything else.
function reelFailure(data) {
  let m;
  try { m = typeof data === 'string' ? JSON.parse(data) : data; } catch { return null; }
  if (!m || m.type !== 'reel' || m.state !== 'failed') return null;
  return m.code === 101 || m.code === 150 ? 'refused' : 'failed';
}

module.exports = {
  PLAYER_ORIGIN,
  reelDocument,
  reelFailure,
  STATUS_COPY,
  broadcastsFrom,
  columnsFor,
  embedSrc,
  isBroadcast,
  liveCount,
  playerDocument,
  sourceLabel,
  statusLabel,
  verifiedLabel,
  watchView,
};
