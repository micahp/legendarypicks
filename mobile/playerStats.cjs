// Which game log numbers to show on a player page, by league.
const football = { pass_yds: 'passing yds', rush_yds: 'rushing yds', rec_yds: 'receiving yds', rec: 'catches', rush_td: 'rushing TD', rec_td: 'receiving TD' };
const LABELS = {
  nba: { PTS: 'points', REB: 'rebounds', AST: 'assists' },
  nfl: football,
  ncaaf: football,
  mlb: { H: 'hits', HR: 'home runs', RBI: 'RBI', R: 'runs' },
  nhl: { goals: 'goals', assists: 'assists', shots: 'shots' },
};

// Leagues without a table show the first few numbers the log publishes.
function statLine(league, stats) {
  if (stats?.MIN === 0) return 'Did not play';
  const numbers = Object.entries(stats || {}).filter(([, value]) => Number.isFinite(value));
  const labels = LABELS[league];
  const shown = labels
    ? Object.keys(labels).filter(key => Number.isFinite(stats?.[key])).map(key => [labels[key], stats[key]])
    : numbers.slice(0, 4).map(([key, value]) => [key.replace(/_/g, ' '), value]);
  return shown.map(([label, value]) => value + ' ' + label).join(' · ');
}
module.exports = { statLine };
