// Home's game feed for the app, in the December 30 order (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md,
// docs/design/homepage/LP-Home-Mobile.png): live strip, Featured Props, Top Stories, For You,
// Upcoming, Completed Games, Around the Leagues. Pure: it reads the edition, the live refresh, the
// editorial news, the fan's picks and cards and their places, and writes no sentence a record does
// not support. The website's copy is components/HomeEdition/homeOrder.ts. No network, no React.

const { region } = require('./coverage.cjs');
const { colleges } = require('./directory.cjs');

const list = v => (Array.isArray(v) ? v : []);
const keyOf = (league, id) => `${league}:${id}`;
const gameKey = g => keyOf(g.league, g.game_id);
const ms = iso => { const t = Date.parse(iso || ''); return Number.isFinite(t) ? t : null; };
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const scoreOf = v => (v === null || v === undefined || v === '' || !Number.isFinite(Number(v)) ? null : Number(v));

// ------------------------------------------------------------------------------ game state

const FLAGS = [['canceled', /cancel|abandon|forfeit|no contest/i], ['postponed', /postpon/i],
  ['suspended', /suspend/i], ['delayed', /delay/i]];
function flagOf(g) {
  if (g.flag) return g.flag;
  const text = `${g.status || ''} ${g.status_detail || ''}`;
  return (FLAGS.find(([, re]) => re.test(text)) || [])[0] || null;
}
const hasScore = g => scoreOf(g.home?.score) !== null && scoreOf(g.away?.score) !== null;

// Authoritative scoreboard state with the exceptions first. Called off or suspended: in the
// schedule (Scores), never a phase. A finished game without a confirmed score is not Completed yet.
function phaseOf(g) {
  const flag = flagOf(g);
  if (flag === 'canceled' || flag === 'postponed' || flag === 'suspended') return null;
  if (g.state === 'in') return 'live';
  if (g.state === 'pre') return 'upcoming';
  if (g.state === 'post') return hasScore(g) ? 'completed' : null;
  return null;
}

// A one-possession game, a one-goal game, a two-shot basketball game.
const CLOSE = { nfl: 8, ncaaf: 8, nba: 5, ncaab: 5, nhl: 1, mls: 1, wc: 1, lcup: 1 };
function close(g) {
  if (!hasScore(g)) return false;
  return Math.abs(scoreOf(g.home.score) - scoreOf(g.away.score)) <= (CLOSE[g.league] ?? 0);
}

// ------------------------------------------------------------------------------ the fan's places

// The fan's communities from onboarding: hometown, home state and each school, each with the teams
// that belong to it (coverage.cjs region). One with no team on any board is left out, so a pill
// never filters to nothing by construction.
function areas(p) {
  if (!p) return [];
  const out = [];
  const home = p.homeState ? region(p) : null;
  if (home && p.hometown) {
    // Alief uses Houston's pro market, while the community keeps its own label.
    const teams = p.homeState === 'TX' && p.hometown.trim().toLowerCase() === 'alief'
      ? home.teams.filter(t => t.startsWith('Houston ')) : home.teams.filter(home.local);
    if (teams.length) out.push({ id: 'town', label: p.hometown, teams });
  }
  if (home && home.teams.length) out.push({ id: `state:${p.homeState}`, label: home.title, teams: home.teams });
  for (const school of list(p.inputs).filter(a => a.kind === 'school')) {
    const r = region(p, school);
    const [short, , nick] = colleges[school.schoolId] || [];
    // "Texas" the school and "Texas" the state are told apart by the school's nickname.
    const label = short && !out.some(a => a.label === short) ? short : nick || school.name;
    if (r.teams.length) out.push({ id: `school:${school.id}`, label, school: short || school.name, teams: r.teams, people: r.people });
  }
  return out;
}

// Teams of the athletes the fan follows, by full team name.
function followedTeams(people) {
  return new Set(list(people).map(a => a && a.team).filter(Boolean));
}

const teamsOf = g => [g.away?.name, g.home?.name].filter(Boolean);
const inArea = (g, area) => teamsOf(g).some(t => area.teams.includes(t) || area.people?.some(a => a.league === g.league && a.team === t));

// "Bijan Robinson played at Texas": an athlete in this game who went to one of the fan's schools.
// Athletes come from the app's directory (Sleeper names matched to LP, NFL and NBA only).
function alumniLine(g, places) {
  for (const area of places) {
    if (!area.people) continue;
    const a = area.people.find(x => x.league === g.league && teamsOf(g).includes(x.team));
    if (a) return `${a.name} played at ${area.school}`;
  }
  return null;
}

