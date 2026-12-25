// Every competition a person can join right now, each with its rules, lock and status, for the Play
// hub. Built from what the API already returned; no network, no React.
const { pickState, lockText } = require('./pickRecord.cjs');

const num = v => (Number.isFinite(Number(v)) && v !== null && v !== '' ? Number(v) : null);
const ms = v => (typeof v === 'number' ? v : Number.isFinite(Date.parse(v)) ? Date.parse(v) : null);

function dayLabel(day, now = Date.now()) {
  if (!day) return '';
  const [y, m, d] = String(day).split('-').map(Number);
  const date = new Date(y, m - 1, d);
  const today = new Date(now);
  const tomorrow = new Date(now + 24 * 3600 * 1000);
  if (date.toDateString() === today.toDateString()) return 'Today';
  if (date.toDateString() === tomorrow.toDateString()) return 'Tomorrow';
  return date.toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' });
}

// NBA daily fantasy slates from /nba/dfs/slates, with this device's results from /nba/dfs/my-contests.
function dfsItems(lobby, contests, now = Date.now()) {
  const mine = new Map();
  for (const bucket of ['upcoming', 'live', 'completed']) {
    for (const c of contests?.[bucket] || []) mine.set(c.day, { ...c, bucket });
  }
  return (lobby?.slates || []).map(slate => {
    const entry = mine.get(slate.day);
    const lockAt = ms(slate.first_lock);
    const games = (slate.games || []).length;
    let status, statusLabel;
    if (slate.state === 'open') {
      status = slate.entry_id ? 'entered' : 'open';
      statusLabel = slate.entry_id ? `Lineup in · ${lockText(lockAt, now)}` : `Open · ${lockText(lockAt, now)}`;
    } else if (slate.state === 'live') {
      status = slate.entry_id ? 'live' : 'locked';
      statusLabel = entry && entry.points != null
        ? `Live · ${entry.points} pts${entry.rank ? ` · ${ordinal(entry.rank)} of ${slate.entries}` : ''}`
        : slate.entry_id ? 'Live' : 'Locked · late swap only for entries';
    } else {
      status = slate.entry_id ? 'final' : 'closed';
      statusLabel = entry && entry.rank ? `Final · ${ordinal(entry.rank)} of ${slate.entries} · ${entry.points} pts` : 'Final';
    }
    return {
      id: 'dfs:' + slate.day, kind: 'dfs', day: slate.day, lockAt, status, statusLabel,
      title: `NBA Daily Fantasy · ${dayLabel(slate.day, now)}`,
      rules: `${games} games · 8 players · $${(num(slate.salary_cap) || 50000).toLocaleString('en-US')} cap · DraftKings scoring`,
      detail: `${slate.entries} ${slate.entries === 1 ? 'entry' : 'entries'}`,
    };
  });
}

function ordinal(n) {
  const s = ['th', 'st', 'nd', 'rd'], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

// Game-winner picks: one item per league slate from /sports/predict, counted against your picks.
function pickItems(slates, picks, now = Date.now()) {
  const byKey = new Map(picks.map(p => [p.key, p]));
  return (slates || []).filter(s => (s.matches || []).length).map(s => {
    const upcoming = s.matches.filter(m => !m.live && !m.finished && m.startTime > now);
    const picked = s.matches.filter(m => byKey.has(m.matchKey)).length;
    const lockAt = upcoming.length ? Math.min(...upcoming.map(m => m.startTime)) : null;
    const status = upcoming.length ? (picked ? 'entered' : 'open') : 'locked';
    return {
      id: 'picks:' + s.league, kind: 'picks', league: s.league, lockAt, status,
      title: `${s.label} winners`,
      rules: 'Pick the winner of each game · each pick locks at its tip · graded after the final',
      statusLabel: upcoming.length
        ? `${picked} of ${s.matches.length} picked · first ${lockText(lockAt, now).replace(/^Locks/, 'locks')}`
        : `${picked} of ${s.matches.length} picked · all games started`,
      matches: s.matches,
    };
  });
}

const ORDER = { live: 0, open: 1, entered: 2, locked: 3, final: 4, closed: 5 };

function competitions({ lobby, contests, slates, picks = [], extras = [], now = Date.now() }) {
  return [...dfsItems(lobby, contests, now), ...pickItems(slates, picks, now), ...extras]
    .sort((a, b) => (ORDER[a.status] ?? 9) - (ORDER[b.status] ?? 9) || (a.lockAt || Infinity) - (b.lockAt || Infinity));
}

// Live picks and how many of them are ahead, for Home and Play.
function livePicks(picks, now = Date.now()) {
  const live = picks.filter(p => pickState(p, now) === 'live' && p.scoreA !== null && p.scoreB !== null);
  const ahead = live.filter(p => (p.side === 'A' && p.scoreA > p.scoreB) || (p.side === 'B' && p.scoreB > p.scoreA));
  return { live, ahead };
}

module.exports = { competitions, dfsItems, pickItems, livePicks, dayLabel, ordinal };
