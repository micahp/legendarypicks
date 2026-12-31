// Onboarding, follows and introductions (docs/specifications/MOBILE-ONBOARDING.md).
// PWHL fixtures are Legendary Picks' own API responses captured on 2026-12-30.
const test = require("node:test");
const assert = require("node:assert/strict");
const d = require("../discovery.cjs");
const { preferences } = require("../directory.cjs");
const { scores, makeEvent, record } = require("../activity.cjs");
const { games } = require("../pilot.cjs");
const standings = require("./fixtures/pwhl-standings-2026-12-30.json");
const roster = require("./fixtures/pwhl-roster-12-2026-12-30.json");
const pwhlGames = require("./fixtures/pwhl-games-2026-12-30.json");

const fresh = () => d.upgrade(preferences({}));
const VERIFIED = {
  "pwhl-team:12": d.verifyPwhl("pwhl-team:12", { standings }),
  "pwhl-player:12/329": d.verifyPwhl("pwhl-player:12/329", { roster }),
};
const vegas = (extra = {}) => ({ ...fresh(), leagues: ["nhl"], homeState: "NV", hometown: "Las Vegas", ...extra });
const NOW = Date.parse("2026-12-30T15:00:00Z");

test("a new guest starts on What do you follow with no leagues and no follows", () => {
  const p = fresh();
  assert.equal(p.step, "Follow");
  assert.deepEqual(p.leagues, []);
  assert.deepEqual(p.follows, []);
});

test("every covered league is one choice, and NHL suggests hockey without selecting the PWHL", () => {
  assert.deepEqual(d.LEAGUE_CHOICES.map((c) => c.label),
    ["NFL", "NBA", "NHL", "UFC", "MLB", "College Football", "MLS", "Liga MX", "Tennis", "Esports", "PWHL"]);
  const p = vegas();
  assert.ok(!p.leagues.includes("pwhl"));
  assert.deepEqual(d.sportsOf(p.leagues), ["hockey"]);
});

test("old drafts move by meaning: sports become leagues, untyped follows become typed, stories are saved", () => {
  const old = preferences({ step: "Schools", sports: ["NHL", "NFL", "College Football"], homeState: "TX", hometown: "Alief",
    follows: ["lp/18893", "nba:4066328", "Dallas Cowboys", "reyes"] });
  const p = d.upgrade(old);
  assert.deepEqual(p.leagues.sort(), ["ncaaf", "nfl", "nhl"]);
  assert.equal(p.step, "From");
  assert.equal(p.hometown, "Alief");
  assert.deepEqual(p.follows, ["athlete:nfl:18893", "athlete:nba:29436", "team:nfl:Dallas Cowboys"]);
  assert.deepEqual(p.savedStories, ["reyes"]);
  assert.equal(d.upgrade(preferences({ step: "Home", sports: [] })).step, "Home", "finished users go straight to Home");
});

test("hometown is one city-and-state search", () => {
  assert.equal(d.searchHometown("las vegas")[0].label, "Las Vegas, NV");
  assert.equal(d.searchHometown("Las Vegas, NV")[0].label, "Las Vegas, NV");
  assert.equal(d.searchHometown("houston")[0].label, "Houston, TX");
  assert.equal(d.searchHometown("alief")[0].label, "Alief, TX");
  assert.deepEqual(d.searchHometown(""), []);
});

test("the Vegas fact needs the live PWHL check and appears with NHL plus Las Vegas", () => {
  assert.equal(VERIFIED["pwhl-team:12"], true);
  assert.equal(VERIFIED["pwhl-player:12/329"], true);
  assert.deepEqual(d.checksFor(vegas()).sort(), ["pwhl-player:12/329", "pwhl-team:12"]);
  assert.equal(d.factFor(vegas(), {}), null, "nothing unverified is shown while the check is pending");
  assert.equal(d.factFor(vegas(), VERIFIED, NOW).text, "The Golden Knights share T-Mobile Arena with a new pro hockey team.");
  assert.equal(d.factFor(vegas(), { "pwhl-team:12": false }), null, "missing PWHL coverage hides the fact");
});

test("changing Las Vegas to Houston clears the Vegas fact even when the Vegas check returns late", () => {
  const houston = vegas({ homeState: "TX", hometown: "Houston" });
  const fact = d.factFor(houston, VERIFIED, NOW);
  assert.equal(fact.id, "houston-reyes");
  assert.match(fact.text, /Houston’s Alief neighborhood/);
});

test("a school alone is enough, adding UT re-ranks and clearing it removes its fact", () => {
  const ut = { ...fresh(), leagues: ["nba"], inputs: [{ kind: "school", schoolId: "228778", id: "school/228778" }] };
  assert.equal(d.factFor(ut, {}, NOW).id, "ut-allen");
  const cleared = { ...ut, inputs: [] };
  assert.equal(d.factFor(cleared, {}, NOW), null);
});

