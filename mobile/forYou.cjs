// Pure logic for the For You home and the UFC picks -> lineup flow.
// No React here, so node --test can cover it.
const { UFC_DK_ROSTER_SIZE, UFC_DK_SALARY_CAP } = require('./ufcOptimizer.cjs');

const pickable = (fight, now) =>
  fight && fight.state === 'pre' && typeof fight.fightKey === 'string' &&
  fight.home?.name && fight.away?.name && Number.isFinite(fight.lockAt) && fight.lockAt > now;

// The fights of the first event on the card, in the order /ufc/upcoming sends them (start time).
function cardFights(fights) {
  const list = Array.isArray(fights) ? fights.filter(f => f && f.fightKey && f.home?.name && f.away?.name) : [];
  if (!list.length) return [];
  const event = list[0].event;
  return list.filter(f => f.event === event);
}

// The headline bout for Home. /ufc/upcoming sorts by start time, so the main event is
// the last open fight on the main card. Falls back to the last open fight of the event.
// Returns null when nothing can still be picked within a week.
function heroFight(fights, now) {
  const open = cardFights(fights).filter(f => pickable(f, now) && f.lockAt <= now + 7 * 86400000);
  if (!open.length) return null;
  const main = open.filter(f => /main/i.test(f.cardSegment || '') && !/prelim/i.test(f.cardSegment || ''));
  return (main.length ? main : open)[(main.length ? main : open).length - 1];
}

// How many fights on the current card the user has picked.
function pickProgress(fights, picks) {
  const card = cardFights(fights);
  const keys = new Set(card.map(f => f.fightKey));
  const picked = (Array.isArray(picks) ? picks : []).filter(p => keys.has(p.fightKey)).length;
  return { picked, total: card.length };
}

// Crowd split for display. Never invents a number: null until someone has picked.
function crowdShare(split) {
  if (!split || !Number.isFinite(split.total) || split.total <= 0 || typeof split.shareHome !== 'number') return null;
  const home = Math.round(split.shareHome * 100);
  return { home, away: 100 - home, total: split.total };
}

