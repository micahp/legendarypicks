const { states, colleges, schools, fold, sports } = require("./directory.cjs");
// Team markets, keyed by LP scoreboard names. Never classify by substring
// (e.g. Kansas City, Missouri vs Kansas or Washington, DC vs Washington).
const markets = {
  AZ: "Arizona Cardinals|Phoenix Suns|Arizona Diamondbacks",
  CA: "Los Angeles Rams|Los Angeles Chargers|San Francisco 49ers|Golden State Warriors|LA Clippers|Los Angeles Clippers|Los Angeles Lakers|Sacramento Kings|Los Angeles Angels|Los Angeles Dodgers|Athletics|San Diego Padres|San Francisco Giants|Anaheim Ducks|Los Angeles Kings|San Jose Sharks|LA Galaxy|Los Angeles FC|San Diego FC|San Jose Earthquakes",
  CO: "Denver Broncos|Denver Nuggets|Colorado Avalanche|Colorado Rockies|Colorado Rapids",
  DC: "Washington Commanders|Washington Wizards|Washington Nationals|Washington Capitals|DC United|D.C. United",
  FL: "Miami Dolphins|Jacksonville Jaguars|Tampa Bay Buccaneers|Miami Heat|Orlando Magic|Miami Marlins|Tampa Bay Rays|Florida Panthers|Tampa Bay Lightning|Inter Miami CF|Orlando City|Orlando City SC",
  GA: "Atlanta Falcons|Atlanta Hawks|Atlanta Braves|Atlanta United|Atlanta United FC",
  IL: "Chicago Bears|Chicago Bulls|Chicago White Sox|Chicago Cubs|Chicago Blackhawks|Chicago Fire FC",
  IN: "Indianapolis Colts|Indiana Pacers",
  KS: "Sporting Kansas City",
  LA: "New Orleans Saints|New Orleans Pelicans",
  MA: "New England Patriots|Boston Celtics|Boston Red Sox|Boston Bruins|New England Revolution",
  MD: "Baltimore Ravens|Baltimore Orioles",
  MI: "Detroit Lions|Detroit Pistons|Detroit Red Wings|Detroit Tigers",
  MN: "Minnesota Vikings|Minnesota Timberwolves|Minnesota Twins|Minnesota Wild|Minnesota United|Minnesota United FC",
  MO: "Kansas City Chiefs|Kansas City Royals|St. Louis Cardinals|St. Louis Blues|St. Louis City|St. Louis CITY SC",
  NC: "Carolina Panthers|Charlotte Hornets|Carolina Hurricanes|Charlotte FC",
  NJ: "New Jersey Devils",
  NV: "Las Vegas Raiders|Vegas Golden Knights",
  NY: "Buffalo Bills|New York Jets|New York Giants|Brooklyn Nets|New York Knicks|New York Yankees|New York Mets|Buffalo Sabres|New York Rangers|New York Islanders|New York City FC|Red Bull New York|New York Red Bulls",
  OH: "Cleveland Browns|Cincinnati Bengals|Cleveland Cavaliers|Cleveland Guardians|Cincinnati Reds|Columbus Blue Jackets|FC Cincinnati|Columbus Crew",
  OK: "Oklahoma City Thunder",
  OR: "Portland Trail Blazers|Portland Timbers",
  PA: "Philadelphia Eagles|Pittsburgh Steelers|Philadelphia 76ers|Philadelphia Phillies|Pittsburgh Pirates|Philadelphia Flyers|Pittsburgh Penguins|Philadelphia Union",
  TN: "Tennessee Titans|Memphis Grizzlies|Nashville Predators|Nashville SC",
  TX: "Houston Texans|Dallas Cowboys|Houston Rockets|Dallas Mavericks|San Antonio Spurs|Houston Astros|Texas Rangers|Dallas Stars|Houston Dynamo FC|Austin FC|FC Dallas",
  UT: "Utah Jazz|Utah Mammoth|Real Salt Lake",
  WA: "Seattle Seahawks|Seattle Mariners|Seattle Kraken|Seattle Sounders FC",
  WI: "Green Bay Packers|Milwaukee Bucks|Milwaukee Brewers",
};
const teamState = new Map();
for (const [state, names] of Object.entries(markets))
  for (const team of names.split("|")) teamState.set(team, state);
