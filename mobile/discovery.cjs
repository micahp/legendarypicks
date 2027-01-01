// Onboarding, follows and introductions (docs/specifications/MOBILE-ONBOARDING.md).
// Shared by the app and the website (components/Onboarding). Pure functions only: no storage,
// no network. Every introduction and fact is a curated, sourced record; nothing here is inferred.
const { states, fold, sports, colleges, schools } = require("./directory.cjs");
const { teamState } = require("./coverage.cjs");
const { stories } = require("./pilot.cjs");
const cities = require("./cities.json");
const athleteRows = require("./athletes.json");

// Screen 1. League ids are stored apart from their parent sport: NHL suggests hockey, it never
// selects the PWHL. `leagues` are the score feeds a choice reads (Esports has its own screen).
const LEAGUE_CHOICES = [
  { id: "nfl", label: "NFL", sport: "football", leagues: ["nfl"] },
  { id: "nba", label: "NBA", sport: "basketball", leagues: ["nba"] },
  { id: "nhl", label: "NHL", sport: "hockey", leagues: ["nhl"] },
  { id: "ufc", label: "UFC", sport: "mma", leagues: ["ufc"] },
  { id: "mlb", label: "MLB", sport: "baseball", leagues: ["mlb"] },
  { id: "ncaaf", label: "College Football", sport: "football", leagues: ["ncaaf"] },
  { id: "mls", label: "MLS", sport: "soccer", leagues: ["mls"] },
  { id: "ligamx", label: "Liga MX", sport: "soccer", leagues: ["ligamx"] },
  { id: "tennis", label: "Tennis", sport: "tennis", leagues: ["atp", "wta"] },
  { id: "esports", label: "Esports", sport: "esports", leagues: [] },
  { id: "pwhl", label: "PWHL", sport: "hockey", leagues: ["pwhl"] },
];
const choiceById = Object.fromEntries(LEAGUE_CHOICES.map((c) => [c.id, c]));
const STEPS = ["Follow", "From", "Discover"];
const SPORT_WORD = { football: "football", basketball: "basketball", hockey: "hockey", mma: "MMA", baseball: "baseball",
  soccer: "soccer", tennis: "tennis", esports: "esports" };

function sportsOf(leagueIds) {
  return [...new Set(leagueIds.map((id) => choiceById[id]?.sport).filter(Boolean))];
}
// The labels the rest of the app reads as p.sports (directory.cjs `sports`).
function sportLabels(leagueIds) {
  return LEAGUE_CHOICES.filter((c) => leagueIds.includes(c.id)).map((c) => c.label);
}
// A broadcast's sport from its competition name (Watch rows carry no league id).
const COMPETITION_SPORT = [
  [/call of duty|valorant|league of legends|counter-strike|esports|cdl\b|emls/i, "esports"],
  [/hockey|pwhl|\bnhl\b/i, "hockey"], [/basketball|\bw?nba\b/i, "basketball"], [/tennis|\batp\b|\bwta\b/i, "tennis"],
  [/\bufc\b|\bmma\b/i, "mma"], [/baseball|\bmlb\b/i, "baseball"], [/soccer|\bmls\b|liga mx|\bfc\b|leagues cup/i, "soccer"],
  [/football|\bnfl\b|ncaa/i, "football"],
];
function sportOfCompetition(name) {
  const hit = COMPETITION_SPORT.find(([re]) => re.test(String(name || "")));
  return hit ? hit[1] : null;
}
function leagueOfFeed(feed) {
  return LEAGUE_CHOICES.find((c) => c.id === feed || c.leagues.includes(feed)) || null;
}

// ---- Typed follows. One canonical state for onboarding, Home, Explore and Profile. ----
// Each key is a typed identity: athlete:<league>:<id>, team:<league>:<id>, league:<id>. A follow
// is a last-writer-wins record so an unfollow on one phone is not undone by another's copy.
function keyOf(e) {
  if (!e || !e.type) return null;
  // Account sync rejects parentheses, e.g. Miami (OH) RedHawks. Preserve the display name.
  const id = e.type === "team" ? String(e.id).replace(/[()]/g, "") : e.id;
  return e.type === "league" ? "league:" + e.id : e.type + ":" + (e.league || "") + ":" + id;
}
const athletes = athleteRows.map(([id, name, league, team, school]) => ({
  type: "athlete", league, id: String(id), name, team, school,
}));
const athleteById = new Map(athletes.map((a) => [a.id, a]));
const teamLeague = new Map();
for (const a of athletes) if (a.team && !teamLeague.has(a.team)) teamLeague.set(a.team, a.league);