test("a verified shared neighborhood and school ranks first", () => {
  const p = { ...fresh(), leagues: ["ncaaf"], homeState: "TX", hometown: "Alief",
    inputs: [{ kind: "school", schoolId: "228778", id: "school/228778" }] };
  const ranked = d.rankIntros(p, { now: NOW });
  assert.equal(ranked[0].id, "hills");
  assert.equal(ranked[0].reason.code, "place");
});

test("an exact season overlap is the strongest school connection", () => {
  const p = { ...fresh(), leagues: ["nba"], inputs: [{ kind: "school", schoolId: "228778", id: "school/228778", start: "2013", end: "2017" }] };
  const allen = d.rankIntros(p, { now: NOW }).find((r) => r.id === "allen");
  assert.equal(allen.reason.code, "season");
  assert.match(allen.reason.text, /while Jarrett Allen played there/);
});

test("Vegas reveals the Vanguards, then Tessa Janecke and the PWHL, each followable with a page", () => {
  const p = vegas();
  const fact = d.factFor(p, VERIFIED, NOW);
  const ranked = d.rankIntros(p, { verified: VERIFIED, fact, now: NOW });
  assert.equal(ranked[0].id, "pwhl-vanguards");
  assert.equal(ranked[0].reason.text, "Shown because you’re from Las Vegas.");
  const more = d.moreToFollow(p, ranked[0], ranked);
  assert.deepEqual(more.slice(0, 2).map((r) => r.title), ["Tessa Janecke", "PWHL"]);
  for (const r of [ranked[0], ...more]) assert.ok(d.destination(r.entity), r.title + " opens a page");
  assert.deepEqual(d.destination(ranked[0].entity), { type: "Roster", team: { id: "12", name: "Vegas Vanguards" } });
});

test("cross-league discovery: an NHL fan anywhere can meet the PWHL, labeled as related", () => {
  const p = { ...fresh(), leagues: ["nhl"] };
  const ranked = d.rankIntros(p, { verified: VERIFIED, now: NOW });
  assert.equal(ranked[0].entity.league, "pwhl");
  assert.equal(ranked[0].reason.text, "Shown because you follow hockey.");
});

test("league-only setup still has a usable discovery screen", () => {
  const p = { ...fresh(), leagues: ["nfl"] };
  const more = d.moreToFollow(p, null, d.rankIntros(p, { now: NOW }));
  assert.ok(more.length >= 3);
  assert.ok(more.some((r) => r.entity.type === "league" && r.entity.id === "nfl"));
  assert.ok(more.some((r) => r.entity.type === "athlete" && r.entity.league === "nfl"));
});

test("an NFL fan with no hometown or school meets a current NFL player first, never an old story", () => {
  let p = { ...fresh(), leagues: ["nfl"] };
  const ranked = d.rankIntros(p, { now: NOW });
  assert.equal(ranked[0].entity.type, "athlete");
  assert.equal(ranked[0].entity.league, "nfl");
  assert.equal(ranked[0].reason.text, "Shown because you follow the NFL.");
  assert.ok(ranked.every((r) => !r.dated));
  assert.ok(d.destination(ranked[0].entity) && d.webPath(ranked[0].entity), "following it opens a page");
  const first = ranked[0].id;
  assert.ok(!d.moreToFollow(p, ranked[0], ranked).some((r) => r.id === first), "the lead is not listed twice");
  p = { ...p, hidden: [first] };
  const next = d.rankIntros(p, { now: NOW });
  assert.notEqual(next[0].id, first);
  assert.ok(!d.moreToFollow(p, next[0], next).some((r) => r.id === first), "Not for me removes them from the list too");
  assert.equal(d.introTitle(first), ranked[0].title);
  const texas = d.rankIntros({ ...fresh(), leagues: ["nfl"], homeState: "TX", hometown: "Dallas" }, { now: NOW });
  assert.match(texas[0].body, /Cowboys|Texans/);
  const alief = d.rankIntros({ ...fresh(), leagues: ["nfl"], homeState: "TX", hometown: "Alief" }, { now: NOW });
  assert.equal(alief[0].id, "hills", "the story still leads for someone from there");
});