for (const [id, [, team]] of Object.entries(colleges))
  if (team) teamState.set(team, schools[id][2]);
// Dec 13 2026 snapshot. Sleeper /v1/players/{nfl,nba}, matched to LP
// by unique normalized full name, league and team. College denotes a
// reported affiliation, not a degree or full transfer history.
const athletes = require("./athletes.json").map(
  ([id, name, league, team, school]) => ({
    id,
    name,
    league,
    team,
    school,
    // The typed follow key (mobile/discovery.cjs keyOf): one identity across every screen.
    follow: "athlete:" + league + ":" + id,
  }),
);
// Followed athletes the Player screen can open, from the typed follow state.
function followedAthletes(p) {
  return Object.entries(p.followSet || {})
    .filter(([, v]) => v && v.on && v.entity && v.entity.type === "athlete" && v.entity.league !== "pwhl")
    .map(([key, v]) => athletes.find((a) => a.follow === key) || { id: Number(v.entity.id) || v.entity.id, name: v.entity.name, league: v.entity.league, team: v.entity.team, follow: key });
}
// Teams followed by name, as the scoreboards name them.
function followedTeams(p) {
  return Object.values(p.followSet || {}).filter((v) => v && v.on && v.entity && v.entity.type === "team").map((v) => v.entity.name);
}
function region(p, school) {
  const state = p.homeState;
  const [, team, nick] = colleges[school?.schoolId] || [];
  const teams = school
    ? team
      ? [team]
      : []
    : [...teamState].filter(([, s]) => s === state).map(([t]) => t);
  const title = school ? (nick ? "Your " + nick : school.name) : states[state];
  const likes = p.sports.flatMap((s) => sports[s] || []);
  const local = (t) =>
    !school && p.hometown && fold(t).includes(fold(p.hometown));
  const priority = (a) =>
    ((p.follows || []).includes(a.follow) ? 8 : 0) +
    (likes.includes(a.league) ? 4 : 0) +
    (local(a.team) ? 2 : 0);
  const people = athletes
    .filter((a) =>
      school
        ? a.school && a.school === school.schoolId
        : teams.includes(a.team),
    )
    .sort((a, b) => priority(b) - priority(a));
  return { school, teams, title, people, local };
}
function scoreboard(rows, p, area) {
  const likes = p.sports.flatMap((s) => sports[s] || []);
  const priority = (g) =>
    (g.state === "Live" ? 32 : 0) +
    (g.teams.some((t) => followedTeams(p).includes(t)) ? 16 : 0) +
    (likes.includes(g.league) ? 8 : 0) +
    (area && g.teams.some(area.local) ? 4 : 0) +
    (g.state === "Scheduled" ? 2 : 0);
  return rows
    .filter((g) => !area || g.teams.some((t) => area.teams.includes(t)))
    .sort(
      (a, b) =>
        priority(b) - priority(a) ||
        (a.state === "Final" ? b.time - a.time : a.time - b.time),
    );
}
function headlines(data, area) {
  const mentions = new Set(
    [...area.teams, ...area.people.map((a) => a.name)].map(
      (n) => " " + fold(n) + " ",
    ),
  );
  const rows = [];
  for (const [league, feed] of Object.entries(data.leagues)) {
    const teams = area.teams.filter((t) => !collegesByTeam.has(t));
    for (const article of [...feed.narratives, ...feed.granular]) {
      if (
        !article.headline ||
        !/^https?:\/\//i.test(article.url) ||
        !Date.parse(article.published)
      )
        continue;
      const title = " " + fold(article.headline) + " ";
      if (
        [...mentions].some((m) => title.includes(m)) ||
        mentions.has(" " + fold(article.key_player || "") + " ") ||
        ((league === "nfl" || league === "nba") &&
          teams.some(
            (t) =>
              athletes.some((a) => a.team === t && a.league === league) &&
              title.includes(" " + fold(t.split(" ").pop()) + " "),
          ))
      )
        rows.push(article);
    }
  }
  return [...new Map(rows.map((a) => [a.url, a])).values()].sort(
    (a, b) => Date.parse(b.published) - Date.parse(a.published),
  );
}
const collegesByTeam = new Set(Object.values(colleges).map(([, team]) => team));
module.exports = { region, scoreboard, headlines, athletes, followedAthletes, followedTeams, teamState };
