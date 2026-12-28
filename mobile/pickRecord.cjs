// One record for every pick a person makes: game winners (Scores, Predict), UFC fights and
// esports matches. The server owns locks and grading; this only reads what it returns.
// No network, no React.

const SOURCES = Object.freeze([
  { id: 'sports', path: '/sports/picks/me' },
  { id: 'ufc', path: '/ufc/picks/me' },
  { id: 'esports', path: '/esports/picks/me' },
]);

const DAY = 24 * 60 * 60 * 1000;
const EMPTY = Object.freeze({ wins: 0, losses: 0, voids: 0, streak: 0 });

const LEAGUE_LABELS = {
  nba: 'NBA', nhl: 'NHL', nfl: 'NFL', ncaaf: 'College football', mlb: 'MLB', mls: 'MLS',
  lcup: 'Leagues Cup', wc: 'World Cup', atp: 'ATP', wta: 'WTA', ufc: 'UFC', esports: 'Esports',
};

const num = value => (Number.isFinite(Number(value)) && value !== null && value !== '' ? Number(value) : null);

// The game screen's match key, the same one /api/sports/picks writes: "nba:401704123".
function matchKeyFor(game) {
  return game && game.league && game.game_id ? `${game.league}:${game.game_id}` : null;
}

// Game rows list the away team first, and the server's side A is the away team.
function sideForTeam(game, team) {
  const index = (game?.teams || []).indexOf(team);
  return index === 0 ? 'A' : index === 1 ? 'B' : null;
}

function teamForSide(pick) {
  if (pick.side === 'D') return 'Draw';
  return pick.side === 'A' ? pick.teamA : pick.side === 'B' ? pick.teamB : null;
}

function normalizeOne(source, raw) {
  if (!raw || typeof raw !== 'object') return null;
  let pick;
  if (source === 'ufc') {
    if (!raw.fightKey || (raw.side !== 'away' && raw.side !== 'home')) return null;
    const mine = raw.fighterName, other = raw.opponentName;
    pick = {
      key: 'ufc:' + raw.fightKey, league: 'ufc', side: raw.side === 'away' ? 'A' : 'B',
      teamA: raw.side === 'away' ? mine : other, teamB: raw.side === 'home' ? mine : other,
    };
  } else if (source === 'esports') {
    if (!raw.matchKey) return null;
    const [teamA, teamB, title] = String(raw.matchKey).split('||');
    pick = { key: 'esports:' + raw.matchKey, league: 'esports', title: title || null, side: raw.side, teamA, teamB };
  } else {
    if (!raw.matchKey || !raw.league) return null;
    pick = { key: raw.matchKey, league: raw.league, side: raw.side, teamA: raw.teamA, teamB: raw.teamB };
  }
  const result = ['win', 'loss', 'void'].includes(raw.result) ? raw.result : null;
  const settledAt = num(raw.settledAt);
  return {
    ...pick,
    source,
    lockAt: num(raw.lockAt),
    createdAt: num(raw.createdAt),
    // A result only counts once the server has graded it.
    settledAt: result ? settledAt : null,
    result: settledAt !== null ? result : null,
    points: num(raw.points),
    // Stored scoreboard state and score for game picks (sports source only).
    gameState: ['pre', 'in', 'post'].includes(raw.gameState) ? raw.gameState : null,
    scoreA: num(raw.scoreA),
    scoreB: num(raw.scoreB),
    status: typeof raw.status === 'string' ? raw.status : null,
  };
}

// Every source's picks/me body, flattened into one list, newest pick first.
function mergePicks(bodies) {
  const picks = [];
  for (const { id } of SOURCES) {
    for (const raw of bodies?.[id]?.picks || []) {
      const pick = normalizeOne(id, raw);
      if (pick && pick.teamA && pick.teamB) picks.push(pick);
    }
  }
  return picks.sort((a, b) => (b.lockAt || b.createdAt || 0) - (a.lockAt || a.createdAt || 0));
}

// open: can still be changed. live: the game is on. waiting: locked, not graded yet.
// won, lost, void: graded.
function pickState(pick, now = Date.now()) {
  if (pick.result === 'win') return 'won';
  if (pick.result === 'loss') return 'lost';
  if (pick.result === 'void') return 'void';
  if (pick.gameState === 'in') return 'live';
  if (pick.gameState === 'post') return 'waiting';
  return pick.lockAt !== null && pick.lockAt > now ? 'open' : 'waiting';
}

const STATE_LABELS = { won: 'Won', lost: 'Lost', void: 'No result', live: 'Live', waiting: 'Waiting for the final', open: 'Open until start' };
function stateLabel(state) {
  return STATE_LABELS[state] || '';
}

// Wins, losses, no-results and the current streak across every source. A no-result does not
// break a streak, the same rule the Predict screen uses.
function overallRecord(picks) {
  const graded = picks.filter(p => p.result).sort((a, b) => b.settledAt - a.settledAt);
  const record = { ...EMPTY };
  for (const p of graded) {
    if (p.result === 'win') record.wins += 1;
    else if (p.result === 'loss') record.losses += 1;
    else record.voids += 1;
  }
  for (const p of graded) {
    if (p.result === 'void') continue;
    const step = p.result === 'win' ? 1 : -1;
    if (!record.streak) record.streak = step;
    else if (Math.sign(record.streak) === step) record.streak += step;
    else break;
  }
  return record;
}

function recordText(record) {
  if (!record || record.wins + record.losses + record.voids === 0) return 'No graded picks yet';
  const voids = record.voids ? `-${record.voids}` : '';
  return `${record.wins}-${record.losses}${voids}`;
}

