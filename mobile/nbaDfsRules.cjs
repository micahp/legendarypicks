// NBA daily fantasy (DraftKings-style classic) for the app: slots, salary math, slot filling,
// API paths and the shapes the screens read. The server re-checks every rule on save.
const ROUTE = 'NBA daily fantasy';
const SLOTS = Object.freeze(['PG', 'SG', 'SF', 'PF', 'C', 'G', 'F', 'UTIL']);
const LEAVES = Object.freeze(['PG', 'SG', 'SF', 'PF', 'C']);
const ACCEPTS = Object.freeze({
  PG: ['PG'], SG: ['SG'], SF: ['SF'], PF: ['PF'], C: ['C'],
  G: ['PG', 'SG'], F: ['SF', 'PF'], UTIL: LEAVES,
});
const CAP = 50000;
const TABS = Object.freeze(['All', ...SLOTS]);
const STAGES = ['lobby', 'draft', 'contests', 'live', 'rules'];

function route(stage = 'lobby', params = {}) {
  if (!STAGES.includes(stage)) throw Error('Unknown NBA daily fantasy screen');
  return { ...params, type: ROUTE, stage };
}
function previewEnabled(dev, flag) { return dev === true && flag === '1'; }

// --- API -------------------------------------------------------------------------------------------
const SLATES_PATH = '/nba/dfs/slates';
const MY_CONTESTS_PATH = '/nba/dfs/my-contests';
const day = d => { if (!/^\d{4}-\d{2}-\d{2}$/.test(String(d))) throw Error('Bad slate day'); return d; };
const poolPath = d => `/nba/dfs/slates/${day(d)}/pool`;
const entryPath = d => `/nba/dfs/slates/${day(d)}/entry`;
const livePath = d => `/nba/dfs/slates/${day(d)}/live`;
const leaderboardPath = d => `/nba/dfs/slates/${day(d)}/leaderboard`;
const draftKey = d => `nba-dfs-draft.v1.${day(d)}`;

function normalizePool(value) {
  if (!value || !Array.isArray(value.players) || !value.slate) throw Error('Bad pool');
  const players = value.players.map(p => ({ ...p, positions: (p.positions || []).filter(x => LEAVES.includes(x)) }));
  return { ...value, players, byId: new Map(players.map(p => [p.id, p])), cap: value.slate.salary_cap || CAP };
}

// --- slot rules ------------------------------------------------------------------------------------
function canFill(player, slot) {
  return !!player && Array.isArray(player.positions) && player.positions.some(p => (ACCEPTS[slot] || []).includes(p));
}
// DraftKings fills the most specific open slot first: the player's own position, then G or F, then UTIL.
function autoSlot(picks, player) {
  const open = SLOTS.filter(s => picks[s] == null && canFill(player, s));
  return open.sort((a, b) => ACCEPTS[a].length - ACCEPTS[b].length)[0] || null;
}
function salaryUsed(picks, pool) {
  return SLOTS.reduce((sum, s) => sum + (pool.byId.get(picks[s])?.salary || 0), 0);
}
function remaining(picks, pool) { return (pool.cap || CAP) - salaryUsed(picks, pool); }
function openSlots(picks) { return SLOTS.filter(s => picks[s] == null).length; }
function avgRemaining(picks, pool) {
  const open = openSlots(picks);
  return open ? Math.floor(remaining(picks, pool) / open) : 0;
}
function isLocked(player, now = Date.now()) { return !!player && Date.parse(player.start_at) <= now; }
function isOut(player) { return player?.injury?.status === 'Out'; }

