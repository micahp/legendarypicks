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

const TABS = { ufc: ['Rankings'], tennis: ['ATP', 'WTA'] };
const leagueTabs = id => TABS[id] || ['Standings', 'Leaders'];

const COLUMNS = {
  nhl: [['W', 'wins'], ['L', 'losses'], ['OTL', 'ot_losses'], ['PTS', 'points']],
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

// Some leagues send one list of teams, others send conference groups.
function standingsGroups(data) {
  const groups = Array.isArray(data?.groups) ? data.groups : [{ group: '', rows: data?.teams }];
  return groups
    .map(({ group, rows }) => ({
      group,
      rows: (Array.isArray(rows) ? rows : []).map((row, index) => ({ ...row, rank: row.rank ?? index + 1 })),
    }))
    .filter(({ rows }) => rows.length);
}

function leadersPath(id, { season, category, stat } = {}) {
  const params = Object.entries({ season, category, stat }).filter(([, value]) => value);
  return id + '/leaders' + (params.length ? '?' + params.map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&') : '');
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
  leadersPath, formatValue, seasonLabel };