function streakText(record) {
  if (!record?.streak) return '';
  const n = Math.abs(record.streak);
  return record.streak > 0 ? `Won ${n} in a row` : `Lost ${n} in a row`;
}

// The Home card: picks graded in the last day and picks still to play or waiting on a final.
function homeSummary(picks, now = Date.now()) {
  const recent = picks.filter(p => p.result && p.settledAt >= now - DAY && p.result !== 'void');
  const ahead = picks.filter(p => !p.result);
  return {
    recentWins: recent.filter(p => p.result === 'win').length,
    recentLosses: recent.filter(p => p.result === 'loss').length,
    open: ahead.filter(p => pickState(p, now) === 'open').length,
    waiting: ahead.filter(p => pickState(p, now) === 'waiting').length,
  };
}

function summaryText(summary) {
  const parts = [];
  if (summary.recentWins + summary.recentLosses) parts.push(`Last day ${summary.recentWins}-${summary.recentLosses}`);
  if (summary.waiting) parts.push(`${summary.waiting} waiting for a final`);
  if (summary.open) parts.push(`${summary.open} still open`);
  return parts.join(' · ');
}

// Picks the old app kept only on the phone (p.picks, keyed "league/id") that the server does
// not have. Ones for games that have not started can be sent now; the rest were never graded.
function phoneOnlyPicks(phonePicks, serverPicks, now = Date.now()) {
  const known = new Set(serverPicks.map(p => p.key));
  const send = [], ungraded = [];
  for (const entry of Object.values(phonePicks || {})) {
    const game = entry?.game;
    const key = matchKeyFor(game);
    if (!key || known.has(key) || !entry.team) continue;
    if (Number.isFinite(game.time) && game.time > now && sideForTeam(game, entry.team)) send.push(entry);
    else ungraded.push(entry);
  }
  return { send, ungraded };
}

// Team nickname for short score lines: "Spurs", "Green Wave", "Trail Blazers".
const TWO_WORD = new Set(['green wave', 'red sox', 'white sox', 'blue jays', 'trail blazers', 'blue jackets',
  'maple leafs', 'golden knights', 'red wings', 'crimson tide', 'red raiders', 'golden gophers', 'sun devils',
  'fighting irish', 'blue devils', 'tar heels', 'yellow jackets', 'nittany lions', 'golden bears', 'horned frogs',
  'mean green', 'scarlet knights', 'demon deacons', 'golden eagles', 'black knights', 'rainbow warriors',
  'golden flashes', 'red wolves', 'golden hurricane', 'black bears', 'blue hens', 'great danes', 'golden lions']);
const lastWord = name => {
  const words = String(name || '').trim().split(/\s+/);
  const two = words.slice(-2).join(' ');
  return words.length > 2 && TWO_WORD.has(two.toLowerCase()) ? two : words.slice(-1)[0] || name;
};
// "Spurs lead", "Heat leads": plural nicknames end in s.
const leads = nick => (/s$/i.test(nick) ? 'lead' : 'leads');

// During the game: who leads and whether the pick is ahead. Null without a live score.
function liveText(pick) {
  if (pick.gameState !== 'in' || pick.scoreA === null || pick.scoreB === null || pick.side === 'D') return null;
  const a = pick.scoreA, b = pick.scoreB;
  const leader = a === b ? null : a > b ? pick.teamA : pick.teamB;
  const score = `${Math.max(a, b)}-${Math.min(a, b)}`;
  if (!leader) return `Tied ${a}-${b}` + (pick.status ? ` · ${pick.status}` : '');
  const mine = (pick.side === 'A') === (a > b);
  return `${lastWord(leader)} ${leads(lastWord(leader))} ${score} · you're ${mine ? 'ahead' : 'behind'}` + (pick.status ? ` · ${pick.status}` : '');
}

// After the game: the final score that decided the pick.
function finalText(pick) {
  if (pick.gameState !== 'post' || pick.scoreA === null || pick.scoreB === null) return null;
  return `Final: ${lastWord(pick.teamA)} ${pick.scoreA}, ${lastWord(pick.teamB)} ${pick.scoreB}`;
}

function lockText(lockAt, now = Date.now()) {
  if (!Number.isFinite(lockAt)) return '';
  const time = new Date(lockAt).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  const sameDay = new Date(lockAt).toDateString() === new Date(now).toDateString();
  return `Locks at ${time}${sameDay ? '' : ' ' + new Date(lockAt).toLocaleDateString(undefined, { weekday: 'short' })}`;
}

// Wins and losses per league, for Profile.
function recordByLeague(picks) {
  const out = {};
  for (const p of picks) {
    if (!p.result) continue;
    const row = out[p.league] || (out[p.league] = { wins: 0, losses: 0, voids: 0 });
    if (p.result === 'win') row.wins += 1; else if (p.result === 'loss') row.losses += 1; else row.voids += 1;
  }
  return Object.entries(out).map(([league, r]) => ({ league, label: leagueLabel(league), ...r }))
    .sort((x, y) => (y.wins + y.losses) - (x.wins + x.losses));
}

function leagueLabel(league) {
  return LEAGUE_LABELS[league] || String(league || '').toUpperCase();
}

module.exports = {
  SOURCES, EMPTY, matchKeyFor, sideForTeam, teamForSide, mergePicks, pickState, stateLabel,
  overallRecord, recordText, streakText, homeSummary, summaryText, phoneOnlyPicks, leagueLabel,
  liveText, finalText, lockText, recordByLeague,
};
