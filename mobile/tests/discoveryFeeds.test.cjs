const test = require("node:test");
const assert = require("node:assert/strict");
const d = require("../discovery.cjs");
const { loadLeague, combine, fighterRow, unique, tennisRows } = require("../discoveryFeeds.cjs");
const { changeFollow, reconcileLeagues } = require("../mobileFollows.cjs");
const { suggestions } = require("../discoveryPresentation.cjs");
// Direct LP API responses, trimmed to representative rows. Missing leaders simulate
// partial coverage. The date is pinned so scheduled matches do not age out of the test.
const samples = require("./fixtures/discovery-api-2027-01-01.json");
const now = Date.parse("2027-01-01T16:45:00Z");
const get = async path => {
  if (!samples[path]) throw Error("unavailable " + path);
  return samples[path];
};
const ids = d.LEAGUE_CHOICES.map(c => c.id);
const initial = d.upgrade({});
const setup = leagues => reconcileLeagues({ ...initial, leagues });
async function readFeeds() {
  return Object.fromEntries(await Promise.all(ids.map(async id => [id, await loadLeague(id, get, now)])));
}

test("each selected league has an actual candidate, even in mixed selections", async () => {
  const feeds = await readFeeds();
  for (const id of ids) assert.ok(feeds[id].length, id);
  for (let mask = 1; mask < 2 ** ids.length; mask++) {
    const leagues = ids.filter((_, i) => mask & (1 << i));
    const p = setup(leagues);
    const ranked = d.rankIntros(p, { now });
    const rows = [ranked[0], ...combine(p, ranked, suggestions(p, ranked), feeds, [])].filter(Boolean);
    const keys = rows.map(r => d.keyOf(r.entity));
    assert.equal(new Set(keys).size, keys.length);
    for (const id of leagues) {
      assert.ok(rows.some(r => r.entity.type !== "league" && d.leagueOfFeed(r.entity.league)?.id === id),
        leagues.join(",") + " lacks " + id);
      assert.ok(!keys.includes("league:" + id));
    }
  }
});

test("ATP, WTA and UFC follow by LP ID, without treating an opponent as a team", async () => {
  const feeds = await readFeeds();
  const p = setup(["tennis", "ufc"]);
  const rows = combine(p, [], [], feeds, []);
  assert.deepEqual(rows.slice(0, 4).map(r => d.keyOf(r.entity)),
    ["athlete:atp:59060", "athlete:ufc:58224", "athlete:wta:59209", "athlete:ufc:71930"]);
  assert.ok(rows.every(r => !r.entity.team));
  const f = { fighter: "Kayla Harrison" };
  const hit = { id: 71930, name: f.fighter, league: "ufc" };
  assert.equal(fighterRow(f, [hit, { ...hit, id: 2 }]), null);
  assert.equal(fighterRow(f, [{ ...hit, league: "nba" }]), null);
  assert.equal(tennisRows({ tours: [{ tour: "atp", rankings: [{ espn_athlete_id: "2375", player_name: "Alexander Zverev" }] }] }).length, 0);
});

test("all captured targets survive save, account merge, reopen and independent unfollow", async () => {
  const feeds = await readFeeds();
  for (const { entity } of unique([...Object.values(feeds).flat(), ...d.INTROS])) {
    const p = setup(ids);
    const added = { ...p, ...changeFollow(p, entity, true, 10) };
    const payload = JSON.parse(JSON.stringify(d.syncPayload(added)));
    const restored = reconcileLeagues(d.mergeRemote(initial, payload));
    const saved = d.followed(restored).find(f => f.key === d.keyOf(entity));
    assert.ok(saved && d.destination(saved), entity.name);
    assert.equal(saved.name, entity.name);
    if (entity.teamId) assert.equal(saved.teamId, entity.teamId);
    const removed = { ...restored, ...changeFollow(restored, saved, false, 11) };
    assert.equal(d.isFollowing(d.mergeRemote(removed, payload), entity), false);
  }
});

test("a missing feed, dismissal, or previously followed subject cannot break the other league", async () => {
  const p = setup(["ufc", "tennis"]);
  const feeds = await readFeeds();
  const [a,b] = feeds.tennis;
  const updated = { ...p, hidden: [a.id], ...changeFollow(p,b.entity,true) };
  const rows = combine(updated, [], [], { ...feeds, ufc: [] }, []);
  assert.ok(rows.length);
  assert.ok(rows.every(r => r !== a && r !== b));
  assert.ok(combine(updated, [], [], feeds, [d.keyOf(b.entity)]).includes(b));
  assert.ok((await loadLeague("nfl", get, now)).some(r => r.title === "Buffalo Bills"));
});

test("parenthesized college names keep a syncable key and the original label", () => {
  const name = "Miami (OH) RedHawks";
  const team = { type: "team", league: "ncaaf", id: name, name };
  const state = changeFollow(setup(["ncaaf"]), team, true);
  assert.equal(state.followSet["team:ncaaf:Miami OH RedHawks"].entity.name, name);
  assert.ok(d.isFollowing(state, team));
});