function setEntries(set) {
  return Object.entries(set || {}).filter(([, v]) => v && v.on);
}
function followed(p) {
  return setEntries(p.followSet).map(([key, v]) => ({ ...v.entity, key, at: v.at }));
}
function isFollowing(p, e) {
  const k = typeof e === "string" ? e : keyOf(e);
  return !!(k && p.followSet && p.followSet[k] && p.followSet[k].on);
}
function setFollow(p, entity, on, now = Date.now()) {
  const key = keyOf(entity);
  const followSet = { ...(p.followSet || {}), [key]: { on: !!on, at: now, entity: clean(entity) } };
  return { followSet, follows: setEntries(followSet).map(([k]) => k) };
}
function clean(e) {
  const out = { type: e.type, league: e.league || "", id: String(e.id), name: e.name };
  if (e.team) out.team = e.team;
  if (e.teamId) out.teamId = String(e.teamId);
  if (e.detail) out.detail = e.detail;
  return out;
}
function toggle(set, id, on, now = Date.now()) {
  return { ...(set || {}), [id]: { on: !!on, at: now } };
}
const onIds = (set) => setEntries(set).map(([k]) => k);

// Where a follow opens. A follow is only offered when this returns a screen.
function destination(e) {
  if (!e) return null;
  if (e.type === "athlete") {
    if (e.league === "pwhl") return e.teamId ? { type: "Roster", team: { id: e.teamId, name: e.team } } : null;
    return ["nfl", "nba", "mlb", "nhl", "mls", "ncaaf", "atp", "wta", "ufc"].includes(e.league) ? { type: "Player", person: { id: Number(e.id) || e.id, name: e.name, league: e.league } } : null;
  }
  if (e.type === "team") {
    if (["ligamx", "esports"].includes(e.league)) return { type: "CompetitionTeam", team: e };
    if (e.league === "pwhl") return { type: "Roster", team: { id: e.id, name: e.name } };
    return ["nfl", "ncaaf", "nba", "mlb", "nhl", "mls"].includes(e.league) ? { type: "League", league: e.league } : null;
  }
  if (e.type === "league") {
    if (e.id === "esports") return { type: "Esports" };
    if (e.id === "ligamx") return { type: "Scores" };
    return ["nfl", "ncaaf", "nba", "mlb", "nhl", "pwhl", "mls", "ufc", "tennis"].includes(e.id) ? { type: "League", league: e.id } : null;
  }
  return null;
}
// The website's page for a follow (pages/player, pages/leagues, pages/pwhl). Null means no page,
// and then the website offers no Follow for it.
function webPath(e) {
  if (!e) return null;
  if (e.type === "athlete") {
    if (e.league === "pwhl") return e.teamId ? "/pwhl?team=" + encodeURIComponent(e.teamId) : null;
    return ["nfl", "nba", "mlb", "nhl"].includes(e.league) ? "/player/" + encodeURIComponent(e.id) + "?league=" + e.league : null;
  }
  if (e.type === "team") {
    if (e.league === "pwhl") return "/pwhl?team=" + encodeURIComponent(e.id);
    return ["nfl", "ncaaf", "nba", "mlb", "nhl", "mls"].includes(e.league) ? "/leagues/" + e.league : null;
  }
  if (e.type === "league") {
    if (e.id === "esports") return "/esports";
    if (e.id === "ligamx") return "/scores";
    if (e.id === "pwhl") return "/pwhl";
    return ["nfl", "ncaaf", "nba", "mlb", "nhl", "mls", "ufc", "tennis"].includes(e.id) ? "/leagues/" + e.id : null;
  }
  return null;
}
function leagueEntity(id) {
  const c = choiceById[id];
  return c ? { type: "league", league: id, id, name: c.label } : null;
}

