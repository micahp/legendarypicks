// Pure Props logic ported from the website (pages/props.tsx, components/Props/*).
// No network, no React. Keep these in step with the web rules they copy.

const SPORT_ORDER = ['football', 'soccer', 'tennis', 'basketball', 'baseball', 'hockey', 'mma', 'esports'];
const SPORT_LABELS = {
  football: 'Football', soccer: 'Soccer', tennis: 'Tennis', basketball: 'Basketball',
  baseball: 'Baseball', hockey: 'Hockey', mma: 'MMA', esports: 'Esports',
};

// Pick'em products quote a constant price, not a real one. Shown as a number it would invite a comparison
// that cannot mean anything, so it is never shown (components/Props/odds.ts).
const PICKEM_SOURCES = /^(rotowire:)?(prizepicks|underdog|sleeper|pick6)(-demon|-goblin)?$/;

function isPickem(source) {
  return PICKEM_SOURCES.test(String(source || '').trim().toLowerCase());
}

function realOdds(source, odds) {
  if (isPickem(source)) return null;
  if (odds === null || odds === undefined || !Number.isFinite(odds)) return null;
  return odds > 0 ? '+' + odds : String(odds);
}

function sourceLabel(source) {
  return String(source || '').replace(/^rotowire:/i, '');
}

function baseMarket(market) {
  return String(market || '').split('___')[0].trim().toLowerCase();
}