test("NHL, MLB and college football fans with no hometown or school have names to follow", () => {
  for (const [league, type, label] of [["nhl", "athlete", "the NHL"], ["mlb", "athlete", "the MLB"], ["ncaaf", "team", "College Football"]]) {
    const p = { ...fresh(), leagues: [league] };
    const ranked = d.rankIntros(p, { now: NOW });
    assert.equal(ranked[0].entity.type, type, league);
    assert.equal(ranked[0].entity.league, league);
    assert.equal(ranked[0].reason.text, "Shown because you follow " + label + ".");
    const rows = [ranked[0], ...d.moreToFollow(p, ranked[0], ranked)];
    assert.ok(rows.filter((r) => r.entity.type === type).length >= 3, league);
    for (const r of rows) assert.ok(d.destination(r.entity) && d.webPath(r.entity), r.title + " opens a page");
    assert.equal(new Set(rows.map((r) => d.keyOf(r.entity))).size, rows.length, "nobody is listed twice");
    assert.ok(!d.rankIntros({ ...p, hidden: [ranked[0].id] }, { now: NOW }).some((r) => r.id === ranked[0].id));
    assert.equal(d.introTitle(ranked[0].id), ranked[0].title);
  }
  const nj = d.rankIntros({ ...fresh(), leagues: ["nhl"], homeState: "NJ" }, { now: NOW });
  assert.equal(nj[0].body, "New Jersey Devils");
  assert.equal(d.rankIntros({ ...fresh(), leagues: ["ncaaf"], homeState: "UT" }, { now: NOW })[0].title, "Utah Utes");
});

test("records past their date stop showing", () => {
  assert.equal(d.factFor(vegas(), VERIFIED, Date.parse("2027-07-02")), null);
});

test("a follow made on screen 3 stays in place until the screen is left", () => {
  let p = vegas();
  const opts = { verified: VERIFIED, fact: d.factFor(p, VERIFIED, NOW), now: NOW };
  const ids = (rows) => rows.map((r) => r.id);
  const before = d.rankIntros(p, opts);
  p = { ...p, ...d.setFollow(p, before[0].entity, true, 1) };
  assert.deepEqual(ids(d.rankIntros(p, { ...opts, keep: [d.keyOf(before[0].entity)] })), ids(before));
  assert.ok(d.isFollowing(p, before[0].entity));
  assert.ok(!ids(d.rankIntros(p, opts)).includes(before[0].id), "Home does not suggest it again");
  const hidden = { ...p, hidden: [before[0].id] };
  assert.ok(!ids(d.rankIntros(hidden, { ...opts, keep: [d.keyOf(before[0].entity)] })).includes(before[0].id), "Not for me still removes it");
});

test("follows are independent, persist, and a followed subject is not suggested again", () => {
  let p = vegas();
  const ranked = d.rankIntros(p, { verified: VERIFIED, now: NOW });
  p = { ...p, ...d.setFollow(p, ranked[0].entity, true, 1) };
  p = { ...p, ...d.setFollow(p, d.INTROS.find((i) => i.id === "pwhl-janecke").entity, true, 2) };
  assert.deepEqual(p.follows, ["team:pwhl:12", "athlete:pwhl:329"]);
  p = { ...p, ...d.setFollow(p, ranked[0].entity, false, 3) };
  assert.deepEqual(p.follows, ["athlete:pwhl:329"], "unfollowing the team keeps the athlete");
  const again = d.rankIntros(p, { verified: VERIFIED, now: NOW }).map((r) => r.id);
  assert.ok(!again.includes("pwhl-janecke"));
  assert.ok(again.includes("pwhl-vanguards"));
});

test("hide, mute and less like this", () => {
  const base = vegas();
  const hidden = { ...base, hideSet: d.toggle({}, "pwhl-vanguards", true), hidden: ["pwhl-vanguards"] };
  assert.ok(!d.rankIntros(hidden, { verified: VERIFIED, now: NOW }).some((r) => r.id === "pwhl-vanguards"));
  const muted = { ...base, muteSet: d.toggle({}, "league:pwhl", true) };
  assert.ok(!d.rankIntros(muted, { verified: VERIFIED, now: NOW }).some((r) => r.id === "pwhl-league"));
  const less = { ...base, lessSet: d.toggle({}, "pwhl-vanguards", true), hideSet: d.toggle({}, "pwhl-vanguards", true), hidden: ["pwhl-vanguards"] };
  const before = d.rankIntros(base, { verified: VERIFIED, now: NOW }).find((r) => r.id === "pwhl-league").score;
  const after = d.rankIntros(less, { verified: VERIFIED, now: NOW }).find((r) => r.id === "pwhl-league").score;
  assert.ok(after < before);
});

