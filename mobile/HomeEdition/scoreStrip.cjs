// One cell of the score strip (the app's copy of components/HomeEdition/ScoreStrip.tsx).
// Every source is turned into the same shape so the strip draws each game the same way:
// { key, league, phase: 'pre' | 'in' | 'post' | 'other', label, away: { abbrev, score }, home: { abbrev, score } }
const LEAGUE_LABEL = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'NCAAF' };

function clock(iso, timeZone, suffix = '') {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone }) + suffix;
}

const score = v => (v === null || v === undefined || v === '' ? null : Number(v));

// GET /home/edition scoreboard rows, like the website's homepage strip (times in Central).
function fromEdition(g) {
  const phase = g.state === 'pre' ? 'pre' : g.state === 'in' ? 'in' : g.state === 'post' ? 'post' : 'other';
  const label = phase === 'pre' ? clock(g.start_time, 'America/Chicago')
    : phase === 'in' ? (g.status_detail || 'Live')
      : phase === 'post' ? (String(g.status_detail || '').startsWith('Final') ? g.status_detail : 'Final')
        : (g.status_detail || '');
  return {
    key: `${g.league}:${g.game_id}`, league: g.league, phase, label, link: g.link || null,
    away: { abbrev: g.away?.abbrev || '', score: score(g.away?.score) },
    home: { abbrev: g.home?.abbrev || '', score: score(g.home?.score) },
  };
}

// NBA daily fantasy slate games (GET /nba/dfs/...). Times stay Eastern because lineups lock on Eastern time.
function fromNbaDfs(g) {
  const phase = g.state === 'scheduled' ? 'pre' : g.state === 'live' ? 'in' : g.state === 'final' ? 'post' : 'other';
  const label = phase === 'pre' ? clock(g.start_at, 'America/New_York', ' ET')
    : phase === 'in' ? (g.status || 'Live')
      : phase === 'post' ? 'Final'
        : (g.status || String(g.state || '').replace(/^./, c => c.toUpperCase()));
  return {
    key: `nba:${g.id}`, league: 'nba', phase, label, link: null,
    away: { abbrev: g.away_team || '', score: score(g.away_score) },
    home: { abbrev: g.home_team || '', score: score(g.home_score) },
  };
}

// Scores show once a game has started; the winner of a final is bold.
function sides(cell) {
  const show = cell.phase !== 'pre';
  const done = cell.phase === 'post' && cell.away.score !== null && cell.home.score !== null;
  return {
    show,
    awayWon: done && cell.away.score > cell.home.score,
    homeWon: done && cell.home.score > cell.away.score,
  };
}

module.exports = { LEAGUE_LABEL, fromEdition, fromNbaDfs, sides };