// ------------------------------------------------------------------------------ the live strip

// Live games only, the fan's picked games first, then followed and local teams, then close games.
// Nothing live: no strip, and Featured Props leads. The full schedule stays under Scores.
function stripGames(scoreboard, { pickKeys = new Set(), teams = new Set() } = {}) {
  const weight = g => (pickKeys.has(gameKey(g)) ? 4 : 0) + (teamsOf(g).some(t => teams.has(t)) ? 2 : 0) + (close(g) ? 1 : 0);
  return list(scoreboard).filter(g => g && g.home && g.away && phaseOf(g) === 'live')
    .sort((a, b) => weight(b) - weight(a) || (ms(a.start_time) ?? 0) - (ms(b.start_time) ?? 0) || cmp(gameKey(a), gameKey(b)));
}

// ------------------------------------------------------------------------------ clips

const clipKey = c => `${c.league}:${c.game_id}:${c.provider}:${c.clip_id}`;
const clipTime = c => ms(c.occurred_at) ?? ms(c.published_at) ?? ms(c.first_seen) ?? 0;
const LATE = { nfl: 4, ncaaf: 4, nhl: 3, nba: 4 };

// "Changed the game": a late tie, lead change or (football) a score into one possession, from the
// scores just before and after the play alone (a touchdown row's extra point is kept apart as
// play_score.conversion). Unknown without both. A touchdown alone is not enough (see highlight).
function bigPlay(league, s) {
  if (!s || !s.before || !(s.period >= (LATE[league] || 99))) return false;
  const before = s.before.home - s.before.away, after = s.home - s.away;
  if (s.turnover && Math.abs(before) <= 8) return true;
  if (before === after) return false;
  if (after === 0 || before === 0) return true;
  if (Math.sign(before) !== Math.sign(after)) return true;
  if (league === 'nfl' || league === 'ncaaf') return Math.abs(after) <= 8 && Math.abs(before) > 8;
  return false;
}

// A verified play that ranks ahead of ordinary plays: one that changed the game, or any touchdown
// or takeaway with a verified score.
function highlight(league, s) {
  return bigPlay(league, s) || !!(s?.before && (s.touchdown || s.turnover));
}

// The period as each sport says it: Q4 and OT in football and basketball, P3 and OT in hockey.
function periodLabel(league, period) {
  const hockey = league === 'nhl';
  const regulation = hockey ? 3 : 4;
  if (period > regulation) return period === regulation + 1 ? 'OT' : `${period - regulation}OT`;
  return `${!hockey && ['nfl', 'ncaaf', 'nba', 'wnba', 'ncaab'].includes(league) ? 'Q' : 'P'}${period}`;
}

const conversionText = c => (c.points === 2 ? 'two-point try good' : c.points === 1 ? 'extra point good' : 'try no good');

// One verified play in words, the same line as the website: the play's own score, then the try
// written into a touchdown's row, then "Changed the game" only when bigPlay says so.
function playLine(g, s) {
  if (!s || !g?.away || !g?.home) return null;
  const parts = [`At the play: ${periodLabel(g.league, s.period)}${s.clock ? ` ${s.clock}` : ''}`,
    `${g.away.abbrev} ${s.away}–${s.home} ${g.home.abbrev}`];
  if (s.conversion) parts.push(`${conversionText(s.conversion)}, ${s.conversion.away}–${s.conversion.home}`);
  if (bigPlay(g.league, s)) parts.push('Changed the game');
  return parts.join(' · ');
}

// Repeated provider versions collapse by verified play id, otherwise by source and clip id.
function dedupe(clips) {
  const out = new Map();
  for (const c of list(clips)) {
    if (!c || !c.league || c.game_id == null) continue;
    const k = c.kind === 'play' && c.play_id ? `${c.league}:${c.game_id}:play:${c.play_id}` : clipKey(c);
    if (!out.has(k)) out.set(k, c);
  }
  return [...out.values()];
}