test("two identical profiles: only the one that watches and revisits hockey gets hockey first, and nobody gains a follow", () => {
  const profile = { ...fresh(), leagues: ["nba", "nhl"] };
  const day = 24 * 3600 * 1000;
  let log = [];
  for (let i = 0; i < 3; i++) {
    const at = NOW - i * day;
    log = record(log, makeEvent({ action: "watch", sport: "hockey", now: at, id: "w" + i }));
    log = record(log, makeEvent({ action: "watch", sport: "hockey", now: at + 1000, id: "w" + i }));   // retried send
    log = record(log, makeEvent({ action: "open", entity: "team:pwhl:12", sport: "hockey", now: at + 60000, id: "o" + i }));
  }
  const watcher = scores(log, NOW), quiet = scores([], NOW);
  const nbaIntro = profile;
  const a = d.rankIntros(nbaIntro, { verified: VERIFIED, activity: watcher, arm: "activity", now: NOW });
  const b = d.rankIntros(nbaIntro, { verified: VERIFIED, activity: quiet, arm: "activity", now: NOW });
  const baseline = d.rankIntros(nbaIntro, { verified: VERIFIED, activity: watcher, arm: "baseline", now: NOW });
  assert.equal(b[0].id, "allen");
  assert.equal(baseline[0].id, "allen", "the baseline ignores activity");
  assert.equal(a[0].entity.league, "pwhl", "activity moves hockey up");
  assert.equal(a[0].reason.code === "activity" || a[0].reason.code === "related", true);
  assert.equal(a[0].version, "activity-v1");
  assert.equal(baseline[0].version, "baseline-v1");
  assert.match(watcher.explain, /You’ve watched several hockey highlights\./);
  const off = d.rankIntros({ ...nbaIntro, activityOff: true }, { verified: VERIFIED, activity: watcher, arm: "activity", now: NOW });
  assert.equal(off[0].id, "allen", "disabled activity falls back to the baseline");
  assert.deepEqual(profile.follows, []);
});

test("signing in merges guest and account follows without duplicates, and an unfollow is not undone", () => {
  const guest = { ...fresh(), leagues: ["nhl"], leaguesAt: 5, completedAt: 100,
    ...d.setFollow(fresh(), { type: "team", league: "pwhl", id: "12", name: "Vegas Vanguards" }, true, 10) };
  const account = d.syncPayload({ ...fresh(), leagues: ["nba"], leaguesAt: 1, completedAt: 50,
    followSet: {
      "team:pwhl:12": { on: true, at: 3, entity: { type: "team", league: "pwhl", id: "12", name: "Vegas Vanguards" } },
      "athlete:nba:29436": { on: true, at: 4, entity: { type: "athlete", league: "nba", id: "29436", name: "Jarrett Allen" } },
    } });
  const merged = d.mergeRemote(guest, account);
  assert.deepEqual(merged.follows.sort(), ["athlete:nba:29436", "team:pwhl:12"]);
  assert.deepEqual(merged.leagues, ["nhl"], "the newer league choice wins");
  assert.equal(merged.completedAt, 50);
  const unfollowed = { ...merged, ...d.setFollow(merged, { type: "athlete", league: "nba", id: "29436", name: "Jarrett Allen" }, false, 20) };
  assert.deepEqual(d.mergeRemote(unfollowed, account).follows, ["team:pwhl:12"]);
});

test("Home ordering keeps live games first and moves chosen leagues up inside each section", () => {
  const feed = {
    scoreboard: [{ league: "nba", state: "post" }, { league: "nhl", state: "post" }, { league: "nba", state: "in" }],
    featuredGames: [{ league: "nba" }, { league: "nhl" }], freeCards: [], previews: [{ league: "nba", title: "a" }, { league: "pwhl", title: "b" }],
    recaps: [], discoveries: [], live: [], around: [],
  };
  const out = d.personalizeFeed(feed, { ...fresh(), leagues: ["nhl", "pwhl"] }, null);
  assert.deepEqual(out.scoreboard.map((g) => g.league + ":" + g.state), ["nba:in", "nhl:post", "nba:post"]);
  assert.equal(out.featuredGames[0].league, "nhl");
  assert.equal(out.previews[0].league, "pwhl");
});

test("PWHL scores arrive as strings and still count as a final score", () => {
  const rows = games(pwhlGames, "pwhl");
  const vgs = rows.find((g) => g.teams.includes("Vegas Vanguards"));
  assert.equal(vgs.state, "Final");
  assert.deepEqual(vgs.scores, [2, 4]);
  assert.equal(vgs.title, "New York Sirens 2 at Vegas Vanguards 4");
});

test("ranking assignment is stable per device", () => {
  assert.equal(d.armFor("device-a"), d.armFor("device-a"));
  const arms = new Set(Array.from({ length: 40 }, (_, i) => d.armFor("device-" + i)));
  assert.deepEqual([...arms].sort(), ["activity", "baseline"]);
});