// ---- Saved choices: defaults and migration of every earlier version. ----
// Old drafts (Places / Schools / Interests) are moved by meaning: sports become leagues, home state
// and hometown and schools stay, untyped follows become typed ones. Finished users stay on Home.
function upgrade(saved) {
  const p = { ...saved };
  if (p.v >= 2) return { ...defaults(), ...p };
  Object.assign(p, { ...defaults(), ...p });
  p.leagues = Array.isArray(saved.leagues) ? saved.leagues : LEAGUE_CHOICES.filter((c) => (saved.sports || []).includes(c.label)).map((c) => c.id);
  p.leaguesAt = p.leaguesAt || 0;
  if (p.step !== "Home") p.step = p.leagues.length ? "From" : "Follow";
  const followSet = { ...(p.followSet || {}) };
  const saved_ = [...(p.savedStories || [])];
  for (const old of p.follows || []) {
    const entity = legacyEntity(old, p.followedPlayers || {});
    if (entity) followSet[keyOf(entity)] = { on: true, at: 0, entity };
    else if (stories.some((s) => s.id === old)) saved_.push(old);
  }
  p.followSet = followSet;
  p.follows = onIds(followSet);
  p.savedStories = [...new Set(saved_)];
  p.hideSet = p.hideSet || Object.fromEntries((p.hidden || []).map((id) => [id, { on: true, at: 0 }]));
  p.hidden = onIds(p.hideSet);
  p.sports = sportLabels(p.leagues);
  p.v = 2;
  return p;
}
function defaults() {
  return {
    step: "Follow", leagues: [], leaguesAt: 0, followSet: {}, follows: [], hideSet: {}, hidden: [], muteSet: {},
    lessSet: {}, known: [], savedStories: [], inputs: [], homeState: "", hometown: "", activityOff: false,
    startedAt: 0, completedAt: 0, theme: "Dark",
  };
}
function legacyEntity(old, players) {
  if (typeof old !== "string" || !old) return null;
  if (/^(athlete|team):[^:]*:.+/.test(old)) {
    const [type, league, ...rest] = old.split(":");
    return { type, league, id: rest.join(":"), name: rest.join(":") };
  }
  if (/^league:/.test(old)) return leagueEntity(old.slice(7));
  if (old === "nba:4066328") return clean(athleteById.get("29436"));
  const lp = /^lp\/(\d+)$/.exec(old);
  if (lp) {
    const a = athleteById.get(lp[1]) || players[old];
    return a ? clean({ ...a, type: "athlete", id: String(a.id) }) : null;
  }
  if (teamState.has(old)) return { type: "team", league: teamLeague.get(old) || "", id: old, name: old };
  return null;
}
// The steps people can land on. Back and resume keep every answer.
function nextStep(step) {
  return STEPS[STEPS.indexOf(step) + 1] || "Home";
}
function previousStep(step) {
  return STEPS[STEPS.indexOf(step) - 1] || null;
}

// ---- Screen 2: hometown is one city-and-state search over the Census places in the app. ----
let places = null;
function placeList() {
  if (places) return places;
  const marketCities = new Map();
  for (const [team, state] of teamState) marketCities.set(state, (marketCities.get(state) || "") + " " + fold(team) + " ");
  places = [];
  for (const [code, list] of Object.entries(cities)) {
    const teams = marketCities.get(code) || "";
    places.push({ id: code, hometown: "", homeState: code, label: states[code], detail: "State",
      key: fold(states[code]), full: fold(states[code] + " " + code), market: 0 });
    for (const city of list) {
      const key = fold(city);
      places.push({ id: code + "/" + city, hometown: city, homeState: code, label: city + ", " + code, detail: states[code],
        key, full: key + " " + code.toLowerCase() + " " + fold(states[code]), market: teams.includes(" " + key + " ") ? 1 : 0 });
    }
  }
  return places;
}
function searchHometown(query, limit = 40) {
  const q = fold(query || "");
  if (!q) return [];
  const words = q.split(" ");
  const scored = [];
  for (const place of placeList()) {
    let score;
    if (place.key === q || place.full === q) score = 0;
    else if (place.full.startsWith(q)) score = 1;
    else if (place.key.startsWith(q)) score = 2;
    else {
      const parts = place.full.split(" ");
      if (words.every((w) => parts.some((part) => part.startsWith(w)))) score = 3;
      else continue;
    }
    scored.push([score * 2 - place.market, place]);
  }
  scored.sort((a, b) => a[0] - b[0] || a[1].label.localeCompare(b[1].label));
  return scored.slice(0, limit).map(([, place]) => place);
}
function hometownLabel(p) {
  if (!p.homeState) return "";
  return p.hometown ? p.hometown + ", " + p.homeState : states[p.homeState] || "";
}