// ESPN (fight card) and RotoWire (salary pool) spell names differently at times:
// accents, punctuation, "Jr.". Compare on a plain form.
function normalizeName(name) {
  return String(name || '')
    .normalize('NFD').replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/\b(jr|sr|ii|iii|iv)\b\.?/g, '')
    .replace(/[^a-z ]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

const lastToken = name => normalizeName(name).split(' ').slice(-1)[0] || '';

// Find the pool fighter for a fight-card fighter. Exact plain name first; then
// last name, but only when the opponent's last name also matches that bout,
// so two fighters who share a surname on one card can't be confused.
function poolFighterFor(poolFighters, name, opponentName) {
  const pool = Array.isArray(poolFighters) ? poolFighters : [];
  const exact = pool.filter(f => normalizeName(f.name) === normalizeName(name));
  if (exact.length === 1) return exact[0];
  const byId = new Map(pool.map(f => [f.id, f]));
  const last = pool.filter(f => lastToken(f.name) === lastToken(name) && lastToken(name));
  const confirmed = last.filter(f => {
    const opponent = byId.get(f.opponentId);
    return opponent && lastToken(opponent.name) === lastToken(opponentName);
  });
  return confirmed.length === 1 ? confirmed[0] : null;
}

// Each pick on the current card mapped to its pool fighter (or null when the pool doesn't list them).
function picksToPool(fights, picks, poolFighters) {
  const byKey = new Map(cardFights(fights).map(f => [f.fightKey, f]));
  const out = [];
  for (const pick of Array.isArray(picks) ? picks : []) {
    const fight = byKey.get(pick.fightKey);
    if (!fight || (pick.side !== 'home' && pick.side !== 'away')) continue;
    const winner = fight[pick.side];
    const loser = fight[pick.side === 'home' ? 'away' : 'home'];
    out.push({ fightKey: pick.fightKey, name: winner.name, fighter: poolFighterFor(poolFighters, winner.name, loser.name) });
  }
  return out;
}

// The lineup that starts from the user's picks: matched winners, at most a full roster,
// skipping any that would break the salary cap (in card order).
function lineupFromPicks(matches, cap = UFC_DK_SALARY_CAP, size = UFC_DK_ROSTER_SIZE) {
  const ids = [];
  let salary = 0;
  for (const match of matches) {
    const fighter = match.fighter;
    if (!fighter || ids.includes(fighter.id) || ids.length >= size) continue;
    if (salary + fighter.salary > cap) continue;
    ids.push(fighter.id);
    salary += fighter.salary;
  }
  return ids;
}

// Salary and roster summary for a lineup of fighter ids.
function lineupSummary(ids, poolFighters, cap = UFC_DK_SALARY_CAP, size = UFC_DK_ROSTER_SIZE) {
  const byId = new Map((Array.isArray(poolFighters) ? poolFighters : []).map(f => [f.id, f]));
  const fighters = ids.map(id => byId.get(id)).filter(Boolean);
  const salary = fighters.reduce((sum, f) => sum + f.salary, 0);
  const known = fighters.filter(f => typeof f.target === 'number' && Number.isFinite(f.target));
  return {
    fighters,
    salary,
    remaining: cap - salary,
    spotsLeft: Math.max(0, size - fighters.length),
    overCap: salary > cap,
    complete: fighters.length === size && salary <= cap,
    // Only a full lineup with a target for every fighter gets a total; otherwise it would mislead.
    target: known.length === fighters.length && fighters.length === size ? known.reduce((s, f) => s + f.target, 0) : null,
    share: Math.max(0, Math.min(1, salary / cap)),
  };
}

// Fighters that can still be added: not already in, and affordable for the spots left.
function addableFighters(ids, poolFighters, cap = UFC_DK_SALARY_CAP) {
  const pool = Array.isArray(poolFighters) ? poolFighters : [];
  const used = new Set(ids);
  const salary = pool.filter(f => used.has(f.id)).reduce((s, f) => s + f.salary, 0);
  return pool
    .filter(f => !used.has(f.id))
    .map(f => ({ fighter: f, affordable: salary + f.salary <= cap }))
    .sort((a, b) => (b.affordable - a.affordable) || b.fighter.salary - a.fighter.salary);
}

// Saved lineups are keyed to the slate they were built for, so last week's lineup
// never shows on this week's card.
function lineupStorageKey(slate) {
  const stamp = slate?.lockAt || slate?.slateDate || slate?.sourceName;
  return stamp ? 'lp_ufc_lineup:' + String(stamp) : null;
}

function readSavedLineup(raw, poolFighters) {
  try {
    const value = JSON.parse(raw);
    const known = new Set((Array.isArray(poolFighters) ? poolFighters : []).map(f => f.id));
    const ids = Array.isArray(value?.ids) ? value.ids.filter(id => typeof id === 'string' && known.has(id)) : [];
    return ids.length ? [...new Set(ids)].slice(0, UFC_DK_ROSTER_SIZE) : null;
  } catch {
    return null;
  }
}

// One line for the Bracket Challenge row on Home, from /brackets/cfp-2026.
// A 404 means the feature isn't deployed; any other failure says so plainly.
function bracketLine(data, errorStatus) {
  if (errorStatus === 404) return { text: 'Not in the app yet', live: false };
  if (errorStatus) return { text: 'Bracket unavailable right now', live: false };
  if (!data) return null;
  if (data.state === 'projected') return { text: 'Projected field is up · entries not open yet', live: true };
  if (data.state === 'official' && data.entriesOpen && data.writesEnabled) return { text: 'Official field · entries open', live: true };
  if (data.state === 'official' && data.entriesOpen) return { text: 'Official field · entries open soon', live: true };
  if (data.state === 'official') return { text: 'Entries closed · see the bracket and results', live: true };
  return { text: 'The bracket publishes when the CFP field is released', live: false };
}

module.exports = {
  bracketLine,
  cardFights, heroFight, pickProgress, crowdShare, normalizeName, poolFighterFor, picksToPool,
  lineupFromPicks, lineupSummary, addableFighters, lineupStorageKey, readSavedLineup,
};