// The result's video: a full game compilation first (basketball's condensed reel, football's game
// recap, hockey and soccer's match highlights), then the decisive plays, late game-changers ahead
// of the rest, newest first. kind says whether the lead is a recap or one play.
function orderResultClips(clips) {
  const condensed = c => c.league === 'nba' && c.kind === 'compilation' && c.duration >= 60 && c.duration <= 120;
  return [...clips].sort((a, b) =>
    Number(b.playback?.kind === 'youtube') - Number(a.playback?.kind === 'youtube')
    || Number(condensed(b)) - Number(condensed(a))
    || Number(b.kind === 'compilation') - Number(a.kind === 'compilation')
    || Number(bigPlay(b.league, b.play_score)) - Number(bigPlay(a.league, a.play_score))
    || Number(highlight(b.league, b.play_score)) - Number(highlight(a.league, a.play_score))
    || clipTime(b) - clipTime(a) || cmp(clipKey(a), clipKey(b)));
}

// A live moment: the newest single play, game-changers first. Compilations wait for the final.
function orderLiveClips(clips) {
  return clips.filter(c => c.kind === 'play').sort((a, b) =>
    Number(bigPlay(b.league, b.play_score)) - Number(bigPlay(a.league, a.play_score))
    || Number(highlight(b.league, b.play_score)) - Number(highlight(a.league, a.play_score))
    || clipTime(b) - clipTime(a) || cmp(clipKey(a), clipKey(b)));
}

