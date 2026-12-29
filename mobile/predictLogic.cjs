// Pure Predict logic ported from pages/predict.tsx. No network, no React.
// Keep in step with that page: the lock rule, day grouping, record and streak, crowd threshold.
const { sportGroups } = require('./propsLogic.cjs');

const DISPLAY_TIME_ZONE = 'America/New_York';
const EMPTY_RECORD = Object.freeze({ wins: 0, losses: 0, voids: 0, streak: 0 });
const CROWD_MIN_TOTAL = 5;

const PREDICTION_COMPETITIONS = [
  { league: 'esports', sport: 'esports' },
  { league: 'mlb', sport: 'baseball' },
  { league: 'nba', sport: 'basketball' },
  { league: 'nhl', sport: 'hockey' },
  { league: 'nfl', sport: 'football' },
  { league: 'ncaaf', sport: 'football' },
  { league: 'mls', sport: 'soccer' },
  { league: 'lcup', sport: 'soccer' },
  { league: 'wc', sport: 'soccer' },
  { league: 'atp', sport: 'tennis' },
  { league: 'wta', sport: 'tennis' },
  { league: 'ufc', sport: 'mma' },
];

function predictSportGroups() {
  return sportGroups(PREDICTION_COMPETITIONS);
}

// The league Predict opens on: the one asked for, else the league of the pick you made most
// recently, else null (esports). Pick records carry createdAt and lockAt, not startTime; sorting
// on a missing field left the list in its stored order, furthest lock first, which is the next
// UFC card days away, so every Predict opened without a league landed on UFC.
function predictStartLeague(initialLeague, picks = []) {
  const offered = league => PREDICTION_COMPETITIONS.some(c => c.league === league);
  if (offered(initialLeague)) return initialLeague;
  const made = (picks || []).filter(p => p && offered(p.league) && Number.isFinite(p.createdAt));
  const latest = made.sort((a, b) => b.createdAt - a.createdAt)[0];
  return latest ? latest.league : null;
}

// Formats a time in the display zone, so days and times read as they do on the web.
function fmt(time, options, locale) {
  try {
    return new Intl.DateTimeFormat(locale, { timeZone: DISPLAY_TIME_ZONE, ...options }).format(new Date(time));
  } catch {
    return new Date(time).toLocaleString();
  }
}

// Calendar day in the display zone, as YYYY-MM-DD, so matches group by the day the fans see.
function dayKey(startTime) {
  if (!startTime) return 'unscheduled';
  return fmt(startTime, { year: 'numeric', month: '2-digit', day: '2-digit' }, 'en-CA');
}

function dayLabel(startTime) {
  if (!startTime) return 'Date to be announced';
  return fmt(startTime, { weekday: 'long', month: 'long', day: 'numeric' });
}

function timeLabel(startTime) {
  if (!startTime) return 'Time TBA';
  return fmt(startTime, { hour: 'numeric', minute: '2-digit', timeZoneName: 'short' });
}

function groupMatchesByDay(matches) {
  const groups = [];
  for (const match of matches || []) {
    const key = dayKey(match.startTime);
    const current = groups.find(group => group.key === key);
    if (current) current.matches.push(match);
    else groups.push({ key, startTime: match.startTime, matches: [match] });
  }
  return groups;
}

// A match is closed to picks once it is live, finished, unscheduled, or past its start.
function isLocked(match, now = Date.now()) {
  return !!(match.live || match.finished || match.startTime === null || match.startTime === undefined || match.startTime <= now);
}

// Record and streak for one esports title, from settled picks. Voids do not break a streak.
function recordForTitle(picks, title) {
  const scoped = picks
    .filter(p => p.matchKey.split('||')[2] === title && p.settledAt !== null && p.settledAt !== undefined)
    .sort((a, b) => (b.settledAt || 0) - (a.settledAt || 0));
  const results = scoped.map(p => p.result);
  let streak = 0;
  for (const result of results) {
    if (result === 'void') continue;
    if (!streak) streak = result === 'win' ? 1 : -1;
    else if ((streak > 0 && result === 'win') || (streak < 0 && result === 'loss')) streak += streak > 0 ? 1 : -1;
    else break;
  }
  return {
    wins: results.filter(r => r === 'win').length,
    losses: results.filter(r => r === 'loss').length,
    voids: results.filter(r => r === 'void').length,
    streak,
  };
}

