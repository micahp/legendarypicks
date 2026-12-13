// Port of lib/bracketEngine.mjs (pure fixed-draw tournament engine). Keep the two in step.
const CFP_ROUNDS = ['First round', 'Quarterfinals', 'Semifinals', 'Championship'];
const CFP_POINTS = [10, 20, 40, 80];

function cfpDraw(teams) {
  if (teams.length !== 12 || new Set(teams.map(t => t.id)).size !== 12 || teams.some(t => typeof t.id !== 'string' || !t.id) || new Set(teams.map(t => t.seed)).size !== 12 || teams.some(t => !Number.isInteger(t.seed) || t.seed < 1 || t.seed > 12)) throw Error('Expected 12 unique teams and seeds 1–12');
  const seed = n => ({ team: teams.find(t => t.seed === n).id });
  const winner = game => ({ game });
  return [
    ...[[8, 9], [5, 12], [7, 10], [6, 11]].map(([a, b], i) => ({ id: `r1-${i}`, round: 0, slots: [seed(a), seed(b)] })),
    ...[1, 4, 2, 3].map((s, i) => ({ id: `r2-${i}`, round: 1, slots: [seed(s), winner(`r1-${i}`)] })),
    ...[0, 2].map((i, j) => ({ id: `r3-${j}`, round: 2, slots: [winner(`r2-${i}`), winner(`r2-${i + 1}`)] })),
    { id: 'r4-0', round: 3, slots: [winner('r3-0'), winner('r3-1')] },
  ];
}

function participants(game, picks) {
  return game.slots.map(s => (s.team ?? picks[s.game] ?? null));
}

function validate(draw, picks, complete = false) {
  if (!picks || typeof picks !== 'object' || Array.isArray(picks)) throw Error('Invalid picks');
  const ids = new Set(draw.map(g => g.id));
  for (const id of Object.keys(picks)) if (!ids.has(id)) throw Error(`Unknown game ${id}`);
  for (const g of draw) {
    const p = picks[g.id];
    const pair = participants(g, picks);
    if (p === undefined) {
      if (complete) throw Error(`Missing pick ${g.id}`);
      continue;
    }
    if (pair.some(t => !t) || !pair.includes(p)) throw Error(`Invalid winner ${g.id}`);
  }
  return true;
}

function select(draw, picks, id, team) {
  validate(draw, picks);
  const g = draw.find(x => x.id === id);
  if (!g) throw Error('Unknown game');
  const pair = participants(g, picks);
  if (pair.some(t => !t) || !pair.includes(team)) throw Error('Invalid winner');
  if (picks[id] === team) return { ...picks };
  const next = { ...picks, [id]: team };
  // A changed opponent does not invalidate a still-eligible winner. Remove only impossible picks.
  for (const game of draw) {
    const p = participants(game, next);
    if (next[game.id] !== undefined && (p.some(x => !x) || !p.includes(next[game.id]))) delete next[game.id];
  }
  return next;
}

function modelBracket(draw, probability) {
  if (typeof probability !== 'function') throw Error('Model probabilities required');
  const picks = {};
  for (const g of draw) {
    const [a, b] = participants(g, picks);
    const p = probability(g, a, b);
    if (typeof p !== 'number' || !Number.isFinite(p) || p < 0 || p > 1) throw Error('Unavailable matchup forecast');
    picks[g.id] = p >= 0.5 ? a : b;
  }
  return picks;
}

module.exports = { CFP_ROUNDS, CFP_POINTS, cfpDraw, participants, validate, select, modelBracket };