const SOURCE = { youtube: 'YouTube', 'nfl.com': 'NFL.com', espn: 'ESPN', nhl: 'NHL.com', x: 'X' };
const sourceName = c => SOURCE[c.provider] || c.provider;
function duration(seconds) {
  if (!seconds || seconds < 1) return '';
  const s = Math.round(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}
// Keep a direct publisher fallback even for verified inline clips.
const linkable = c => /^https:\/\//.test(c?.source_url || '');

// ------------------------------------------------------------------------------ the games

function games(edition, liveClips = []) {
  const all = new Map();
  for (const g of [...list(edition?.scoreboard), ...list(edition?.recent_finals)]) {
    if (g && g.home && g.away && g.league && g.game_id != null && !all.has(gameKey(g))) all.set(gameKey(g), g);
  }
  const leads = edition?.lead ? [edition.lead, ...list(edition.discoveries)] : list(edition?.discoveries);
  const leadBy = new Map();
  leads.forEach((l, rank) => { if (l && !leadBy.has(gameKey(l))) leadBy.set(gameKey(l), { lead: l, rank }); });
  const storiesBy = new Map();
  for (const s of list(edition?.stories)) {
    if (!s || !s.title) continue;
    storiesBy.set(gameKey(s), [...(storiesBy.get(gameKey(s)) || []), s]);
  }
  const cardBy = new Map();
  for (const c of list(edition?.free_research)) if (c && !cardBy.has(gameKey(c))) cardBy.set(gameKey(c), c);
  const clipsBy = new Map();
  for (const c of dedupe(liveClips)) clipsBy.set(keyOf(c.league, c.game_id), [...(clipsBy.get(keyOf(c.league, c.game_id)) || []), c]);

  const upcoming = [], completed = [], live = [];
  for (const [key, game] of all) {
    const phase = phaseOf(game);
    if (!phase) continue;
    const stories = storiesBy.get(key) || [];
    const l = leadBy.get(key);
    const clips = clipsBy.get(key) || [];
    const item = {
      key, phase, game, lead: l ? l.lead : null, rank: l ? l.rank : null,
      preview: stories.find(s => s.kind !== 'recap') || null,
      recap: stories.find(s => s.kind === 'recap') || null,
      card: cardBy.get(key) || null,
      clips: phase === 'completed' ? orderResultClips(clips) : orderLiveClips(clips),
    };
    (phase === 'upcoming' ? upcoming : phase === 'completed' ? completed : live).push(item);
  }
  upcoming.sort((a, b) => (ms(a.game.start_time) ?? Infinity) - (ms(b.game.start_time) ?? Infinity)
    || (a.rank ?? Infinity) - (b.rank ?? Infinity) || cmp(a.key, b.key));
  // No source records when a game ended: the verified recap time, then the scheduled start.
  const finished = i => ms(i.recap?.story_time) ?? ms(i.game.start_time) ?? 0;
  completed.sort((a, b) => finished(b) - finished(a) || cmp(a.key, b.key));
  const placed = new Set([...upcoming, ...completed, ...live].map(i => i.key));
  return {
    live, upcoming, completed,
    // Stories whose game is not in the feed keep their own section (Today's stories).
    unmatched: list(edition?.stories).filter(s => s && s.title && !placed.has(gameKey(s))),
  };
}

// ------------------------------------------------------------------------------ the fan's picks

const pickName = (pick, g) => (pick.side === 'A' ? pick.teamA || g.away.name : pick.side === 'B' ? pick.teamB || g.home.name : 'Draw');
function standing(g, side) {
  const away = scoreOf(g.away.score), home = scoreOf(g.home.score);
  if (away === null || home === null || (side !== 'A' && side !== 'B')) return null;
  const mine = side === 'A' ? away : home, theirs = side === 'A' ? home : away;
  return mine > theirs ? 'leading' : mine < theirs ? 'trailing' : 'tied';
}

// "You took the Clippers. So did 23 of 41 fans." The counts are LP winner picks for this game
// (GET /sports/crowd), never a local audience. Only once the pick is graded or the game is on.
function crowdLine(pick, counts, g) {
  if (!pick || !counts || !Number.isFinite(counts.total) || counts.total < 1) return null;
  const same = pick.side === 'A' ? counts.countA : pick.side === 'B' ? counts.countB : counts.countDraw;
  if (!Number.isFinite(same)) return null;
  const name = pickName(pick, g);
  if (counts.total === 1) return 'You were the only fan to pick this game.';
  const others = counts.total - 1, agree = Math.max(0, same - 1);
  return `You took the ${name}. ${agree.toLocaleString('en-US')} of ${others.toLocaleString('en-US')} other ${others === 1 ? 'fan' : 'fans'} did too.`;
}

const RESULT = { win: 'Won', loss: 'Lost', void: 'No result' };
function pickResult(pick) {
  return pick && pick.result ? RESULT[pick.result] || null : null;
}

// ------------------------------------------------------------------------------ For You

const RECENT_CARD_MS = 3 * 24 * 3600 * 1000;
const MAX_LIVE = 3;

// For You: the fan's newest earned card (unless its game is already in Completed Games, which
// shows it), then live moments: games under way with the fan's pick, a stored play, or a close
// game in one of the fan's places. Filters are All plus the fan's places that have an item;
// with no places set, the leagues of the items. Filters apply before the limit.
function forYou({ feed, picks = [], cards = [], places = [], filter = 'All', now = Date.now() }) {
  const pickBy = new Map(list(picks).map(p => [p.key, p]));
  const completed = new Set(list(feed?.completed).map(i => i.key));
  const items = [];
  const card = list(cards).find(c => c && c.kind === 'called_it' && c.status !== 'void'
    && now - Number(c.createdAt || c.eventAt || 0) <= RECENT_CARD_MS);
  if (card && !completed.has(keyOf(card.league, card.gameId))) {
    const game = [...list(feed?.live), ...list(feed?.upcoming)].find(i => i.key === keyOf(card.league, card.gameId))?.game || null;
    items.push({ kind: 'earned', key: `card:${card.code}`, league: card.league, card, game });
  }
  const moments = [];
  for (const item of list(feed?.live)) {
    const g = item.game;
    const pick = pickBy.get(item.key);
    const open = pick && !pick.result ? pick : null;
    const clip = item.clips.find(linkable) || null;
    const local = places.find(a => inArea(g, a)) || null;
    if (!open && !clip && !(local && close(g))) continue;
    moments.push({
      kind: 'live', key: `live:${item.key}`, league: g.league, game: g, clip,
      pick: open ? { name: pickName(open, g), standing: standing(g, open.side), matchKey: open.key } : null,
      area: local ? local.id : null, why: alumniLine(g, places),
    });
  }
  const weight = m => (m.pick ? 4 : 0) + (m.clip && bigPlay(m.league, m.clip.play_score) ? 2 : 0) + (close(m.game) ? 1 : 0);
  moments.sort((a, b) => weight(b) - weight(a) || (a.clip ? clipTime(b.clip || {}) - clipTime(a.clip) : 0)
    || (ms(b.game.start_time) ?? 0) - (ms(a.game.start_time) ?? 0) || cmp(a.key, b.key));
  items.push(...moments);

  const matches = (it, f) => {
    if (f === 'All') return true;
    const area = places.find(a => a.id === f);
    if (area) return (!!it.game && inArea(it.game, area)) || (it.kind === 'earned' && area.teams.includes(it.card.teamName));
    return it.league === f;
  };
  const filters = places.length
    ? ['All', ...places.filter(a => items.some(it => matches(it, a.id))).map(a => a.id)]
    : ['All', ...[...new Set(items.map(it => it.league))]];
  const chosen = filters.includes(filter) ? filter : 'All';
  const shown = items.filter(it => matches(it, chosen));
  const earned = shown.filter(it => it.kind === 'earned');
  const live = shown.filter(it => it.kind === 'live').slice(0, MAX_LIVE);
  return {
    filters: filters.length > 1 || items.length ? filters : [],
    labels: Object.fromEntries(places.map(a => [a.id, a.label])),
    filter: chosen,
    groups: [earned, live].filter(g => g.length),
    empty: items.length > 0 && !shown.length,
    shownPicks: live.map(m => m.pick && m.pick.matchKey).filter(Boolean),
  };
}

// ------------------------------------------------------------------------------ news

const HOME_LEAGUES = ['nfl', 'nba', 'nhl', 'ncaaf'];
const SPORT_LEAGUES = { Football: ['nfl', 'ncaaf'], Basketball: ['nba'], Hockey: ['nhl'], Baseball: ['mlb'], Soccer: ['mls'], Tennis: ['tennis'] };
const STALE_MS = 48 * 3600 * 1000;

// The leagues Top Stories ranks: Home's four, plus the sports the fan chose at onboarding.
function newsLeagues(p) {
  const chosen = list(p?.sports).flatMap(s => SPORT_LEAGUES[s] || []);
  return [...new Set([...HOME_LEAGUES, ...chosen])];
}

const storyOk = (s, now) => s && s.headline && /^https:\/\//.test(s.url || '')
  && ms(s.published) !== null && now - ms(s.published) <= STALE_MS && ms(s.published) <= now + 5 * 60000;
const inLeagues = (s, leagues) => leagues.includes(s.league) || (leagues.includes('tennis') && (s.league === 'atp' || s.league === 'wta'));

// Top Stories: the editorial feed's featured developments (one representative per cluster of
// reports, backend/news_editorial.py), kept to the fan's leagues and to the last two days. No fixed
// count: thin coverage shows fewer, none shows nothing.
function topStories(editorial, { leagues = HOME_LEAGUES, now = Date.now() } = {}) {
  return list(editorial?.featured).filter(s => storyOk(s, now) && inLeagues(s, leagues));
}

// Around the Leagues: the rest of the editorial feed (longer reads and other leagues), then the
// edition's injury, trade and staff items, minus anything Top Stories already shows, by story or
// by any outlet's link to it.
function aroundTheLeagues(editorial, around, top, { now = Date.now() } = {}) {
  const shown = new Set(list(top).flatMap(s => [s.url, ...list(s.sources).map(x => x.url)]));
  const ids = new Set(list(top).map(s => s.id));
  const out = [];
  const seen = new Set();
  for (const s of list(editorial?.latest)) {
    const links = [s.url, ...list(s.sources).map(x => x.url)];
    if (!storyOk(s, now) || ids.has(s.id) || links.some(u => shown.has(u) || seen.has(u)) || s.league === 'esports') continue;
    links.forEach(u => seen.add(u));
    out.push({ key: `story:${s.id}`, league: s.league, headline: s.headline, url: s.url, source: s.source,
      published: s.published, image: s.image_url || null, summary: s.summary || '' });
  }
  for (const a of list(around)) {
    if (!a || !a.headline || !/^https:\/\//.test(a.url || '') || shown.has(a.url) || seen.has(a.url)) continue;
    seen.add(a.url);
    out.push({ key: `around:${a.url}`, league: a.league, headline: a.headline, url: a.url,
      source: a.source, published: a.published, image: null, summary: '' });
  }
  return out.sort((a, b) => (ms(b.published) ?? 0) - (ms(a.published) ?? 0) || cmp(a.key, b.key));
}

// A publisher can correct a final after it was graded; the server re-grades picks settled in the
// last two days every half hour (backend routers/games/predictions.py RECHECK_MS). While the fan
// has such a pick, Home reads picks and cards again every RECENT_POLL_MS and when the app returns.
const RECHECK_MS = 48 * 3600 * 1000;
const RECENT_POLL_MS = 3 * 60 * 1000;
function recentlySettled(picks, now = Date.now()) {
  return list(picks).some(p => Number.isFinite(p?.settledAt) && now - p.settledAt < RECHECK_MS);
}

module.exports = {
  RECHECK_MS, RECENT_POLL_MS, recentlySettled,
  flagOf, phaseOf, close, areas, followedTeams, alumniLine, stripGames, bigPlay, dedupe,
  highlight, periodLabel, playLine, orderResultClips, orderLiveClips, sourceName, duration, linkable, games, standing, crowdLine,
  pickResult, pickName, forYou, newsLeagues, topStories, aroundTheLeagues, HOME_LEAGUES, keyOf, gameKey,
};