// ---- Curated, sourced connections (the Houston pilot plus the Vegas coverage test). ----
// `requires` names a live check against Legendary Picks' own data. Until it passes, the record
// is not shown; if it fails or times out, the screen falls back to league-based discovery.
const PWHL_NEWS = "https://www.thepwhl.com/en/news/2026/may/13/professional-women-s-hockey-league-expands-to-las-vegas-and-hamilton-ontario-with-2026-27-season-debut";
const VANGUARDS_LAUNCH = "https://www.thepwhl.com/en/teams/vegas-vanguards/news/2026/november/10/pwhl-unveils-vegas-vanguards-in-expansion-team-identity-launch";
const JANECKE_SOURCE = "https://www.thepwhl.com/en/teams/vegas-vanguards/vegas-vanguards-first-round-draft-picks-are-already-leading-the-way";
const GOLDEN_KNIGHTS_ARENA = "https://www.nhl.com/goldenknights/arena/index";
const story = (id) => stories.find((s) => s.id === id);
const LAS_VEGAS = { city: "Las Vegas", state: "NV" };
const ALIEF = { city: "Alief", state: "TX" };
const HOUSTON = { city: "Houston", state: "TX" };
const UT = "228778";
const ELSIK = "0";

// A fact appears on screen 2 as soon as a confirmed place or school matches. `intro` is the
// introduction it leads to on screen 3.
const FACTS = [
  { id: "vegas-arena", places: [LAS_VEGAS], sports: ["hockey"], requires: "pwhl-team:12",
    text: "The Golden Knights share T-Mobile Arena with a new pro hockey team.",
    sources: [PWHL_NEWS, GOLDEN_KNIGHTS_ARENA], intro: "pwhl-vanguards", until: "2027-07-01" },
  { id: "alief-reyes", places: [ALIEF], sports: ["soccer", "esports"],
    text: "Jordy Reyes grew up in Alief going to Dynamo games. In 2020 the club signed him as its eMLS player.",
    sources: [story("reyes").url], intro: "reyes" },
  { id: "houston-reyes", places: [HOUSTON], sports: ["soccer", "esports"],
    text: "Jordy Reyes grew up in Houston’s Alief neighborhood going to Dynamo games. In 2020 the club signed him as its eMLS player.",
    sources: [story("reyes").url], intro: "reyes" },
  { id: "elsik-hills", places: [ALIEF], schools: [ELSIK], sports: ["football"],
    text: "Tony Hills went from Elsik High School in Alief to Texas Longhorns football.",
    sources: [story("hills").url], intro: "hills" },
  { id: "ut-allen", schools: [UT], sports: ["basketball"],
    text: "Jarrett Allen played center for Texas in 2016–17 before his NBA career.",
    sources: [story("nba:4066328").url], intro: "allen" },
  { id: "ut-gideon", schools: [UT], sports: ["football"],
    text: "Former Longhorn Blake Gideon returned to Texas as a coach in 2026.",
    sources: [story("gideon").url], intro: "gideon" },
];

// Introductions for screen 3 and Home. `entity` is what Follow follows; a story-only record has
// no entity of its own and offers its team instead, because only a typed identity with a page
// and an update path on Home may carry a Follow.
const INTROS = [
  { id: "pwhl-vanguards", entity: { type: "team", league: "pwhl", id: "12", name: "Vegas Vanguards" },
    kicker: ["Las Vegas", "Hockey"], title: "Vegas Vanguards",
    body: "Vegas joined the Professional Women’s Hockey League for the 2026–27 season and plays at T-Mobile Arena.",
    image: "https://res.cloudinary.com/pwhl-low/image/upload/c_fill,g_faces:auto,h_630,w_1200/q_auto/f_jpg/VGS-LAUNCH-LOGO-16X9-intro",
    imageLabel: "Vegas Vanguards team identity", sources: [VANGUARDS_LAUNCH, PWHL_NEWS],
    places: [LAS_VEGAS], sports: ["hockey"], league: "pwhl", requires: "pwhl-team:12", until: "2027-07-01",
    related: ["pwhl-janecke", "pwhl-league"] },
  { id: "pwhl-janecke", entity: { type: "athlete", league: "pwhl", id: "329", name: "Tessa Janecke", team: "Vegas Vanguards", teamId: "12" },
    title: "Tessa Janecke", detail: "Vegas’ first-ever draft pick, third overall", sources: [JANECKE_SOURCE],
    places: [LAS_VEGAS], sports: ["hockey"], league: "pwhl", requires: "pwhl-player:12/329" },
  { id: "pwhl-league", entity: { type: "league", league: "pwhl", id: "pwhl", name: "PWHL" },
    title: "PWHL", detail: "Women’s pro hockey", sources: [PWHL_NEWS], sports: ["hockey"], league: "pwhl",
    requires: "pwhl-team:12" },
  { id: "reyes", story: "reyes", entity: { type: "team", league: "mls", id: "Houston Dynamo FC", name: "Houston Dynamo FC" },
    kicker: ["Alief", "Soccer · Esports"], title: "Jordy Reyes · From Alief to the Dynamo",
    body: story("reyes").body, sources: [story("reyes").url], places: [ALIEF, HOUSTON], sports: ["soccer", "esports"],
    league: "mls", followLabel: "Follow the Dynamo" },
  { id: "hills", story: "hills", entity: { type: "team", league: "ncaaf", id: "Texas Longhorns", name: "Texas Longhorns" },
    kicker: ["Alief", "Football"], title: "Tony Hills · From Elsik to Texas", body: story("hills").body,
    sources: [story("hills").url], places: [ALIEF], schools: [ELSIK, UT], sports: ["football"], league: "ncaaf",
    followLabel: "Follow the Longhorns", dated: "Apr 17, 2008" },
  { id: "allen", story: "nba:4066328", entity: { type: "athlete", league: "nba", id: "29436", name: "Jarrett Allen" },
    kicker: ["UT Austin", "Basketball"], title: "Jarrett Allen · One season in Austin", body: story("nba:4066328").body,
    sources: [story("nba:4066328").url], schools: [UT], sports: ["basketball"], league: "nba", seasons: [2016, 2017] },
  { id: "gideon", story: "gideon", entity: { type: "team", league: "ncaaf", id: "Texas Longhorns", name: "Texas Longhorns" },
    kicker: ["UT Austin", "Football"], title: "Blake Gideon · Back on the Texas sideline", body: story("gideon").body,
    sources: [story("gideon").url], schools: [UT], sports: ["football"], league: "ncaaf",
    followLabel: "Follow the Longhorns", dated: "Jan 16, 2026" },
];
const introById = Object.fromEntries(INTROS.map((i) => [i.id, i]));