function marketLabel(market) {
  return String(market || '').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

function formatValue(value) {
  return Number.isInteger(value) ? String(value) : Number(value).toFixed(1);
}

// Lower bound of the Wilson interval: a hit rate that a small sample can actually support.
function confidenceFloor(hits, games) {
  if (games <= 0) return 0;
  const z = 1.96;
  const p = hits / games;
  const denom = 1 + (z * z) / games;
  const centre = p + (z * z) / (2 * games);
  const margin = z * Math.sqrt((p * (1 - p)) / games + (z * z) / (4 * games * games));
  return Math.max(0, (centre - margin) / denom);
}

// Board cards: one card per player, market and game. Each card holds its offers (line + provider),
// each with over and under sides (groupProps in MarketSlateBoard.tsx).
function groupBoardRows(props) {
  const grouped = new Map();
  for (const prop of props) {
    const market = baseMarket(prop.market);
    const home = prop.game_home || '';
    const away = prop.game_away || '';
    const identity = prop.player_id ?? `name:${prop.player_name}:${prop.player_team || ''}`;
    const key = [identity, market, prop.game_date, home, away].join('|');
    let row = grouped.get(key);
    if (!row) {
      row = {
        key,
        playerId: prop.player_id,
        player: prop.player_name,
        team: prop.league === 'ufc' ? '' : prop.player_team || '',
        league: prop.league,
        market,
        home,
        away,
        date: prop.game_date,
        lines: [],
      };
      grouped.set(key, row);
    }
    const offerKey = `${String(prop.line)}|${prop.source}`;
    let offer = row.lines.find(item => item.offerKey === offerKey);
    if (!offer) {
      offer = { offerKey, rawMarket: prop.market, line: prop.line, source: prop.source };
      row.lines.push(offer);
    }
    const side = String(prop.side || '').toLowerCase();
    if (side === 'under' || side === 'no') {
      if (!offer.under) offer.under = prop;
    } else if (!offer.over) {
      offer.over = prop;
      offer.rawMarket = prop.market;
    }
  }
  return Array.from(grouped.values()).map(row => ({
    ...row,
    lines: row.lines.sort((a, b) => a.line - b.line
      || sourceLabel(a.source).localeCompare(sourceLabel(b.source))
      || String(a.source).localeCompare(String(b.source))),
  }));
}

// Slate offers for one player: one entry per line and provider, over and under side by side
// (groupSlateOffers in SlatePlayerOffers.tsx).
function groupSlateOffers(props) {
  const markets = new Map();
  for (const prop of props) {
    const market = baseMarket(prop.market);
    const offers = markets.get(market) || new Map();
    const key = `${String(prop.line)}|${prop.source}`;
    const offer = offers.get(key) || { key, line: prop.line, source: prop.source };
    const side = String(prop.side || '').toLowerCase();
    if (side === 'under' || side === 'no') {
      if (!offer.under) offer.under = prop;
    } else if (!offer.over) {
      offer.over = prop;
    }
    offers.set(key, offer);
    markets.set(market, offers);
  }
  return Array.from(markets, ([market, offers]) => ({
    market,
    offers: Array.from(offers.values()).sort((a, b) => a.line - b.line
      || sourceLabel(a.source).localeCompare(sourceLabel(b.source))),
  }));
}

// The value a card sorts by. `offer` is the card's selected line; `history` is its loaded
// hit-rate history, or null while it is still loading.
function sortValue(sortKey, card, offer, history) {
  if (sortKey === 'line') return offer.line;
  if (sortKey === 'odds') {
    if (isPickem(offer.source)) return null;
    const price = offer.over?.odds ?? offer.under?.odds;
    return price === null || price === undefined ? null : price;
  }
  if (!history) return null;
  if (sortKey === 'hit-rate') return history.hit_rate.l10;
  if (sortKey === 'confidence') {
    const measured = history.games.filter(g => g.hit !== null);
    return measured.length ? confidenceFloor(measured.filter(g => g.hit === true).length, measured.length) : null;
  }
  // edge: how far the projection sits from the line
  return history.projection === null || history.projection === undefined ? null : Math.abs(history.projection - offer.line);
}

// Sorts cards. `entries` is [{card, offer, history}]. Missing values sort last in either direction.
// Ties resolve by evidence, in a fixed order, so the list is stable (sortBoardRows in MarketSlateBoard.tsx).
function sortBoardEntries(entries, sortKey, direction) {
  const tiebreakers = [
    e => (e.history?.projection == null ? -Infinity : Math.abs(e.history.projection - e.offer.line)),
    e => e.history?.hit_rate?.season ?? -Infinity,
    e => (e.history ? e.history.games.filter(g => g.hit !== null).length : -Infinity),
    e => e.offer.line,
  ];
  const values = new Map(entries.map(e => [e, sortValue(sortKey, e.card, e.offer, e.history)]));
  return [...entries].sort((a, b) => {
    const av = values.get(a);
    const bv = values.get(b);
    if (av === null && bv !== null) return 1;
    if (av !== null && bv === null) return -1;
    if (av !== null && bv !== null && av !== bv) return direction === 'desc' ? bv - av : av - bv;
    for (const key of tiebreakers) {
      const d = key(b) - key(a);
      if (d) return d;
    }
    return a.card.key.localeCompare(b.card.key);
  });
}

// Groups sport nav rows ({league, sport}) into sport tabs with their competitions.
function sportGroups(competitions) {
  const bySport = new Map();
  for (const item of competitions || []) {
    if (!item || !item.sport || !item.league) continue;
    const list = bySport.get(item.sport) || [];
    list.push(item);
    bySport.set(item.sport, list);
  }
  return [...bySport.keys()]
    .sort((a, b) => (SPORT_ORDER.indexOf(a) === -1 ? 99 : SPORT_ORDER.indexOf(a))
      - (SPORT_ORDER.indexOf(b) === -1 ? 99 : SPORT_ORDER.indexOf(b)) || a.localeCompare(b))
    .map(sport => ({
      key: sport,
      label: SPORT_LABELS[sport] || marketLabel(sport),
      competitions: bySport.get(sport),
    }));
}

// The league filter string the API expects: one league, or a comma list.
function leagueFilter(sportKey, competitionKey, groups) {
  if (competitionKey && competitionKey !== 'all') return competitionKey;
  const group = groups.find(g => g.key === sportKey);
  return group ? group.competitions.map(c => c.league).join(',') : 'All';
}

function addLeagueParam(params, league) {
  if (!league || league === 'All') return params;
  params.set(league.includes(',') ? 'leagues' : 'league', league);
  return params;
}

// Season for NBA history: the season ends in the year after it starts when the month is July or later.
function nbaSeasonEndYear(date) {
  const match = /^(\d{4})-(\d{2})/.exec(date || '');
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  return Number.isFinite(year) && Number.isFinite(month) ? (month >= 7 ? year + 1 : year) : null;
}

module.exports = {
  isPickem, realOdds, sourceLabel, baseMarket, marketLabel, formatValue, confidenceFloor,
  groupBoardRows, groupSlateOffers, sortValue, sortBoardEntries, sportGroups, leagueFilter,
  addLeagueParam, nbaSeasonEndYear,
};
