// Activity signals (MOBILE-ONBOARDING.md, "Learn from activity across the app").
const test = require("node:test");
const assert = require("node:assert/strict");
const { makeEvent, record, scores, sessions, HALF_LIFE_DAYS } = require("../activity.cjs");

const NOW = Date.parse("2026-12-30T15:00:00Z");
const DAY = 24 * 3600 * 1000;

test("unknown actions, passive impressions and autoplay-style events never add interest", () => {
  assert.equal(makeEvent({ action: "autoplay" }), null);
  const log = record([], makeEvent({ action: "impression", entity: "team:pwhl:12", sport: "hockey", now: NOW }));
  assert.deepEqual(scores(log, NOW).entity, {});
});

test("the same event retried is kept once", () => {
  const e = makeEvent({ action: "open", entity: "league:nhl", sport: "hockey", now: NOW, id: "x" });
  assert.equal(record(record([], e), e).length, 1);
});

test("repeat opens in one session count once; visits across sessions add up", () => {
  let one = [];
  for (let i = 0; i < 10; i++) one = record(one, makeEvent({ action: "open", entity: "league:nhl", sport: "hockey", now: NOW + i * 60000 }));
  let three = [];
  for (let i = 0; i < 3; i++) three = record(three, makeEvent({ action: "open", entity: "league:nhl", sport: "hockey", now: NOW + i * 2 * 3600000 }));
  const a = scores(one, NOW + 3 * 3600000).entity["league:nhl"], b = scores(three, NOW + 3 * 3600000).entity["league:nhl"];
  assert.ok(a > 0.99 && a <= 1, "ten opens in one sitting weigh about one");
  assert.ok(b > 2.9, "three sessions weigh about three");
  assert.equal(sessions(three).at(-1).session, 3);
});

test("older evidence decays by half every two weeks", () => {
  const log = record([], makeEvent({ action: "open", entity: "league:nhl", sport: "hockey", now: NOW - HALF_LIFE_DAYS * DAY }));
  assert.ok(Math.abs(scores(log, NOW).entity["league:nhl"] - 0.5) < 1e-9);
});

test("a muted entity gains nothing from activity", () => {
  let log = record([], makeEvent({ action: "open", entity: "team:pwhl:12", sport: "hockey", now: NOW }));
  log = record(log, makeEvent({ action: "mute", entity: "team:pwhl:12", now: NOW + 1 }));
  assert.equal(scores(log, NOW + 2).entity["team:pwhl:12"], undefined);
});

test("events carry no stake, side, place or search text", () => {
  const e = makeEvent({ action: "pick", sport: "basketball", content: "nba:BOS@NYK", surface: "pick", stake: 50, side: "home", place: "Las Vegas" });
  assert.deepEqual(Object.keys(e).sort(), ["action", "at", "content", "entity", "id", "sport", "surface"]);
});