function samePlace(a, b) {
  return a.state === b.state && fold(a.city) === fold(b.city);
}
function schoolIds(p) {
  return (p.inputs || []).filter((a) => a.kind === "school" && a.schoolId).map((a) => String(a.schoolId));
}
function schoolName(id) {
  if (id === ELSIK) return "Elsik High School";
  return schools[id]?.[0]?.replace(/^The /, "").replace(/-Main Campus$/, "") || "your school";
}
function placeTie(record, p) {
  if (!p.homeState || !p.hometown || !record.places) return null;
  const home = { city: p.hometown, state: p.homeState };
  return record.places.find((pl) => samePlace(pl, home)) ? home : null;
}
function schoolTie(record, p) {
  if (!record.schools) return null;
  const mine = schoolIds(p);
  return record.schools.find((s) => mine.includes(s)) || null;
}
function live(record, verified, now) {
  if (record.until && now >= Date.parse(record.until)) return false;
  return !record.requires || verified[record.requires] === true;
}

// The one fact for screen 2, re-ranked from the current answers. A place or a school alone is
// enough; a verified shared connection ranks first.
function factFor(p, verified = {}, now = Date.now()) {
  const liked = sportsOf(p.leagues || []);
  const rows = [];
  for (const f of FACTS) {
    if (!live(f, verified, now)) continue;
    const place = placeTie(f, p), school = schoolTie(f, p);
    if (!place && !school) continue;
    const score = (place ? 4 : 0) + (school ? 3 : 0) + (place && school ? 2 : 0) +
      ((f.sports || []).some((s) => liked.includes(s)) ? 1 : 0);
    rows.push({ ...f, score, tie: place ? place.city : schoolName(school) });
  }
  rows.sort((a, b) => b.score - a.score || FACTS.indexOf(a) - FACTS.indexOf(b));
  return rows[0] || null;
}
// Live checks a record needs before it can be shown. The app asks Legendary Picks, never ESPN.
function checksFor(p, now = Date.now()) {
  const needed = new Set();
  for (const r of [...FACTS, ...INTROS]) {
    if (!r.requires || (r.until && now >= Date.parse(r.until))) continue;
    if (placeTie(r, p) || schoolTie(r, p) || (r.league && (p.leagues || []).includes(r.league)) ||
        (r.sports || []).some((s) => sportsOf(p.leagues || []).includes(s))) needed.add(r.requires);
  }
  return [...needed];
}
// Reads the answers of one live check. `standings` is GET /api/pwhl/standings, `roster` is
// GET /api/pwhl/teams/{id}/roster.
function verifyPwhl(check, { standings, roster }) {
  const [kind, ref] = check.split(":");
  const [teamId, playerId] = String(ref).split("/");
  if (kind === "pwhl-team") return Array.isArray(standings) && standings.some((t) => String(t.team_id) === teamId && t.name === "Vegas Vanguards");
  if (kind === "pwhl-player") return Array.isArray(roster) && roster.some((r) => String(r.id) === playerId && r.name === "Tessa Janecke");
  return false;
}

