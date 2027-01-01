const test = require("node:test");
const assert = require("node:assert/strict");
const d = require("../discovery.cjs");
const { schoolFor, preferences } = require("../directory.cjs");
const { resolveTeamLogo } = require("../teamLogos.cjs");
const { heading, sections, subtitle, markFor, discoverySearch } = require("../discoveryPresentation.cjs");
const standings = require("./fixtures/pwhl-standings-2026-12-30.json");
const roster = require("./fixtures/pwhl-roster-12-2026-12-30.json");
const verified = {
  "pwhl-team:12": d.verifyPwhl("pwhl-team:12", { standings }),
  "pwhl-player:12/329": d.verifyPwhl("pwhl-player:12/329", { roster }),
};
const now = Date.parse("2026-12-31T18:00:00Z");
const initial = d.upgrade(preferences({}));

function check(p, checks) {
  const ranked = d.rankIntros(p, { verified: checks, fact: d.factFor(p, checks, now), now });
  const lead = ranked[0];
  const rows = d.moreToFollow(p, lead, ranked);
  const groups = sections(rows, p, lead);
  const all = [...(lead ? [lead] : []), ...groups.flatMap(g => g.items)];
  assert.deepEqual(new Set(all), new Set([lead, ...rows].filter(Boolean)));
  assert.equal(new Set(all.map(r => d.keyOf(r.entity))).size, all.length);
  for (const r of all) {
    assert.ok(d.destination(r.entity));
    assert.doesNotMatch(heading(r, p), /undefined|null/);
    assert.ok(r.entity.name && markFor(r.entity));
    if (r.entity.type === "team") {
      assert.equal(markFor(r.entity), "team");
      assert.ok(resolveTeamLogo(r.entity.league, r.entity)?.asset, r.title);
    }
    if (r.requires) assert.equal(checks[r.requires], true);
  }
  if (lead && !lead.story) assert.ok(!groups.some(g => g.showHeading && g.label === heading(lead, p)));
  return { lead, groups };
}

test("each selectable league with and without live data, including standalone league rows", () => {
  for (const { id } of d.LEAGUE_CHOICES) {
    for (const live of [{}, verified]) {
      const { lead, groups } = check({ ...initial, leagues: [id] }, live);
      assert.ok(lead || groups.length, id);
    }
  }
});

test("Houston and UT keep the story separate from its follow target", () => {
  const p = { ...initial, hometown: "Houston", homeState: "TX", inputs: [schoolFor("228778")], leagues: ["mls", "esports", "nhl", "nba"] };
  const { lead, groups } = check(p, verified);
  assert.equal(lead.id, "reyes");
  assert.equal(lead.entity.name, "Houston Dynamo FC");
  assert.deepEqual(groups.map(g => g.label), ["From UT Austin", "Because you follow hockey", "Around Texas"]);
  const texas = groups[0].items.find(r => r.id === "hills");
  assert.equal(texas.entity.name, "Texas Longhorns");
  assert.match(subtitle(texas), /Tony Hills/);
  assert.equal(markFor(d.leagueEntity("pwhl")), "pwhl");
});

test("Las Vegas, partial verification, new preferences, and hidden lead", () => {
  const p = { ...initial, hometown: "Las Vegas", homeState: "NV", leagues: ["nhl"] };
  assert.equal(check(p, verified).lead.id, "pwhl-vanguards");
  check(p, { "pwhl-team:12": true });
  check(p, { "pwhl-player:12/329": true });
  assert.notEqual(check({ ...p, hidden: ["pwhl-vanguards"] }, verified).lead.id, "pwhl-vanguards");
  check({ ...p, homeState: "TX", hometown: "Alief", inputs: [schoolFor("228778"), schoolFor("0")] }, {});
  check({ ...initial, leagues: ["tennis"], muteSet: d.toggle({}, "league:tennis", true) }, {});
});

test("athlete identity includes league, team search uses the same bundled logos", () => {
  assert.notEqual(markFor({ type: "athlete", league: "nba", id: "329" }), "athlete:pwhl:329");
  for (const e of d.athletes) assert.ok(resolveTeamLogo(e.league, { name: e.team }), e.name);
  for (const q of ["Vegas Vanguards", "Houston Dynamo", "Longhorns", "Lakers"]) {
    const team = discoverySearch(q).find(r => r.entity.type === "team")?.entity;
    assert.ok(team && markFor(team) === "team" && resolveTeamLogo(team.league, team), q);
  }
});

test("every nonempty league subset keeps eligible follow targets with and without live coverage", () => {
  for (let mask = 1; mask < 2 ** d.LEAGUE_CHOICES.length; mask++) {
    const leagues = d.LEAGUE_CHOICES.filter((_, i) => mask & (1 << i)).map(c => c.id);
    for (const live of [{}, verified]) {
      const { lead, groups } = check({ ...initial, leagues }, live);
      assert.ok(lead || groups.length, leagues.join(","));
    }
  }
});
