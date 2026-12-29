const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const e = require('../homeEdition.cjs');

// A real GET /api/home/edition response from legendarypicks.xyz, Dec 28, 2026 (18:35 UTC).
const real = require(path.join(__dirname, 'fixtures', 'home-edition-2026-12-28.json'));

test('the real Dec 28 edition fills every section the website shows on a phone', () => {
  const f = e.editionFeed(real);
  assert.equal(f.scoreboard.length, real.scoreboard.length);
  assert.equal(f.featuredGames[0].card.player, real.lead.featured.player, 'the card under the lead is the lead\'s own prop');
  assert.equal(f.featuredGames[0].card.market, real.lead.featured.market);
  assert.equal(f.freeCards.length, real.free_research.length);
  assert.equal(f.research.rows.length, e.RESEARCH_ROWS);
  assert.equal(f.research.total, real.research.total);
  assert.deepEqual([f.previews.length + f.recaps.length], [real.stories.length]);
  assert.ok(f.recaps.every(s => s.kind === 'recap') && f.previews.every(s => s.kind !== 'recap'));
  assert.equal(f.discoveries.length, real.discoveries.length);
  assert.equal(f.trending.length, 0, 'nobody had opened research yet, so Trending stays hidden');
  assert.equal(f.around.length, real.around.length);
  assert.ok(f.live.every(g => g.state !== 'post'));
});

test('a missing or broken piece is left out, never filled in', () => {
  assert.equal(e.editionFeed(null), null);
  const f = e.editionFeed({ lead: null, free_research: [{ player: 'X', team: 'A', line: 2.5, chart: [], windows: [] }], research: { rows: [] } });
  assert.deepEqual(f.featuredGames, []);
  assert.deepEqual(f.freeCards, [], 'a card without its chart is not drawn');
  assert.equal(f.research, null);
  assert.deepEqual([f.scoreboard, f.previews, f.discoveries, f.around], [[], [], [], []]);
  assert.equal(e.editionFeed({ ...real, lead: { ...real.lead, featured: { ...real.lead.featured, player_id: -1, market: 'none' } } }).featuredGames[0].card, null,
    'a lead whose prop has no free card shows no stand-in card');
});

test('featured slides follow the edition order, with their own images, game links and matching research', () => {
  const f = e.editionFeed({ ...real, discoveries: [real.lead, ...real.discoveries] });
  assert.deepEqual(f.featuredGames.map(s => s.key), [real.lead, ...real.discoveries].map(game => game.league + '/' + game.game_id));
  for (const [i, game] of [real.lead, ...real.discoveries].entries()) {
    const slide = f.featuredGames[i];
    assert.equal(slide.story.headline, game.headline);
    assert.equal(slide.story.state, game.state || null);
    assert.equal(slide.path, '/game/' + slide.key);
    assert.equal(slide.story.image?.uri, game.images?.mobile?.url ? 'https://legendarypicks.xyz' + game.images.mobile.url : undefined);
    assert.equal(slide.card?.line, game.featured.line);
  }
  const otherGame = { ...real.free_research[0], game_id: 'different' };
  const otherLine = { ...real.free_research[0], line: real.free_research[0].line + 1 };
  const mismatched = e.editionFeed({ lead: real.lead, free_research: [otherGame, otherLine] });
  assert.equal(mismatched.featuredGames.length, 1);
  assert.equal(mismatched.featuredGames[0].card, null);
});

test('website links open app screens; anything else is refused', () => {
  assert.equal(e.appPath('/player/25701?league=nhl&market=shots&line=2.5'), '/player/25701');
  assert.equal(e.appPath('/game/nhl/401893013#props'), '/game/nhl/401893013');
  for (const bad of ['https://evil.example/x', '//evil.example/x', '', null, 'player/1']) assert.equal(e.appPath(bad), null);
});

test('game status and windows read as on the website', () => {
  assert.deepEqual(e.gameStatus({ state: 'in', status_detail: '8:23 - 4th' }), { text: '8:23 - 4th', live: true });
  assert.deepEqual(e.gameStatus({ state: 'post', status_detail: 'Final/OT' }), { text: 'Final/OT', live: false });
  assert.equal(e.gameStatus({ state: 'pre', start_time: '2026-12-29T00:00:00Z' }).text, '6:00 PM');
  assert.deepEqual(e.windowSummary([{ games: 5, pct: 100 }, { games: 10, pct: 60 }, { games: 20, pct: 35 }]), { pct5: 100, longest: 20, pctLong: 35 });
  assert.equal(e.providerShort('Underdog (via RotoWire)'), 'Underdog');
  assert.equal(e.num(2.5), '2.5'); assert.equal(e.num(24), '24');
});


test('NFL Home shows the graded rate without replacing pushes in the window', () => {
  const l5 = { games: 5, cleared: 3, pushes: 1, pct: 60 };
  const l10 = { games: 10, cleared: 0, pushes: 10, pct: 0 };
  assert.deepEqual(e.windowResult(l5, 'nfl'), { pct: 75, graded: 4, pushes: 1 });
  assert.deepEqual(e.windowSummary([l5, l10], 'nfl'), { pct5: 75, longest: 10, pctLong: null });
  assert.equal(e.rateText(e.windowResult(l10, 'nfl').pct), '—');
  assert.deepEqual(e.windowResult(l5, 'nhl'), { pct: 60, graded: 5, pushes: 0 });
});

test('live scores preserve daily content and the last scores for unavailable leagues', () => {
  const daily = { day: '2026-12-28', lead: real.lead, scoreboard: [{ league: 'nba' }, { league: 'nhl' }] };
  const live = { day: daily.day, scoreboard: [{ league: 'nba', state: 'in' }], failed: ['nhl'] };
  const updated = e.withLiveScores(daily, live);
  assert.deepEqual(updated.scoreboard, [live.scoreboard[0], daily.scoreboard[1]]);
  assert.equal(e.withLiveScores(updated, { ...live, day: '2026-12-27' }), updated);
  assert.equal(e.withLiveScores(updated, null), updated);
  assert.equal(daily.scoreboard[0].state, undefined);
});

test('yesterday\'s edition shows today\'s scores and started leads until the next one', () => {
  const now = Date.parse('2026-12-29T07:00:00Z');
  const lead = (game_id, start_time) => ({ league: 'nba', game_id, start_time, state: 'pre', frozen: false });
  const daily = { day: '2026-12-28', scoreboard: [], lead: lead('1', '2026-12-29T01:00:00Z'),
    discoveries: [lead('2', '2026-12-29T03:30:00Z'), lead('3', '2026-12-30T01:00:00Z')] };
  const live = { day: '2026-12-29', scoreboard: [{ league: 'nba', game_id: '2', state: 'in' }] };
  const updated = e.withLiveScores(daily, live, now);
  assert.deepEqual(updated.scoreboard, live.scoreboard);
  assert.equal(updated.lead.state, 'post');
  assert.deepEqual(updated.discoveries.map(l => l.state), ['in', 'pre']);
});