// ---- Ranking: a deterministic baseline, and the same candidates with recent activity. ----
const RANKING = { baseline: "baseline-v1", activity: "activity-v1" };
function armFor(id) {
  let h = 2166136261;
  for (const ch of String(id || "")) h = Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0;
  return h % 2 ? "activity" : "baseline";
}
// `keep` holds keys followed on the screen being shown: those records stay in place, marked
// Following, so the follow is visible and can be undone. Every later screen drops them.
function excluded(p, intro, keep = []) {
  const key = keyOf(intro.entity);
  if ((p.hidden || []).includes(intro.id) || (p.known || []).includes(intro.id)) return true;
  if (intro.story) { if ((p.savedStories || []).includes(intro.story)) return true; }
  else if (intro.entity && isFollowing(p, intro.entity) && !keep.includes(key)) return true;
  return !!(key && onIds(p.muteSet).includes(key));
}
// College football has no player pages with updates on Home, so its popular choices are teams:
// the CFP Selection Committee's top teams (Dec 1 2026 release), in committee order.
const TOP_TEAMS = ["Georgia Bulldogs", "Utah Utes", "Texas Longhorns", "Notre Dame Fighting Irish", "Tennessee Volunteers",
  "Miami Hurricanes", "Wake Forest Demon Deacons", "BYU Cougars"].map((name) => ({ type: "team", league: "ncaaf", id: name, name, team: "" }));
