// The league directory and how each league's page reads the API. Order follows the website's Leagues page.
const LEAGUES = [
  { id: 'nfl', label: 'NFL', sport: 'football', description: 'Standings and stat leaders' },
  { id: 'ncaaf', label: 'College Football', sport: 'football', description: 'Conference standings and stat leaders' },
  { id: 'nba', label: 'NBA', sport: 'basketball', description: 'Standings and stat leaders' },
  { id: 'mlb', label: 'MLB', sport: 'baseball', description: 'Standings and stat leaders' },
  { id: 'nhl', label: 'NHL', sport: 'hockey', description: 'Standings and stat leaders' },
  { id: 'pwhl', label: 'PWHL', sport: 'hockey', description: 'Standings and team rosters' },
  { id: 'mls', label: 'MLS', sport: 'soccer', description: 'Conference standings and stat leaders' },
  { id: 'ufc', label: 'UFC', sport: 'mma', description: 'Champions and division rankings' },
  { id: 'tennis', label: 'Tennis', sport: 'tennis', description: 'ATP and WTA world rankings' },
  { id: 'esports', label: 'Esports', sport: 'esports', description: 'Matches, players and competitions', path: '/esports' },
];
const leagueById = id => LEAGUES.find(league => league.id === id) || null;

const TABS = { ufc: ['Rankings'], tennis: ['ATP', 'WTA'], pwhl: ['Standings'] };
const leagueTabs = id => TABS[id] || ['Standings', 'Leaders'];

const COLUMNS = {
  nhl: [['W', 'wins'], ['L', 'losses'], ['OTL', 'ot_losses'], ['PTS', 'points']],
  pwhl: [['W', 'wins'], ['L', 'losses'], ['OTL', 'ot_losses'], ['PTS', 'points']],
  mls: [['P', 'played'], ['W', 'wins'], ['D', 'draws'], ['L', 'losses'], ['PTS', 'points']],
  ncaaf: [['W', 'wins'], ['L', 'losses']],
};
const standingsColumns = id => COLUMNS[id] || [['W', 'wins'], ['L', 'losses'], ['PCT', 'win_pct']];

function standingsValue(row, key) {
  const value = row[key];
  if (value === null || value === undefined) return '–';
  return key === 'win_pct' ? formatValue(value, 'decimal_3') : String(value);
}

// MLS plays inside one calendar year. Without a season the API labels the last table with next year.
function standingsPath(id, season, now = new Date()) {
  const year = season || (id === 'mls' ? now.getFullYear() : null);
  return id + '/standings' + (year ? '?season=' + year : '');
}

// The PWHL counts overtime and shootout results apart from regulation ones.
const pwhlRow = row => ({
  ...row,
  wins: Number(row.regulation_wins) + Number(row.non_reg_wins),
  ot_losses: row.non_reg_losses,
});

// Some leagues send one list of teams, others send conference groups. The PWHL sends a bare list.
function standingsGroups(data) {
  const groups = Array.isArray(data) ? [{ group: '', rows: data.map(pwhlRow) }]
    : Array.isArray(data?.groups) ? data.groups : [{ group: '', rows: data?.teams }];
  return groups
    .map(({ group, rows }) => ({
      group,
      rows: (Array.isArray(rows) ? rows : []).map((row, index) => ({ ...row, rank: row.rank ?? index + 1 })),
    }))
    .filter(({ rows }) => rows.length);
}

function leadersPath(id, { season, stat, limit } = {}) {
  const params = Object.entries({ season, stat, limit }).filter(([, value]) => value);
  return id + '/leaders' + (params.length ? '?' + params.map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&') : '');
}

// Column headings for the full table. A stat without one here uses its whole label.
const SHORT = {
  pass_yds_g: 'PASS YDS/G', pass_td: 'PASS TD', interceptions: 'INT', cmp_g: 'CMP/G', pass_epa: 'EPA',
  rush_yds_g: 'RUSH YDS/G', carries_g: 'CAR/G', rec_yds_g: 'REC YDS/G', receptions: 'REC', targets: 'TGT',
  pass_yds: 'PASS YDS', att: 'ATT', intc: 'INT', rush_yds: 'RUSH YDS', rush_td: 'RUSH TD', rec_yds: 'REC YDS',
  rec: 'REC', rec_td: 'REC TD',
  pts: 'PTS', fgm: 'FGM', fga: 'FGA', fg3m: '3PM', fg3a: '3PA', ftm: 'FTM', fta: 'FTA', ast: 'AST', tov: 'TO',
  reb: 'REB', stl: 'STL', blk: 'BLK', minutes: 'MIN',
  avg: 'AVG', hr: 'HR', woba: 'wOBA', xwoba: 'xwOBA', exit_velo: 'EV', hard_hit_pct: 'HH%', barrel_pct: 'BRL%',
  k_pct: 'K%', bb_pct: 'BB%',
  points_nhl: 'PTS', goals: 'G', assists: 'A', shots: 'SH', shooting_pct: 'S%', ppg: 'PPG', ppp: 'PPP', shg: 'SHG',
  plus_minus: '+/-', pim: 'PIM', faceoff_pct: 'FO%', sot: 'SOT',
};

// Every stat once, in the API's order. The API repeats a stat that fits two categories.
function leaderStats(data) {
  const stats = (data?.categories || []).flatMap(category => category.stats);
  return [...new Map(stats.map(stat => [stat.key, { ...stat, short: SHORT[stat.key] || stat.label }])).values()];
}

function formatValue(value, format) {
  if (value === null || value === undefined) return '–';
  if (typeof value !== 'number') return String(value);
  if (format === 'decimal_3') return value.toFixed(3).replace(/^0(?=\.)/, '');
  if (format === 'decimal_1') return value.toFixed(1);
  if (format === 'percent_1') return value.toFixed(1) + '%';
  return String(value);
}

// The API names NBA and NHL seasons by the year they end in.
const seasonLabel = (id, season) => ['nba', 'nhl'].includes(id)
  ? season - 1 + '-' + String(season).slice(2)
  : String(season);

module.exports = { LEAGUES, leagueById, leagueTabs, standingsColumns, standingsValue, standingsPath, standingsGroups,
  leadersPath, leaderStats, formatValue, seasonLabel };