// Why a player can't be added now, or null. `locked` holds slots the server has locked (late swap).
function addBlock(picks, player, pool, { slot = null, now = Date.now(), original = {} } = {}) {
  if (!player) return 'Player unavailable on this slate.';
  if (SLOTS.some(s => picks[s] === player.id)) return 'Already in your lineup.';
  if (isLocked(player, now)) return 'His game has started.';
  if (isOut(player)) return 'Out for this game (NBA injury report).';
  const target = slot && picks[slot] == null ? slot : autoSlot(picks, player);
  if (!target) return `No open slot for a ${player.positions.join('/')}.`;
  if (!canFill(player, target)) return `${player.positions.join('/')} can't play ${target}.`;
  const prev = pool.byId.get(original[target]);
  if (prev && isLocked(prev, now)) return `${target} is locked.`;
  const rest = remaining({ ...picks, [target]: null }, pool);
  if (player.salary > rest) return `Over the cap by $${(player.salary - rest).toLocaleString('en-US')}.`;
  return null;
}
function addPlayer(picks, player, pool, opts = {}) {
  const error = addBlock(picks, player, pool, opts);
  if (error) return { picks, error };
  const target = opts.slot && picks[opts.slot] == null ? opts.slot : autoSlot(picks, player);
  return { picks: { ...picks, [target]: player.id }, slot: target, error: null };
}
function removePlayer(picks, slot, pool, { now = Date.now(), original = {} } = {}) {
  const prev = pool.byId.get(original[slot]);
  if (prev && original[slot] === picks[slot] && isLocked(prev, now)) return { picks, error: `${slot} is locked.` };
  const next = { ...picks }; delete next[slot];
  return { picks: next, error: null };
}
function lineupProblem(picks, pool) {
  const missing = SLOTS.filter(s => picks[s] == null);
  if (missing.length) return `Fill ${missing.join(', ')}.`;
  if (remaining(picks, pool) < 0) return 'Over the $50,000 cap.';
  if (new Set(SLOTS.map(s => pool.byId.get(picks[s])?.game_id)).size < 2) return 'Use players from at least two games.';
  return null;
}
function cleanDraft(value, pool) {
  const out = {};
  if (!value || typeof value !== 'object') return out;
  const seen = new Set();
  for (const s of SLOTS) {
    const p = pool.byId.get(value[s]);
    if (p && canFill(p, s) && !seen.has(p.id)) { out[s] = p.id; seen.add(p.id); }
  }
  return out;
}
function filterPlayers(players, tab = 'All', query = '') {
  const q = String(query).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  return players.filter(p => (tab === 'All' || canFill(p, tab)) &&
    `${p.name} ${p.team}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().includes(q));
}

// --- labels ----------------------------------------------------------------------------------------
const money = n => `$${Number(n || 0).toLocaleString('en-US')}`;
const fpts = n => (n == null ? '—' : Number(n).toFixed(2).replace(/\.?0+$/, ''));
function etTime(iso) {
  return new Date(iso).toLocaleTimeString('en-US', { timeZone: 'America/New_York', hour: 'numeric', minute: '2-digit' }) + ' ET';
}
function etDay(iso) {
  const [month, day, year] = new Date(iso).toLocaleDateString('en-US', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }).split('/');
  return `${year}-${month}-${day}`;
}
function dayLabel(d, today) {
  const date = new Date(`${d}T12:00:00Z`);
  const text = date.toLocaleDateString('en-US', { timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric' });
  if (today && d === today) return `Today · ${text}`;
  return text;
}
// My Contests opens on the first tab that has something in it, live contests first.
function contestTab(mine) {
  return ['Live', 'Upcoming', 'Completed'].find(t => mine?.[t.toLowerCase()]?.length) || 'Live';
}
function matchup(p) { return `${p.home ? 'vs' : '@'} ${p.opponent}`; }
const STAT_ORDER = [['PTS', 'PTS'], ['3PM', '3PM'], ['REB', 'REB'], ['AST', 'AST'], ['STL', 'STL'], ['BLK', 'BLK'], ['TO', 'TO']];
function statLine(stats) {
  if (!stats) return '';
  const parts = STAT_ORDER.filter(([k]) => stats[k]).map(([k, label]) => `${stats[k]} ${label}`);
  return parts.length ? parts.join(', ') : '0 PTS';
}
function gameLine(game) {
  if (!game) return '';
  const score = game.away_score != null ? `${game.away_team} ${game.away_score} @ ${game.home_team} ${game.home_score}` : `${game.away_team} @ ${game.home_team}`;
  if (game.state === 'final') return `${score} · Final`;
  if (game.state === 'live') return `${score} · ${game.status || 'Live'}`;
  if (game.state === 'scheduled') return `${game.away_team} @ ${game.home_team} · ${etTime(game.start_at)}`;
  return `${score} · ${game.status || game.state}`;
}
const REASONS = { not_entered: 'Has not checked in yet', inactive_not_listed: 'Inactive', listed_no_stats: 'No stats',
  not_listed: 'Not on the live box score' };
function reasonLabel(code) { return REASONS[code] || (code ? String(code).toLowerCase().replace(/^./, c => c.toUpperCase()) : ''); }
function outWarning(p) { return `${p.name} is Out. ${p.locked ? 'Too late to swap.' : `Swap before ${etTime(p.start_at)}.`}`; }
function ordinal(n) {
  if (!n) return '—';
  const s = ['th', 'st', 'nd', 'rd'], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

module.exports = {
  ROUTE, SLOTS, LEAVES, ACCEPTS, CAP, TABS, route, previewEnabled,
  SLATES_PATH, MY_CONTESTS_PATH, poolPath, entryPath, livePath, leaderboardPath, draftKey, normalizePool,
  canFill, autoSlot, salaryUsed, remaining, openSlots, avgRemaining, isLocked, isOut, addBlock, addPlayer, removePlayer,
  lineupProblem, cleanDraft, filterPlayers, money, fpts, etTime, etDay, dayLabel, contestTab, matchup, statLine, gameLine, reasonLabel, ordinal, outWarning,
};