// UFC's slate is the fight list; adapt it to the same shape as the sports and esports slates.
function adaptUfcSlate(data) {
  const matches = (data.fights || []).map(fight => ({
    matchKey: fight.fightKey,
    teamA: fight.away.name,
    teamB: fight.home.name,
    title: fight.event || 'UFC',
    league: 'ufc',
    startTime: fight.lockAt,
    logoA: null,
    logoB: null,
    live: fight.state === 'in',
    finished: fight.state === 'post',
  }));
  return {
    schema_version: 'ufc-predict-adapter-v1',
    selected_title: { slug: 'ufc', label: 'UFC' },
    titles: [],
    matches,
    match_count: matches.length,
    has_more: false,
    building: false,
    error: data.error || null,
    source: 'ufc',
  };
}

// UFC picks come back with fighter names and home/away sides; map them onto the shared pick shape.
function normalizeUfcPicks(data) {
  return (data.picks || []).map(pick => ({
    matchKey: pick.fightKey,
    side: pick.side === 'away' ? 'A' : 'B',
    teamA: pick.side === 'away' ? pick.fighterName : pick.opponentName,
    teamB: pick.side === 'home' ? pick.fighterName : pick.opponentName,
    league: 'ufc',
    createdAt: pick.createdAt,
    lockAt: pick.lockAt,
    settledAt: pick.settledAt,
    result: pick.result,
    points: pick.points,
  }));
}

// UFC crowd counts come back as away/home; the shared crowd shape is A/B.
function normalizeUfcCrowd(value) {
  return {
    countA: value.countAway,
    countB: value.countHome,
    total: value.total,
    shareA: value.total ? value.countAway / value.total : null,
  };
}

function pickSideName(side, match) {
  if (side === 'D') return 'Draw';
  return side === 'A' ? match.teamA : match.teamB;
}

// Team names for a settled pick (the match key carries them for esports and sports picks).
function pickTeams(pick) {
  const parts = pick.matchKey.split('||');
  return {
    teamA: pick.teamA || parts[0] || 'Side A',
    teamB: pick.teamB || parts[1] || 'Side B',
    title: parts[2] || pick.league || '',
  };
}

// The "fans favor" split. Null below the minimum sample, as the web hides it.
function crowdFavorite(match, crowd) {
  if (!crowd) return null;
  if (crowd.total < CROWD_MIN_TOTAL) return { tooFew: true };
  const outcomes = [
    { name: match.teamA, count: crowd.countA },
    ...(match.allowDraw ? [{ name: 'Draw', count: crowd.countDraw || 0 }] : []),
    { name: match.teamB, count: crowd.countB },
  ];
  const favorite = outcomes.reduce((best, item) => (item.count > best.count ? item : best));
  return { tooFew: false, name: favorite.name, pct: Math.round((favorite.count / crowd.total) * 100) };
}

// Settled picks, newest first. Esports narrows to the selected title unless "All" is chosen.
function settledPicks(picks, { isEsports, titleLabel, allEsports }) {
  return picks
    .filter(p => p.settledAt !== null && p.settledAt !== undefined
      && (!isEsports || !titleLabel || allEsports || p.matchKey.split('||')[2] === titleLabel))
    .sort((a, b) => (b.settledAt || 0) - (a.settledAt || 0));
}

// Competition query for the slate and picks endpoints: one league as league=, several as leagues=.
function leagueQuery(leagues) {
  return leagues.length === 1 ? `league=${encodeURIComponent(leagues[0])}` : `leagues=${encodeURIComponent(leagues.join(','))}`;
}

module.exports = {
  DISPLAY_TIME_ZONE, EMPTY_RECORD, PREDICTION_COMPETITIONS, predictSportGroups, predictStartLeague,
  dayKey, dayLabel, timeLabel, groupMatchesByDay, isLocked, recordForTitle, adaptUfcSlate,
  normalizeUfcPicks, normalizeUfcCrowd, pickSideName, pickTeams, crowdFavorite, settledPicks, leagueQuery,
};
