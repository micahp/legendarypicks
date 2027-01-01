// One policy for both clients. LP owns the slate date. The device owns the reading hour.
const gameKey = g => g.league + ':' + g.game_id;

function morning(today, previous, picks, hour) {
  const phase = hour < 10 ? 'morning' : hour < 12 ? 'transition' : 'day';
  const seen = new Set(today.map(gameKey));
  const finals = (previous || []).filter(g => {
    if (!g || g.state !== 'post' || g.flag || !g.away?.abbrev || !g.home?.abbrev ||
        !Number.isFinite(g.away.score) || !Number.isFinite(g.home.score) || seen.has(gameKey(g))) return false;
    seen.add(gameKey(g));
    return true;
  });
  const keys = new Set(finals.map(gameKey));
  const graded = (picks || []).filter(p => keys.has(p.matchKey || p.key) && ['win','loss'].includes(p.result));
  const wins = graded.filter(p => p.result === 'win').length;
  const record = graded.length ? wins + '–' + (graded.length - wins) : null;
  const live = today.filter(g => g.state === 'in');
  const rest = today.filter(g => g.state !== 'in');
  const strip = phase === 'day' ? [...live, ...rest] : phase === 'transition'
    ? [...live, ...finals.slice(0,1), ...rest, ...finals.slice(1)]
    : [...live, ...finals, ...rest];
  return { phase, finals, strip, graded, record };
}

function headline(g) {
  const [a,b] = g.away.score >= g.home.score ? [g.away,g.home] : [g.home,g.away];
  const name = t => t.nickname || t.name || t.abbrev;
  return name(a) + (a.score === b.score ? ' tie ' : ' beat ') + name(b) + ' ' + a.score + '–' + b.score;
}

module.exports = { morning, headline, gameKey };
