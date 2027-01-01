// LP's public feeds. Athlete keys always use internal player IDs, never ESPN IDs.
// Keep the source rows out of saved preferences. Only a deliberate follow is persisted.
const { keyOf, destination, leagueOfFeed, isFollowing } = require("./discovery.cjs");
const { teamState } = require("./coverage.cjs");
const { fold } = require("./directory.cjs");
const { resolveTeamLogo } = require("./teamLogos.cjs");

function alternate(...lists) {
  const out = [];
  for (let i = 0; lists.some(list => i < list.length); i++)
    for (const list of lists) if (list[i]) out.push(list[i]);
  return out;
}

function unique(rows) {
  const seen = new Set();
  return rows.filter(r => {
    if (!r || !destination(r.entity)) return false;
    const key = keyOf(r.entity);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function candidate(entity, detail) {
  if (typeof entity.name !== "string" || !entity.name.trim() || !entity.id || entity.name.length > 80) return null;
  return { id: entity.type + "-" + entity.id, entity, title: entity.name, detail, liveFeed: true };
}

function player(league, id, name, team, detail) {
  if (!Number.isSafeInteger(Number(id)) || Number(id) <= 0) return null;
  return candidate({ type: "athlete", league, id: String(id), name, ...(team ? { team } : {}) }, detail);
}

function searchPlayers(rows) {
  return unique((Array.isArray(rows) ? rows : []).map(a => {
    if (!a || !leagueOfFeed(a.league) || a.league === "pwhl") return null;
    // In the UFC player feed "team" is the opponent.
    const team = ["ufc", "atp", "wta"].includes(a.league) ? null : a.team;
    return player(a.league, a.id, a.name, team, [a.league.toUpperCase(), team].filter(Boolean).join(" · "));
  }));
}

function tennisRows(data) {
  return unique(alternate(...["atp", "wta"].map(tour => {
    const ranking = data?.tours?.find(t => t.tour === tour);
    return (ranking?.rankings || []).map(a => {
      const row = player(tour, a.player_id, a.player_name, null, tour.toUpperCase() + " · World No. " + a.rank);
      if (row && /^\d+$/.test(a.espn_athlete_id))
        row.entity.portrait = "https://a.espncdn.com/combiner/i?img=/i/headshots/tennis/players/full/" + a.espn_athlete_id + ".png&w=160&h=116";
      return row;
    });
  })));
}

function contenders(data) {
  const lists = ["men", "women"].map(group => (data?.pound_for_pound?.[group] || [])
    .filter(f => f.rank > 0 && f.fighter).slice(0, 3)
    .map(f => ({ ...f, detail: (group === "men" ? "Men’s" : "Women’s") + " pound-for-pound · No. " + f.rank })));
  return alternate(...lists);
}

function fighterRow(f, hits) {
  const matches = searchPlayers(hits).filter(r => r.entity.league === "ufc" && fold(r.title) === fold(f.fighter));
  return matches.length === 1 ? { ...matches[0], detail: f.detail } : null;
}

function clubRows(league, data) {
  if (league !== "pwhl" && data?.league !== league) return [];
  const groups = Array.isArray(data) ? [data] : data.groups?.map(g => g.rows) || [data.teams || []];
  return unique(alternate(...groups).map(t => {
    const id = league === "pwhl" ? t.team_id : t.name;
    if (!id || !resolveTeamLogo(league, t)) return null;
    const entity = { type: "team", league, name: t.name, id: String(id) };
    return candidate(entity, league === "pwhl" && t.games_played ? t.games_played + " games · " + t.points + " pts" : null);
  }));
}

function esportsRows(data, now = Date.now()) {
  const matches = (data?.matches || []).filter(m => !m.finished && (m.live || m.startTime >= now))
    .sort((a, b) => Number(!!b.live) - Number(!!a.live) || a.startTime - b.startTime);
  return unique(matches.flatMap(m => ["A", "B"].map(side => {
    const name = m["team" + side], logo = m["logo" + side];
    if (!name || /^(tbd|bye|unknown|winner |loser )/i.test(name)) return null;
    // A game-specific team is identified by its published PandaScore team ID.
    const id = logo?.match(/^https:\/\/cdn-api\.pandascore\.co\/images\/team\/image\/(\d+)\//)?.[1];
    if (!id) return null;
    return candidate({ type: "team", league: "esports", name, id: "ps" + id, logo, detail: m.title }, m.title);
  })));
}

function leaderRows(league, data) {
  if (data?.league !== league) return [];
  return unique((data.leaders || []).map(a => player(league, a.player_id, a.name, a.team,
    [a.team, data.season].filter(Boolean).join(" · "))));
}

async function loadLeague(league, get, now = Date.now()) {
  if (league === "tennis") return tennisRows(await get("/tennis/rankings?tour=all&limit=6"));
  if (league === "ufc") {
    const ranked = contenders(await get("/ufc/rankings"));
    const hits = await Promise.allSettled(ranked.map(async f =>
      fighterRow(f, await get("/players/search?q=" + encodeURIComponent(f.fighter)))));
    return unique(hits.map(h => h.value));
  }
  if (league === "esports") return esportsRows(await get("/esports/upcoming"), now);
  const feeds = [get("/" + league + "/standings").then(data => clubRows(league, data))];
  if (!["pwhl", "ligamx"].includes(league))
    feeds.push(get("/" + league + "/leaders?limit=6").then(data => leaderRows(league, data)));
  const results = await Promise.allSettled(feeds);
  const [clubs, players] = results.map(r => r.value || []);
  return unique(alternate(clubs, players || []));
}

// Keep the personal story, local and school ties, and the original ordering within
// each league. Give each selected league a turn before repeating one.
function combine(p, ranked, base, feeds, kept) {
  const lead = ranked[0];
  const pool = unique([...base, ...p.leagues.flatMap(id => feeds[id] || [])]).filter(r => {
    const key = keyOf(r.entity);
    return key !== keyOf(lead?.entity) && !(p.hidden || []).includes(r.id) && !(p.known || []).includes(r.id)
      && !p.muteSet?.[key]?.on && (!isFollowing(p, key) || kept.includes(key));
  });
  const buckets = new Map();
  for (const r of pool) {
    const id = leagueOfFeed(r.entity.league)?.id;
    if (!buckets.has(id)) buckets.set(id, []);
    buckets.get(id).push(r);
  }
  const ids = [...new Set([...p.leagues, ...buckets.keys()])];
  const personal = pool.filter(r => r.reason && ["place", "school", "season", "activity", "related"].includes(r.reason.code));
  const ordered = ids.map(id => (buckets.get(id) || []).filter(r => !personal.includes(r))
    .sort((a, b) => Number(local(b, p)) - Number(local(a, p))));
  const rows = alternate(...ordered);
  const represented = new Set([lead, ...personal].map(r => leagueOfFeed(r?.entity.league)?.id));
  const first = ordered.filter((list, i) => list.length && !represented.has(ids[i])).map(list => list[0]);
  return unique([...personal, ...first, ...rows]).slice(0, Math.max(6, personal.length + first.length));
}

function local(r, p) {
  const e = r.entity;
  return !!p.homeState && teamState.get(e.type === "team" ? e.name : e.team) === p.homeState;
}

module.exports = { loadLeague, combine, searchPlayers, tennisRows, contenders, fighterRow, esportsRows, unique };
