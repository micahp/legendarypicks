// Team primary colors by league and ESPN abbreviation, the same table as the website's
// lib/teamColors.ts (tests/teamColors.test.cjs checks they match). The Home lead uses it
// behind the team logo when no approved library image exists.
const COLORS = Object.freeze({
  nfl: Object.freeze({'ARI': '#97233F', 'ATL': '#A71930', 'BAL': '#241773', 'BUF': '#00338D', 'CAR': '#0085CA', 'CHI': '#0B162A', 'CIN': '#FB4F14', 'CLE': '#311D00', 'DAL': '#003594', 'DEN': '#FB4F14', 'DET': '#0076B6', 'GB': '#203731', 'HOU': '#03202F', 'IND': '#002C5F', 'JAX': '#006778', 'KC': '#E31837', 'LV': '#000000', 'LAC': '#0080C6', 'LAR': '#003594', 'MIA': '#008E97', 'MIN': '#4F2683', 'NE': '#002244', 'NO': '#D3BC8D', 'NYG': '#0B2265', 'NYJ': '#125740', 'PHI': '#004C54', 'PIT': '#FFB612', 'SF': '#AA0000', 'SEA': '#002244', 'TB': '#D50A0A', 'TEN': '#0C2340', 'WSH': '#5A1414'}),
  nba: Object.freeze({'ATL': '#E03A3E', 'BOS': '#007A33', 'BKN': '#000000', 'CHA': '#1D1160', 'CHI': '#CE1141', 'CLE': '#860038', 'DAL': '#00538C', 'DEN': '#0E2240', 'DET': '#C8102E', 'GS': '#1D428A', 'HOU': '#CE1141', 'IND': '#002D62', 'LAC': '#C8102E', 'LAL': '#552583', 'MEM': '#5D76A9', 'MIA': '#98002E', 'MIL': '#00471B', 'MIN': '#0C2340', 'NO': '#0C2340', 'NY': '#006BB6', 'OKC': '#007AC1', 'ORL': '#0077C0', 'PHI': '#006BB6', 'PHX': '#1D1160', 'POR': '#E03A3E', 'SAC': '#5A2D81', 'SA': '#000000', 'TOR': '#CE1141', 'UTAH': '#002B5C', 'WSH': '#002B5C'}),
  nhl: Object.freeze({'ANA': '#F47A38', 'BOS': '#000000', 'BUF': '#003087', 'CGY': '#C8102E', 'CAR': '#CC0000', 'CHI': '#CF0A2C', 'COL': '#6F263D', 'CBJ': '#002654', 'DAL': '#006847', 'DET': '#CE1126', 'EDM': '#041E42', 'FLA': '#041E42', 'LA': '#111111', 'MIN': '#154734', 'MTL': '#AF1E2D', 'NSH': '#041E42', 'NJ': '#CE1126', 'NYI': '#00539B', 'NYR': '#0038A8', 'OTT': '#C52032', 'PHI': '#F74902', 'PIT': '#000000', 'SJ': '#006D75', 'SEA': '#001628', 'STL': '#002F87', 'TB': '#002868', 'TOR': '#00205B', 'UTAH': '#010101', 'VAN': '#00205B', 'VGK': '#B4975A', 'WSH': '#C8102E', 'WPG': '#041E42'}),
});

function teamColor(league, abbrev) {
  return COLORS[String(league || '').toLowerCase()]?.[String(abbrev || '').toUpperCase()] || '#3f3f46';
}

module.exports = { COLORS, teamColor };
