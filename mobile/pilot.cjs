const texas = "https://texaslonghorns.com/";
const stories = [
  [
    "reyes",
    "Jordy Reyes",
    "Alief Houston",
    "Soccer Esports",
    "Houston Dynamo FC",
    "Dec 11, 2020",
    "From the stands to the squad",
    "He watched Dynamo matches with his parents at Robertson Stadium. Years later, the club signed him to represent Houston in eMLS.",
    "https://www.houstondynamofc.com/news/houston-dynamo-football-club-signs-h-town-native-jordy-reyes-emls-athlete",
    "Grew up in Alief, Houston",
  ],
  [
    "hills",
    "Tony Hills",
    "Alief Houston",
    "Football",
    "Texas Longhorns",
    "Apr 17, 2008",
    "From Elsik to Texas",
    "Hills took his football career from Elsik High School in Alief to the Texas Longhorns.",
    texas + "news/2008/4/17/041708aaa_863",
    "Elsik High School · Alief, Houston",
  ],
  [
    "nba:4066328",
    "Jarrett Allen",
    "",
    "Basketball",
    "Texas Longhorns",
    "2016–17",
    "One season in Austin",
    "Before his NBA career, Allen played center for Texas during the 2016–17 season.",
    texas + "sports/mens-basketball/roster/jarrett-allen/7040",
    "UT Austin · 2016–17",
  ],
  [
    "gideon",
    "Blake Gideon",
    "",
    "Football",
    "Texas Longhorns",
    "Jan 16, 2026",
    "Back on the Texas sideline",
    "Texas announced the former Longhorn’s return as defensive passing game coordinator and secondary coach.",
    texas +
      "news/2026/1/16/football-blake-gideon-returns-to-texas-as-defensive-passing-game-coordinator-and-secondary-coach",
    "UT Austin · coaching return",
  ],
].map(([id, name, places, sport, team, date, title, body, url, tie]) => ({
  id,
  name,
  places,
  sport,
  team,
  date,
  title,
  body,
  url,
  tie,
}));
function matches(s, a) {
  if (a.schoolId && a.schoolId !== "228778" && a.schoolId !== "0") return 0;
  if (a.kind === "place" && a.state && a.state !== "TX") return 0;
  const key = a.name.trim().toLowerCase();
  if (a.kind === "place")
    return s.places.toLowerCase().split(" ").includes(key) && key ? 4 : 0;
  if (["elsik", "elsik high school"].includes(key) && s.id === "hills")
    return 5;
  if (
    ![
      "ut",
      "ut austin",
      "university of texas at austin",
      "texas longhorns",
    ].includes(key) ||
    s.team !== "Texas Longhorns"
  )
    return 0;
  return s.id === "nba:4066328" &&
    a.start &&
    a.end &&
    +a.start <= 2017 &&
    +a.end >= 2016
    ? 7
    : 3;
}
function rank(p) {
  return stories
    .filter(
      (s) =>
        !p.hidden.includes(s.id) &&
        !p.known.includes(s.id) &&
        !(p.savedStories || p.follows || []).includes(s.id),
    )
    .map((s) => {
      const ties = p.inputs.filter((a) => matches(s, a));
      const sports = s.sport
        .split(" ")
        .filter((v) => p.interests.some((i) => i.endsWith("/" + v)));
      const team = Object.values(p.followSet || {}).some((v) => v && v.on && v.entity && v.entity.name === s.team);
      const score =
        Math.max(
          0,
          ...ties.filter((a) => a.kind === "place").map((a) => matches(s, a)),
        ) +
        Math.max(
          0,
          ...ties.filter((a) => a.kind === "school").map((a) => matches(s, a)),
        ) +
        Number(!!sports.length) +
        Number(team);
      return {
        ...s,
        score,
        reason:
          [
            ...ties.map(
              (a) =>
                a.role +
                " · " +
                a.name +
                (matches(s, a) === 7 ? " · overlapping season" : ""),
            ),
            ...sports,
            team ? s.team : null,
          ]
            .filter(Boolean)
            .join(" / ") || "Houston & Texas collection",
      };
    })
    .sort((a, b) => b.score - a.score);
}
function games(rows, league) {
  return rows
    .filter(
      (g) =>
        g.game_id &&
        g.home?.name &&
        g.away?.name &&
        (/(Z|[+-]\d\d:\d\d)$/.test(g.date) ||
          (g.date_precision === "day" && /^\d{4}-\d\d-\d\d$/.test(g.date))) &&
        Number.isFinite(Date.parse(g.date)),
    )
    .map((g) => {
      const status = String(g.status || "");
      const state = /delay|postpon|cancel|suspend/i.test(status)
        ? status
        : {
            pre: "Scheduled",
            in: "Live",
            // The PWHL feed has no `completed` flag; its status says Final.
            post: g.completed || /^final/i.test(status) ? "Final" : "Unknown",
          }[g.state] || "Unknown";
      const teams = [g.away.name, g.home.name];
      // The PWHL feed sends scores as strings ("4"); a blank or missing score stays unknown.
      const score = (t) => (t.score === "" || t.score == null ? NaN : Number(t.score));
      const scores =
        ["Live", "Final"].includes(state) &&
        [g.away, g.home].every((t) => Number.isFinite(score(t)));
      return {
        id: league + "/" + g.game_id,
        league,
        game_id: String(g.game_id),
        subtitle: typeof g.subtitle === "string" ? g.subtitle : null,
        competition_type: g.competition_type,
        home: g.home,
        away: g.away,
        rawState: g.state,
        completed: g.completed,
        date: g.date,
        detail: typeof g.status_detail === "string" ? g.status_detail : "",
        scores: scores ? [score(g.away), score(g.home)] : null,
        dayOnly: g.date_precision === "day",
        teams,
        state,
        time: Date.parse(
          g.date_precision === "day" ? g.date + "T12:00:00" : g.date,
        ),
        title: [g.away, g.home]
          .map((t) => t.name + (scores ? " " + score(t) : ""))
          .join(" at "),
      };
    });
}
module.exports = { stories, matches, rank, games };