const popularRows = [...athletes, ...TOP_TEAMS];
const rowId = (e) => e.type + "-" + e.id;
const teamName = (e) => (e.type === "team" ? e.name : e.team);
const followText = (id) => "Shown because you follow " + (["nfl", "nba", "nhl", "mlb"].includes(id) ? "the " : "") + choiceById[id].label + ".";
// Current players (or college teams) in the chosen leagues, the home state's first. athletes.json
// is in popularity order for the NFL and NBA; NHL rows are in 2026-27 points order and MLB rows in
// 2026 OPS order (400+ plate appearances), three for each team, from Legendary Picks' own stats.
function playerIntros(p, keep = [], limit = 3) {
  const chosen = popularRows.filter((a) => (p.leagues || []).includes(a.league));
  const local = (a) => !!p.homeState && teamState.get(teamName(a)) === p.homeState;
  const out = [];
  for (const a of [...chosen.filter(local), ...chosen.filter((x) => !local(x))]) {
    const league = choiceById[a.league].label;
    const intro = { id: rowId(a), entity: { type: a.type, league: a.league, id: String(a.id), name: a.name, team: a.team },
      kicker: [league], title: a.name, body: a.team, detail: a.team, sources: [], sports: [choiceById[a.league].sport], league: a.league, score: 0, rank: 0,
      reason: local(a) ? { code: "place", text: "Shown because this team plays in " + states[p.homeState] + "." }
        : { code: "league", text: followText(a.league) } };
    if (excluded(p, intro, keep)) continue;
    if (out.push(intro) === limit) break;
  }
  return out;
}
// The name to show for a hidden or known suggestion, curated or a player.
function introTitle(id) {
  const found = introById[id] || popularRows.find((a) => rowId(a) === id);
  return found ? (found.title || found.name).split(" · ")[0] : id;
}
// `activity` is activity.cjs scores(); the baseline ignores it.
function rankIntros(p, { verified = {}, activity = null, arm = "baseline", now = Date.now(), fact = null, keep = [] } = {}) {
  const useActivity = arm === "activity" && !p.activityOff && activity;
  const liked = sportsOf(p.leagues || []);
  const less = onIds(p.lessSet).map((id) => introById[id]).filter(Boolean);
  const rows = [];
  for (const intro of INTROS) {
    if (!live(intro, verified, now) || excluded(p, intro, keep)) continue;
    const place = placeTie(intro, p), school = schoolTie(intro, p);
    const chosenLeague = intro.league && (p.leagues || []).includes(intro.league);
    const related = !chosenLeague && (intro.sports || []).some((s) => liked.includes(s));
    let overlap = false;
    if (intro.seasons && school) {
      const input = (p.inputs || []).find((a) => a.kind === "school" && String(a.schoolId) === school);
      overlap = !!(input && input.start && input.end && +input.start <= intro.seasons[1] && +input.end >= intro.seasons[0]);
    }
    if (!place && !school && !chosenLeague && !related) continue;
    if (intro.dated && !place && !school) continue; // an old story needs a tie to the fan, not just the sport
    let score = (place ? 4 : 0) + (school ? (overlap ? 7 : 3) : 0) + (place && school ? 2 : 0) +
      (chosenLeague ? 3 : related ? 1 : 0);
    if (fact && fact.intro === intro.id) score += 5;
    score -= 1.5 * less.filter((l) => l.id !== intro.id && (l.sports || []).some((s) => (intro.sports || []).includes(s))).length;
    let fromActivity = 0;
    if (useActivity) {
      const sportScore = Math.max(0, ...(intro.sports || []).map((s) => activity.sport[s] || 0));
      fromActivity = Math.min(2, sportScore * 0.5) + Math.min(1.5, (activity.entity[keyOf(intro.entity)] || 0) * 0.5);
      score += fromActivity;
    }
    const reason = place ? { code: "place", text: "Shown because you’re from " + place.city + "." }
      : school ? { code: overlap ? "season" : "school", text: "Shown because you went to " + schoolName(school) + (overlap ? " while " + intro.entity.name + " played there." : ".") }
      : fromActivity >= 1 && activity.explain ? { code: "activity", text: activity.explain }
      : chosenLeague ? { code: "league", text: "Shown because you follow the " + choiceById[intro.league].label + "." }
      : { code: "related", text: "Shown because you follow " + SPORT_WORD[(intro.sports || []).find((s) => liked.includes(s))] + "." };
    rows.push({ ...intro, score, reason, rank: 0 });
  }
  rows.sort((a, b) => b.score - a.score || INTROS.indexOf(a) - INTROS.indexOf(b));
  // One familiar anchor and a surprise: if the first three share a sport and another sport is
  // waiting, the best of the other sport moves into third.
  if (rows.length > 3) {
    const first = rows.slice(0, 3).map((r) => (r.sports || [])[0]);
    if (first.every((s) => s === first[0])) {
      const i = rows.findIndex((r, n) => n >= 3 && (r.sports || [])[0] !== first[0]);
      if (i > 0) rows.splice(2, 0, rows.splice(i, 1)[0]);
    }
  }
  // With no sourced introduction for this fan, a current player from a chosen league leads.
  if (!rows.length) rows.push(...playerIntros(p, keep));
  const version = useActivity ? RANKING.activity : RANKING.baseline;
  return rows.map((r, i) => ({ ...r, rank: i + 1, version }));
}
// "More to follow" under the lead: its related records first, then other ranked ones, then
// popular choices from the chosen leagues. Every row is followable and opens a page.
function moreToFollow(p, lead, ranked, limit = 6) {
  const out = [];
  const seen = new Set(lead && lead.entity ? [keyOf(lead.entity)] : []);
  const push = (row) => {
    const k = keyOf(row.entity);
    if (!k || seen.has(k) || !destination(row.entity)) return;
    seen.add(k);
    out.push(row);
  };
  for (const id of (lead && lead.related) || []) {
    const r = ranked.find((x) => x.id === id);
    if (r) push(r);
  }
  for (const r of ranked) if (r !== lead) push(r);
  for (const row of popular(p)) if (!excluded(p, row, [keyOf(row.entity)])) push(row);
  return out.slice(0, limit);
}
function popular(p) {
  const rows = [];
  for (const id of p.leagues || []) {
    const e = leagueEntity(id);
    if (e) rows.push({ id: "league-" + id, entity: e, title: e.name, detail: "Scores and news on Home" });
  }
  const home = p.homeState;
  popularRows.filter((a) => home && (p.leagues || []).includes(a.league) && teamState.get(teamName(a)) === home).slice(0, 3)
    .reverse().forEach((a) => rows.unshift({ id: rowId(a), entity: a, title: a.name, detail: (a.team || choiceById[a.league].label) + " · plays in " + states[home] }));
  for (const id of ["nfl", "nba", "nhl", "mlb", "ncaaf"]) {
    if (!(p.leagues || []).includes(id)) continue;
    popularRows.filter((a) => a.league === id).slice(0, 3)
      .forEach((a) => rows.push({ id: rowId(a), entity: a, title: a.name, detail: a.team || choiceById[id].label }));
  }
  return rows;
}
// Screen 3 search over athletes and teams the app can open.
function searchFollowable(query, limit = 8) {
  const q = fold(query || "");
  if (q.length < 2) return [];
  const rows = [];
  for (const a of athletes) if (fold(a.name).includes(q)) rows.push({ id: "athlete-" + a.id, entity: a, title: a.name, detail: [a.league.toUpperCase(), a.team].join(" · ") });
  for (const [team, league] of teamLeague) if (fold(team).includes(q)) rows.push({ id: "team-" + team, entity: { type: "team", league, id: team, name: team }, title: team, detail: league.toUpperCase() });
  for (const i of INTROS) if (fold(i.title).includes(q) && !rows.some((r) => keyOf(r.entity) === keyOf(i.entity))) rows.push({ ...i, detail: i.detail || i.kicker?.join(" · ") });
  return rows.slice(0, limit);
}

