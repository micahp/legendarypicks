// Presentation only. Keep the ranked records intact for follow, attribution and feedback.
const { choiceById, keyOf, sportsOf, INTROS, searchFollowable, moreToFollow, isFollowing } = require("./discovery.cjs");
const { states, fold } = require("./directory.cjs");
const { teamState } = require("./coverage.cjs");

function heading(row, p) {
  const e = row.entity;
  const code = row.reason?.code;
  if (code === "school" || code === "season") {
    const school = row.schools?.find(id => p.inputs.some(a => String(a.schoolId) === id));
    const name = p.inputs.find(a => school && String(a.schoolId) === school)?.name;
    return school === "228778" ? "From UT Austin" : name ? "From " + name : "From your school";
  }
  if (code === "place" && row.places) return "From " + p.hometown;
  if (code === "activity") return "Based on your activity";
  const team = e.type === "team" ? e.name : e.team;
  if (!code || code === "place") {
    if (p.homeState && teamState.get(team) === p.homeState) return "Around " + states[p.homeState];
  }
  if (code === "related") {
    const sport = row.sports.find(s => sportsOf(p.leagues).includes(s));
    if (sport) return "Because you follow " + sport;
  }
  if (e.type === "league") return "Related leagues";
  const league = choiceById[e.league]?.label || "";
  return (league + (e.type === "team" ? " teams" : " players")).trim();
}

// The shared web picker also offers selected leagues. Filter before the mobile
// six-row limit so those rows cannot crowd out new athletes and teams.
function suggestions(p, ranked, kept = []) {
  return moreToFollow(p, ranked[0], ranked, Infinity).filter(row => {
    const e = row.entity;
    const justFollowed = kept.includes(keyOf(e));
    if (e.type === "league" && p.leagues.includes(e.id)) return justFollowed && !!row.reason;
    return justFollowed || !isFollowing(p, e);
  }).slice(0, 6);
}

function sections(rows, p, lead) {
  const groups = new Map();
  for (const row of rows) {
    const label = heading(row, p);
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(row);
  }
  const first = lead && !lead.story ? heading(lead, p) : null;
  return Array.from(groups, ([label, items]) => ({ label, items, showHeading: label !== first }))
    .sort((a, b) => Number(a.showHeading) - Number(b.showHeading));
}

function subtitle(row) {
  if (row.story) {
    // A story's subject can differ from the actual follow target.
    return row.entity.type === "team" ? row.title : row.title.split(" · ").slice(1).join(" · ");
  }
  if (row.id === "pwhl-janecke") return "Vegas’ first-ever draft pick";
  if (row.id === "pwhl-vanguards") return "PWHL · Las Vegas";
  if (row.entity.type === "league" && !row.detail) return "Scores and news on Home";
  if (row.entity.type === "team" && row.entity.league === "ncaaf") return null;
  return row.detail?.split(" · plays in ")[0] || row.entity.team || choiceById[row.entity.league]?.label;
}

function markFor(e) {
  if (e.type === "team") return "team";
  if (e.type === "league") return e.id === "pwhl" ? "pwhl" : "sport";
  return keyOf(e);
}

// Story titles can omit the actual team name (e.g. Tony Hills follows Texas).
function discoverySearch(query) {
  const rows = searchFollowable(query);
  const q = fold(query);
  if (q.length < 2) return rows;
  for (const intro of INTROS) {
    if (rows.length >= 8) break;
    if (!intro.story || intro.entity.type !== "team" || !fold(intro.entity.name).includes(q)) continue;
    if (!rows.some(r => keyOf(r.entity) === keyOf(intro.entity))) rows.push(intro);
  }
  return rows;
}

module.exports = { suggestions, heading, sections, subtitle, markFor, discoverySearch };
