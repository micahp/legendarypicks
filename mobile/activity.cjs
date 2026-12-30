// Learning from activity across the app (MOBILE-ONBOARDING.md, "Learn from activity across the
// app"). Pure functions over a short local log; the app keeps the log per guest or account.
// Inferred interest stays weaker than explicit choices: nothing here ever creates a follow.
const WEIGHTS = { open: 1, read: 1.5, watch: 1.5, research: 1, pick: 1 };
const ENGAGEMENT = new Set(Object.keys(WEIGHTS));
const EXPLICIT = new Set(["follow", "unfollow", "hide", "less", "mute", "unmute", "known"]);
const SESSION_GAP_MS = 30 * 60 * 1000;     // a new session after 30 quiet minutes
const HALF_LIFE_DAYS = 14;                  // evidence halves every two weeks
const MAX_EVENTS = 400;
const DAY = 24 * 3600 * 1000;
const ACTION_WORDS = { open: "opened", read: "read", watch: "watched", research: "researched", pick: "picked" };
const THING = { open: "games and players", read: "stories", watch: "highlights", research: "props", pick: "games" };
const SPORT_WORD = { football: "football", basketball: "basketball", hockey: "hockey", mma: "MMA", baseball: "baseball",
  soccer: "soccer", tennis: "tennis", esports: "esports" };

// A league feed's sport family, for pages that do not load mobile/discovery.cjs.
const LEAGUE_SPORT = { nfl: "football", ncaaf: "football", nba: "basketball", nhl: "hockey", pwhl: "hockey", mlb: "baseball",
  mls: "soccer", ligamx: "soccer", ufc: "mma", atp: "tennis", wta: "tennis", tennis: "tennis", esports: "esports" };
const sportOfLeague = (league) => LEAGUE_SPORT[String(league || "").toLowerCase()] || null;

let counter = 0;
function eventId(now = Date.now()) {
  counter = (counter + 1) % 1e6;
  return now.toString(36) + "-" + counter.toString(36) + "-" + Math.random().toString(36).slice(2, 8);
}
// One deliberate action. `entity` is a typed key (discovery.cjs keyOf), `sport` its sport family.
// Stakes, sides, search text, places and schools are never part of an event.
function makeEvent({ action, entity = null, sport = null, surface = null, content = null, intro = null, now = Date.now(), id }) {
  if (!ENGAGEMENT.has(action) && !EXPLICIT.has(action) && action !== "impression") return null;
  const e = { id: id || eventId(now), at: now, action, entity, sport, surface, content };
  if (intro) e.intro = { id: intro.id, reason: intro.reason, rank: intro.rank, version: intro.version };
  return e;
}
// Retries and repeated renders arrive with the same id and are kept once.
function record(log, event, max = MAX_EVENTS) {
  if (!event || (log || []).some((e) => e.id === event.id)) return log || [];
  return [...(log || []), event].slice(-max);
}
function sessions(log) {
  const sorted = [...(log || [])].sort((a, b) => a.at - b.at);
  let n = 0, last = -Infinity;
  return sorted.map((e) => {
    if (e.at - last > SESSION_GAP_MS) n += 1;
    last = e.at;
    return { ...e, session: n };
  });
}
// Interest by entity and by sport. Each (session, entity, action) counts once, so ten opens in one
// sitting weigh what one does; visits across sessions add up and older ones fade.
function scores(log, now = Date.now()) {
  const entity = {}, sport = {}, actionsBySport = {}, sessionsBySport = {};
  const seen = new Set();
  for (const e of sessions(log)) {
    if (!ENGAGEMENT.has(e.action)) continue;
    const key = e.session + "|" + (e.entity || e.sport) + "|" + e.action;
    if (seen.has(key)) continue;
    seen.add(key);
    const w = WEIGHTS[e.action] * Math.pow(0.5, Math.max(0, now - e.at) / DAY / HALF_LIFE_DAYS);
    if (e.entity) entity[e.entity] = (entity[e.entity] || 0) + w;
    if (e.sport) {
      sport[e.sport] = (sport[e.sport] || 0) + w;
      const acts = (actionsBySport[e.sport] = actionsBySport[e.sport] || {});
      acts[e.action] = (acts[e.action] || 0) + 1;
      (sessionsBySport[e.sport] = sessionsBySport[e.sport] || new Set()).add(e.session);
    }
  }
  // Muted entities and "less like this" never gain from activity.
  for (const e of log || []) {
    if (e.action === "mute" && e.entity) delete entity[e.entity];
  }
  const top = Object.entries(sport).filter(([s]) => (sessionsBySport[s] || new Set()).size >= 2).sort((a, b) => b[1] - a[1])[0];
  let explain = null;
  if (top && top[1] >= 2) {
    const acts = Object.entries(actionsBySport[top[0]]).sort((a, b) => b[1] - a[1])[0][0];
    explain = "You’ve " + ACTION_WORDS[acts] + " several " + SPORT_WORD[top[0]] + " " + THING[acts] + ".";
  }
  return { entity, sport, explain };
}
// The earliest day a person engaged with an entity, and every later day: the 7- and 30-day
// measure counts a voluntary engagement on a different day from the follow.
function dayOf(ms) {
  return new Date(ms).toISOString().slice(0, 10);
}

module.exports = { sportOfLeague, WEIGHTS, SESSION_GAP_MS, HALF_LIFE_DAYS, MAX_EVENTS, makeEvent, record, scores, sessions, eventId, dayOf };