// ---- Home ordering. Personalization orders eligible items inside each existing section. ----
function itemScore(item, p, activity) {
  const leagues = (p.leagues || []).flatMap((id) => choiceById[id]?.leagues.concat(id) || [id]);
  const names = followed(p).map((f) => fold(f.name));
  const text = " " + fold([item.title, item.headline, item.player, item.home?.name, item.away?.name,
    item.featured?.player, item.featured?.team].filter((x) => typeof x === "string").join(" ")) + " ";
  let score = 0;
  if (item.league && leagues.includes(item.league)) score += 2;
  if (names.some((n) => n && text.includes(" " + n + " "))) score += 3;
  if (activity && !p.activityOff) {
    const sport = leagueOfFeed(item.league)?.sport;
    score += Math.min(1, ((sport && activity.sport[sport]) || 0) * 0.25);
  }
  return score;
}
function order(list, p, activity) {
  return (list || []).map((item, i) => [item, i, itemScore(item, p, activity)])
    .sort((a, b) => b[2] - a[2] || a[1] - b[1]).map(([item]) => item);
}
// Live games stay first inside the score strip; finals and previews keep their own sections.
function personalizeFeed(feed, p, activity) {
  if (!feed) return feed;
  const strip = order(feed.scoreboard, p, activity);
  return {
    ...feed,
    scoreboard: [...strip.filter((g) => g.state === "in"), ...strip.filter((g) => g.state !== "in")],
    featuredGames: order(feed.featuredGames, p, activity),
    freeCards: order(feed.freeCards, p, activity),
    previews: order(feed.previews, p, activity),
    recaps: order(feed.recaps, p, activity),
    discoveries: order(feed.discoveries, p, activity),
    live: order(feed.live, p, activity),
    around: order(feed.around, p, activity),
  };
}

// ---- Account sync. Leagues, follows, hides, mutes and completion follow the account; hometown,
// schools and activity stay on the device. Merging is per key, newest change wins.
const SYNCED = ["followSet", "hideSet", "muteSet", "lessSet"];
function syncPayload(p) {
  return { v: 2, leagues: p.leagues, leaguesAt: p.leaguesAt || 0, completedAt: p.completedAt || 0,
    followSet: p.followSet || {}, hideSet: p.hideSet || {}, muteSet: p.muteSet || {}, lessSet: p.lessSet || {} };
}
function mergeSets(a = {}, b = {}) {
  const out = { ...a };
  for (const [k, v] of Object.entries(b)) if (!out[k] || (v && v.at > out[k].at)) out[k] = v;
  return out;
}
function mergeRemote(p, remote) {
  if (!remote || remote.v !== 2) return p;
  const next = { ...p };
  for (const name of SYNCED) next[name] = mergeSets(p[name], remote[name]);
  if ((remote.leaguesAt || 0) > (p.leaguesAt || 0) && Array.isArray(remote.leagues) && remote.leagues.length) {
    next.leagues = remote.leagues.filter((id) => choiceById[id]);
    next.leaguesAt = remote.leaguesAt;
  }
  const done = [p.completedAt, remote.completedAt].filter((t) => t > 0);
  next.completedAt = done.length ? Math.min(...done) : 0;
  if (next.completedAt && next.step !== "Home" && !p.editing) next.step = "Home";
  next.follows = onIds(next.followSet);
  next.hidden = onIds(next.hideSet);
  next.sports = sportLabels(next.leagues);
  return next;
}

module.exports = {
  LEAGUE_CHOICES, STEPS, RANKING, FACTS, INTROS, introTitle, choiceById, sportsOf, sportLabels, leagueOfFeed, sportOfCompetition,
  keyOf, followed, isFollowing, legacyEntity, setFollow, toggle, onIds, destination, webPath, leagueEntity, upgrade, nextStep, previousStep,
  searchHometown, hometownLabel, factFor, checksFor, verifyPwhl, armFor, rankIntros, moreToFollow, searchFollowable,
  personalizeFeed, syncPayload, mergeRemote, mergeSets, athletes,
};
