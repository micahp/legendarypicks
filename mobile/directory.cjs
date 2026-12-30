// Census 2024 national place and county subdivision gazetteers (towns),
// plus Alief and NYC boroughs. School keys are NCES IPEDS HD2024 UNITIDs
// (0 is the pilot's Elsik High School). Searches never leave the device.
const cities = require("./cities.json");
const schools = require("./schools.json");
const colleges = require("./collegeTeams.json");
const states = {
  AL: "Alabama",
  AK: "Alaska",
  AZ: "Arizona",
  AR: "Arkansas",
  CA: "California",
  CO: "Colorado",
  CT: "Connecticut",
  DE: "Delaware",
  DC: "District of Columbia",
  FL: "Florida",
  GA: "Georgia",
  HI: "Hawaii",
  ID: "Idaho",
  IL: "Illinois",
  IN: "Indiana",
  IA: "Iowa",
  KS: "Kansas",
  KY: "Kentucky",
  LA: "Louisiana",
  ME: "Maine",
  MD: "Maryland",
  MA: "Massachusetts",
  MI: "Michigan",
  MN: "Minnesota",
  MS: "Mississippi",
  MO: "Missouri",
  MT: "Montana",
  NE: "Nebraska",
  NV: "Nevada",
  NH: "New Hampshire",
  NJ: "New Jersey",
  NM: "New Mexico",
  NY: "New York",
  NC: "North Carolina",
  ND: "North Dakota",
  OH: "Ohio",
  OK: "Oklahoma",
  OR: "Oregon",
  PA: "Pennsylvania",
  RI: "Rhode Island",
  SC: "South Carolina",
  SD: "South Dakota",
  TN: "Tennessee",
  TX: "Texas",
  UT: "Utah",
  VT: "Vermont",
  VA: "Virginia",
  WA: "Washington",
  WV: "West Virginia",
  WI: "Wisconsin",
  WY: "Wyoming",
};
function fold(value) {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[.’']/g, "")
    .replace(/\ba and m\b/g, "a m")
    .replace(/\bsaint\b/g, "st")
    .replace(/\bfort\b/g, "ft")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}
const aliases = {
  228778: [
    "UT",
    "UT Austin",
    "University of Texas",
    "Texas Austin",
    "UTATX",
    "U of T",
  ],
  225511: ["U of H", "UH", "UHouston"],
  228723: ["TAMU", "Texas AM", "Aggies"],
  225432: ["UHD"],
  110635: ["UC Berkeley", "Cal"],
  110662: ["UC Los Angeles"],
  145637: ["UIUC"],
  199120: ["UNC", "UNC Chapel Hill"],
  174066: ["UMN", "Minnesota Twin Cities"],
  170976: ["UMich"],
  204796: ["OSU"],
  214777: ["PSU"],
  207500: ["OU"],
  228459: ["TXST"],
  229115: ["TTU"],
  221999: ["UT Knoxville"],
  100751: ["Bama"],
};
function entry(id, name, detail, terms = [], state = "") {
  const keys = [name, ...terms].filter(Boolean).map(fold);
  return {
    id,
    name,
    detail,
    state,
    keys,
    words: keys.map((k) => k.split(" ")),
    compact: keys.map((k) => k.replace(/ /g, "")),
  };
}
const stateList = Object.entries(states).map(([code, name]) =>
  entry(code, name, code, code === "DC" ? [code, "Washington DC"] : [code]),
);
const schoolList = Object.entries(schools)
  .map(([id, [name, city, state, other]]) => {
    const [short, team, nick] = colleges[id] || [];
    const common = name.replace(/^The /, "").replace(/-Main Campus$/, "");
    const initials = common
      .split(/[\s-]+/)
      .filter((w) => /^[A-Z]/.test(w))
      .map((w) => w[0])
      .join("");
    return entry(
      id,
      common,
      [nick, city + ", " + state].filter(Boolean).join(" · "),
      [
        name,
        common.replace(/^University of Texas at /, "UT "),
        common.replace(/^University of California-/, "UC "),
        short,
        team,
        nick,
        ...(aliases[id] || []),
        ...other.split(/[,;|]/),
        initials,
        city + " " + state,
      ],
      state,
    );
  })
  .sort((a, b) => a.name.localeCompare(b.name));
let lastState, cityList;
function directory(kind, state) {
  if (kind === "state") return stateList;
  if (kind === "school") return schoolList;
  if (!states[state]) return [];
  if (state !== lastState) {
    lastState = state;
    cityList = cities[state].map((name) =>
      entry(name, name, state, [
        name + " " + state,
        name + " " + states[state],
        name === "New York" ? "NYC" : "",
      ]),
    );
  }
  return cityList;
}
function searchDirectory(kind, query, state) {
  const terms = fold(query),
    compact = terms.replace(/ /g, ""),
    words = terms.split(" ");
  const rows = directory(kind, state);
  if (!terms) return rows;
  const buckets = Array.from({ length: 15 }, () => []);
  for (const item of rows) {
    let score;
    if (item.keys[0] === terms) score = 0;
    else if (item.compact.includes(compact)) score = 1;
    else if (
      item.keys[0].startsWith(terms) ||
      colleges[item.id]?.[0].toLowerCase().startsWith(terms)
    )
      score = 2;
    else if (item.compact.some((key) => key.startsWith(compact))) score = 3;
    else if (
      item.words.some((key) =>
        words.every((word) => key.some((w) => w.startsWith(word))),
      )
    )
      score = 4;
    else continue;
    buckets[
      score * 3 +
        (item.state === state && colleges[item.id]
          ? 0
          : colleges[item.id] || item.state === state
            ? 1
            : 2)
    ].push(item);
  }
  return buckets.flat();
}
function stateCode(value) {
  return Object.keys(states).find((code) =>
    [code.toLowerCase(), fold(states[code])].includes(fold(value || "")),
  );
}
function schoolFor(id) {
  const [name, city, state] = schools[id];
  return {
    id: "school/" + id,
    schoolId: id,
    name: name.replace(/^The /, ""),
    city,
    state,
    kind: "school",
    role: "Attended",
  };
}
const sports = {
  NFL: ["nfl"],
  NBA: ["nba"],
  UFC: ["ufc"],
  "College Football": ["ncaaf"],
  MLB: ["mlb"],
  NHL: ["nhl"],
  MLS: ["mls"],
  "Liga MX": ["ligamx"],
  Tennis: ["atp", "wta"],
  Esports: [],
  PWHL: ["pwhl"],
};
const legacy = {
  Football: ["NFL", "College Football"],
  Basketball: ["NBA"],
  MMA: ["UFC"],
  Baseball: ["MLB"],
  Soccer: ["MLS"],
  Hockey: ["NHL"],
  Tennis: ["Tennis"],
};
function preferences(saved = {}) {
  const p = {
    step: "Places",
    inputs: [],
    interests: [],
    follows: [],
    hidden: [],
    known: [],
    theme: "Dark",
    homeState: "",
    hometown: "",
    ...saved,
  };
  // Older versions saved "System" for everyone. Keep it only when the person picked it.
  if (p.theme === "System" && !p.themeChosen) p.theme = "Dark";
  if (p.sports) return p;
  p.sports = [
    ...new Set(
      p.interests.flatMap((i) =>
        i.startsWith("Now/") ? legacy[i.slice(4)] || [] : [],
      ),
    ),
  ];
  if (!["Places", "Schools", "Interests", "Home"].includes(p.step))
    p.step = ["Reveal", "Familiar faces"].includes(p.step) ? "Home" : "Places";
  const homes = p.inputs.filter(
    (a) => a.kind === "place" && a.role === "Grew up",
  );
  p.homeState = homes.map((a) => stateCode(a.name)).find(Boolean) || "";
  p.hometown = homes.find((a) => !stateCode(a.name))?.name || "";
  p.inputs = p.inputs.map((a) => {
    if (a.kind !== "school") return a;
    const matches = searchDirectory("school", a.name, p.homeState).filter((x) =>
      x.keys.includes(fold(a.name)),
    );
    const id =
      fold(a.name) === "ut"
        ? "228778"
        : matches.length === 1
          ? matches[0].id
          : null;
    return id ? { ...a, schoolId: id } : a;
  });
  return p;
}
module.exports = {
  states,
  schools,
  colleges,
  fold,
  searchDirectory,
  stateCode,
  schoolFor,
  sports,
  preferences,
};
