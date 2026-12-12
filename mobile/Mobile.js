import React, { useState, useEffect } from "react";
import {
  View,
  Text,
  ScrollView,
  TextInput,
  Pressable,
  StatusBar,
  Alert,
  Linking,
  Share,
  Modal,
  useColorScheme,
  AppState,
  KeyboardAvoidingView,
  Platform,
  Image,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Storage from "expo-sqlite/kv-store";
import { HOME } from "./navigation.cjs";
import { stories, rank, matches, games } from "./pilot.cjs";

const profiles = {
  hills: "player/10093?league=nfl",
  "nba:4066328": "player/29436?league=nba",
};
const key = "pilot.v1";
const defaults = {
  step: "Welcome",
  inputs: [],
  interests: [],
  follows: [],
  hidden: [],
  known: [],
  theme: "System",
};
const steps = [
  "Welcome",
  "Places",
  "Schools",
  "Interests",
  "Familiar faces",
  "Reveal",
];
const tabs = ["Home", "Scores", "Explore", "Profile"];
const roles = {
  Places: ["Grew up", "Live now", "Former home"],
  Schools: ["Attended", "Support", "Remember"],
};
const toggle = (xs, x) =>
  xs.includes(x) ? xs.filter((y) => y !== x) : [...xs, x];
const empty = { name: "", start: "", end: "" };
const dateKey = (d) =>
  [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("");
function load() {
  try {
    return { ...defaults, ...JSON.parse(Storage.getItemSync(key)) };
  } catch {
    return null;
  }
}
export default function Mobile({ ShellComponent }) {
  const [p, set] = useState(load);
  const system = useColorScheme();
  if (!p)
    return (
      <SafeAreaView>
        <Text onPress={() => set(load())}>
          Cannot read saved choices. Tap to retry.
        </Text>
      </SafeAreaView>
    );
  function save(change) {
    const next = { ...p, ...change };
    try {
      Storage.setItemSync(key, JSON.stringify(next));
      set(next);
    } catch {
      Alert.alert(
        "Could not save changes",
        "Check device storage and try again.",
      );
    }
  }
  return (
    <Experience
      {...{ p, save, ShellComponent }}
      dark={p.theme === "Dark" || (p.theme === "System" && system === "dark")}
    />
  );
}
function Experience({ p, save, dark, ShellComponent }) {
  const [tab, setTab] = useState("Home"),
    [edit, setEdit] = useState(null),
    [query, search] = useState(""),
    [scope, filter] = useState("Today"),
    [web, open] = useState(null);
  const [data, update] = useState(null),
    [refresh, reload] = useState(0),
    [seen, advance] = useState([]);
  const screen = edit || (p.step === "Home" ? tab : p.step);
  const i = steps.indexOf(screen);
  const [latest, setLatest] = useState(null);
  const tracksAllen = p.follows.includes("nba:4066328");
  useEffect(() => {
    if (screen !== "Home" || !tracksAllen) return;
    let active = true;
    setLatest(null);
    fetch(HOME + "api/" + profiles["nba:4066328"])
      .then((r) => r.json())
      .then((person) => {
        if (
          !active ||
          person.id !== 29436 ||
          person.name !== "Jarrett Allen" ||
          person.league !== "nba"
        )
          return;
        const game = person.recent_games?.[0];
        if (
          game?.date &&
          game.opponent &&
          Number.isFinite(game.stats?.PTS) &&
          Number.isFinite(game.stats?.REB)
        )
          setLatest(game);
      })
      .catch(() => {
        if (active) setLatest(null);
      });
    return () => {
      active = false;
    };
  }, [screen, tracksAllen, refresh]);
  const bg = dark ? "#0F0F11" : "white",
    surface = dark ? "#18181B" : "#F5F6F8",
    fg = dark ? "#E5E5E5" : "#0B0B0C",
    muted = dark ? "#ADB4BF" : "#525B69",
    accent = dark ? "#22C55E" : "#1677FF",
    line = dark ? "#27272A" : "#E3E3E6";
  useEffect(() => {
    if (!["Home", "Explore", "Familiar faces"].includes(screen)) return;
    const controller = new AbortController();
    const now = new Date(),
      yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    update(null);
    const timer = setTimeout(() => controller.abort(), 15000);
    let active = true;
    Promise.allSettled(
      ["nba", "ncaaf", "mls"].flatMap((l) =>
        [now, yesterday].map(async (day) => {
          const r = await fetch(
            HOME + "api/" + l + "/games?date=" + dateKey(day),
            { signal: controller.signal },
          );
          if (!r.ok) throw Error();
          return games(await r.json(), l);
        }),
      ),
    ).then((results) => {
      clearTimeout(timer);
      if (active)
        update({
          at: new Date(),
          failed: results.some((r) => r.status === "rejected"),
          rows: [
            ...new Map(
              results.flatMap((r) => r.value || []).map((g) => [g.id, g]),
            ).values(),
          ],
        });
    });
    const tick = setInterval(() => reload((x) => x + 1), 60000);
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active") reload((x) => x + 1);
    });
    return () => {
      active = false;
      clearTimeout(timer);
      clearInterval(tick);
      controller.abort();
      sub.remove();
    };
  }, [screen, refresh]);
  const text = (value, size = 16, bold = false, color = fg) => (
    <Text
      style={{
        color,
        fontSize: size,
        fontWeight: bold ? "800" : "400",
        letterSpacing: size > 26 ? -1 : 0,
      }}
    >
      {value}
    </Text>
  );
  const btn = (label, onPress, selected = false, id = label) => (
    <Pressable
      key={id}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => ({
        opacity: pressed ? 0.6 : 1,
        backgroundColor: selected ? (dark ? accent : "#0959C8") : surface,
        borderRadius: 30,
        minHeight: 46,
        paddingHorizontal: 16,
        paddingVertical: 11,
        justifyContent: "center",
        alignItems: "center",
      })}
    >
      {text(label, 15, true, selected ? (dark ? bg : "white") : fg)}
    </Pressable>
  );
  const row = (children) => (
    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
      {children}
    </View>
  );
  const shelf = (children) => (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      contentContainerStyle={{ gap: 8 }}
    >
      {children}
    </ScrollView>
  );
  const field = (label, value, onChangeText, numeric = false) => (
    <TextInput
      accessibilityLabel={label}
      placeholder={label}
      placeholderTextColor={muted}
      value={value}
      onChangeText={onChangeText}
      keyboardType={numeric ? "number-pad" : "default"}
      maxLength={numeric ? 4 : 90}
      style={{
        padding: 15,
        backgroundColor: surface,
        color: fg,
        fontSize: 17,
        borderRadius: 14,
      }}
    />
  );
  const section = {
    gap: 12,
    paddingVertical: 18,
    borderTopWidth: 1,
    borderColor: line,
  };
  function go(to) {
    search("");
    advance([]);
    if (edit) setEdit(null);
    else {
      save({
        step: to,
        revealFrom: to === "Reveal" ? screen : null,
        revealFollows: to === "Reveal" ? p.follows : null,
      });
      setTab("Home");
    }
  }
  const home = () => go("Home");
  const following = (id) => p.follows.includes(id);
  const follow = (id, name = id) =>
    btn(
      (following(id) ? "✓ Following · " : "Follow ") + name,
      () => save({ follows: toggle(p.follows, id) }),
      following(id),
    );
  const account = () =>
    Alert.alert(
      "Saved on this device",
      "Account sign-in and sync are unavailable. Your choices stay on this device.",
    );
  const suggestions = rank(p);
  const scopeInput = p.inputs.find((a) => a.id === scope);
  const directory = [
    ...new Set([
      ...stories.map((s) => s.team),
      ...p.follows.filter((id) => !stories.some((s) => s.id === id)),
      ...(data?.rows || []).flatMap((g) => g.teams),
    ]),
  ];
  const people = p.follows
    .map((id) => stories.find((s) => s.id === id))
    .filter(Boolean);
  function story(s, discover = false) {
    return (
      <View key={s.id} style={section}>
        {text("ARCHIVE   /   " + s.date, 13, true, muted)}
        {text(s.name, 31, true)}
        {text(s.title, 21, true)}
        {text(s.body, 18)}
        {text(s.tie + " · " + s.team, 15, true, muted)}
        {s.reason && text("Because of " + s.reason, 15, false, muted)}
        {row([
          follow(s.id, s.name),
          profiles[s.id] && btn("Player profile", () => open(profiles[s.id])),
          btn("Read story ↗", () =>
            Linking.openURL(s.url).catch(() =>
              Alert.alert("Story unavailable"),
            ),
          ),
          btn("Share", () =>
            Share.share({ message: s.name + " — " + s.title + " " + s.url }),
          ),
        ])}
        {discover &&
          row([
            btn("Why this?", () =>
              Alert.alert(s.reason, s.tie + " · " + s.date + " · " + s.team),
            ),
            btn("Already knew them", () => save({ known: [...p.known, s.id] })),
            btn("Less like this", () => save({ hidden: [...p.hidden, s.id] })),
          ])}
      </View>
    );
  }
  const searchField = field(
    "Search people, schools, places or teams",
    query,
    search,
  );
  const contains = (str) =>
    str.toLowerCase().includes(query.trim().toLowerCase());
  const list = stories.filter((s) =>
    contains([s.name, s.tie, s.team, s.sport, s.places].join(" ")),
  );
  const results = (
    <>
      {searchField}
      {row(
        ["Alief", "Houston", "UT Austin", "Elsik"].map((x) =>
          btn(x, () => search(x)),
        ),
      )}
      {list.map((s) => story(s))}
      {directory.filter(contains).map((t) => (
        <View key={t}>{follow(t)}</View>
      ))}
      {!list.length &&
        !directory.some(contains) &&
        text("No matches in this collection.")}
      {!data
        ? text("Loading teams…")
        : data.failed &&
          btn("Some teams unavailable · Retry", () => reload(refresh + 1))}
    </>
  );
  const [draft, change] = useState(empty),
    [period, choose] = useState("Now");
  const school = i === 2,
    kind = school ? "school" : "place";
  const role = draft.role || roles[screen]?.[0];
  const next = () => {
    change(empty);
    go(steps[i + 1]);
  };
  function add() {
    const name = draft.name.trim();
    if (!name) return Alert.alert("Enter a name");
    const { start, end } = draft;
    if (
      (school &&
        [start, end].some(
          (y) =>
            y &&
            (!/^\d{4}$/.test(y) || +y < 1800 || +y > new Date().getFullYear()),
        )) ||
      (start && end && +start > +end)
    )
      return Alert.alert(
        "Check years",
        "Use four digits and put the earlier year first.",
      );
    const id = [kind, role, name.toLowerCase()].join("/");
    save({
      inputs: [
        ...p.inputs.filter((a) => a.id !== id && a.id !== draft.id),
        { id, kind, role, name, start, end },
      ],
    });
    change(empty);
    filter("Today");
  }
  const inputForm = (
    <>
      {text(
        school ? "Which schools mean something to you?" : "Where’s home?",
        33,
        true,
      )}
      {text(
        school
          ? "High school or college · years optional"
          : "Neighborhood, city or state",
        16,
        false,
        muted,
      )}
      {row(
        roles[screen]?.map((r) =>
          btn(
            (role === r ? "✓ " : "") + r,
            () => change({ ...draft, role: r }),
            role === r,
          ),
        ),
      )}
      {field(school ? "School name" : "Place name", draft.name, (name) =>
        change({ ...draft, name }),
      )}
      {row(
        (school
          ? ["UT Austin", "Elsik High School"]
          : ["Alief", "Houston", "Buda", "Texas"]
        )
          .filter((x) => x.toLowerCase().includes(draft.name.toLowerCase()))
          .map((x) => btn(x, () => change({ ...draft, name: x }))),
      )}
      {school && (
        <>
          {field(
            "From year",
            draft.start,
            (start) => change({ ...draft, start }),
            true,
          )}
          {field(
            "Through year",
            draft.end,
            (end) => change({ ...draft, end }),
            true,
          )}
        </>
      )}
      {btn(
        draft.id ? "Save changes" : school ? "Add school" : "Add place",
        add,
        !!draft.name.trim(),
      )}
      {p.inputs
        .filter((a) => a.kind === kind)
        .map((a) => (
          <View key={a.id} style={section}>
            {text(
              a.name +
                " · " +
                a.role +
                " " +
                [a.start, a.end].filter(Boolean).join("–"),
              18,
              true,
            )}
            {row([
              btn("Edit", () => change(a)),
              btn("Remove", () => {
                save({ inputs: p.inputs.filter((b) => b.id !== a.id) });
                filter("Today");
                change(empty);
              }),
            ])}
          </View>
        ))}
    </>
  );
  const pick = rank({ ...p, follows: p.revealFollows || p.follows }).find(
    (s) => !seen.includes(s.id) && s.score,
  );
  const discover = suggestions.find(
    (s) => !scopeInput || matches(s, scopeInput),
  );
  const relevance = (g) =>
    g.teams.some(following)
      ? 3
      : scopeInput
        ? 0
        : p.interests.includes(
              "Now/" +
                { nba: "Basketball", mls: "Soccer", ncaaf: "Football" }[
                  g.id.split("/")[0]
                ],
            )
          ? 1
          : 0;
  const events = (data?.rows || []).filter(
    (g) =>
      scope === "Today" ||
      (scope === "Following"
        ? g.teams.some(following)
        : scopeInput &&
          g.teams.some((t) =>
            stories.some(
              (s) =>
                matches(s, scopeInput) &&
                s.team === t &&
                scopeInput.kind === "school",
            ),
          )),
  );
  const priority = (g) => ({ Live: 0, Scheduled: 1, Final: 2 })[g.state] ?? 3;
  events.sort(
    (a, b) =>
      relevance(b) - relevance(a) ||
      priority(a) - priority(b) ||
      (a.state === "Final" ? b.time - a.time : a.time - b.time),
  );
  const event = (g) => (
    <Pressable
      accessibilityRole="button"
      key={g.id}
      style={section}
      onPress={() => open("game/" + g.id)}
    >
      {text(
        g.state + " · " + new Date(g.time).toLocaleString(),
        14,
        true,
        muted,
      )}
      {text(g.title + "  ›", 20, true)}
      {text(
        g.teams.filter(following).join(", ") ||
          g.id.split("/")[0].toUpperCase(),
        14,
        false,
        muted,
      )}
    </Pressable>
  );
  const feed = (
    <>
      {text(
        new Date().toLocaleDateString(undefined, {
          weekday: "long",
          month: "long",
          day: "numeric",
        }),
        16,
        true,
        muted,
      )}
      {text("For You", 42, true)}
      {shelf(
        [
          { id: "Today", name: "Today" },
          ...p.inputs,
          { id: "Following", name: "Following" },
        ].map((a) =>
          btn(
            a.name + (a.role ? " · " + a.role : ""),
            () => filter(a.id),
            scope === a.id,
            a.id,
          ),
        ),
      )}
      {tracksAllen &&
        latest &&
        (!scopeInput ||
          matches(
            stories.find((s) => s.id === "nba:4066328"),
            scopeInput,
          )) && (
          <Pressable
            accessibilityRole="button"
            style={section}
            onPress={() => open(profiles["nba:4066328"])}
          >
            {text("LP game log · " + latest.date, 14, true, muted)}
            {text("Jarrett Allen vs " + latest.opponent + "  ›", 22, true)}
            {text(
              latest.stats.PTS + " points · " + latest.stats.REB + " rebounds",
            )}
          </Pressable>
        )}
      {!data ? (
        text("Loading scores…")
      ) : (
        <>
          {text(
            "LP Scores · checked " + data.at.toLocaleTimeString(),
            13,
            false,
            muted,
          )}
          {btn(
            data.failed ? "Some scores unavailable · Retry" : "Refresh",
            () => reload(refresh + 1),
          )}
          {events.length
            ? event(events[0])
            : text(
                data.failed
                  ? "No scores loaded for this view."
                  : "No matching games in this edition.",
              )}
        </>
      )}
      {text("Your people", 23, true)}
      {shelf([
        ...people.map((s) =>
          btn(s.name, () => {
            search(s.name);
            setTab("Explore");
          }),
        ),
        btn("See all", () => setTab("Profile")),
      ])}
      {scope !== "Following" && discover && (
        <>
          {text("Discover someone new", 24, true)}
          {story(discover, true)}
        </>
      )}
      {scope === "Following" &&
        !p.follows.length &&
        btn("Find people to follow", () => setTab("Explore"))}
      {people
        .filter((s) => !scopeInput || matches(s, scopeInput))
        .map((s) => story(s))}
      {events.slice(1, 8).map(event)}
      {data &&
        !data.failed &&
        text("You’re caught up on this edition.", 16, true, muted)}
    </>
  );
  const views = {
    Welcome: (
      <>
        <Image
          source={require("./assets/icon.png")}
          style={{
            width: "100%",
            height: 210,
            borderRadius: 24,
            backgroundColor: "#0F0F11",
          }}
          resizeMode="contain"
        />
        {text("Sports are personal.", 46, true)}
        {text("Discover athletes and stories connected to your story.", 21)}
        {btn("Find my people", next, true)}
        {btn("Explore as a guest", home)}
        {btn("Returning? Sign in", account)}
      </>
    ),
    Places: inputForm,
    Schools: inputForm,
    Interests: (
      <>
        {text("What do you watch?", 33, true)}
        {row(
          ["Now", "In the past"].map((x) =>
            btn(x, () => choose(x), period === x),
          ),
        )}
        {row(
          [
            "🏈 Football",
            "🏀 Basketball",
            "⚽ Soccer",
            "🥊 MMA",
            "🎮 Call of Duty",
            "🕹 Fighting games",
            "🎧 Esports",
            "⚾ Baseball",
            "🏒 Hockey",
            "🎾 Tennis",
          ].map((x) => {
            const id = period + "/" + x.slice(x.indexOf(" ") + 1),
              yes = p.interests.includes(id);
            return btn(
              (yes ? "✓ " : "") + x,
              () => save({ interests: toggle(p.interests, id) }),
              yes,
            );
          }),
        )}
      </>
    ),
    "Familiar faces": (
      <>
        {text("Who do you already root for?", 32, true)}
        {results}
      </>
    ),
    Reveal: (
      <>
        {text("Here’s who we found.", 32, true)}
        {pick
          ? story(pick, true)
          : text(
              seen.length
                ? "End of this collection."
                : "No more verified matches. Explore the public collection or edit your answers.",
            )}
        {pick && btn("Next discovery", () => advance([...seen, pick.id]))}
        {btn("Go to Home", home, true)}
        {btn("Keep these connections", account)}
        {btn("Not now", home)}
      </>
    ),
    Home: feed,
    Explore: (
      <>
        {text("Explore", 35, true)}
        {row([
          btn("Research", () => open("props")),
          btn("All sports", () => open("")),
        ])}
        {results}
      </>
    ),
    Profile: (
      <>
        {text("Profile", 36, true)}
        {text("Saved privately on this device", 16, false, muted)}
        {row(
          ["System", "Light", "Dark"].map((t) =>
            btn(t, () => save({ theme: t }), p.theme === t),
          ),
        )}
        {steps.slice(1, 5).map((x) => btn("Edit " + x, () => setEdit(x)))}
        {text("Following", 22, true)}
        {p.follows.map((id) => (
          <View key={id}>
            {follow(id, stories.find((s) => s.id === id)?.name)}
          </View>
        ))}
        {[...p.known, ...p.hidden].map((id) =>
          btn(
            "Suggest " + stories.find((s) => s.id === id)?.name + " again",
            () =>
              save({
                known: p.known.filter((x) => x !== id),
                hidden: p.hidden.filter((x) => x !== id),
              }),
          ),
        )}
      </>
    ),
  };
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: bg }}>
      <StatusBar barStyle={dark ? "light-content" : "dark-content"} />
      <View
        style={{
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "space-between",
          paddingHorizontal: 20,
          paddingVertical: 8,
        }}
      >
        {text("LP", 28, true, accent)}
        {i > 0 &&
          text(
            edit ? "Edit " + screen : i < 5 ? i + " / 4" : "Discovery",
            15,
            true,
          )}
        {i < 0
          ? btn("Search", () => setTab("Explore"))
          : btn(dark ? "Light" : "Dark", () =>
              save({ theme: dark ? "Light" : "Dark" }),
            )}
      </View>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        {screen === "Scores" ? (
          <ShellComponent initial={HOME + "scores"} />
        ) : (
          <ScrollView
            key={screen}
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{ padding: 20, gap: 16, paddingBottom: 48 }}
          >
            {i > 0 &&
              row([
                btn(edit ? "Done" : "‹ Back", () => {
                  change(empty);
                  go(p.revealFrom || steps[i - 1]);
                }),
                ...(!edit && i < 5
                  ? [btn("Skip", next), btn("Browse", home)]
                  : []),
              ])}
            {i > 0 &&
              i < 5 &&
              !edit &&
              suggestions.some((s) => s.score) &&
              btn(
                "Show me people",
                () => {
                  change(empty);
                  go("Reveal");
                },
                true,
              )}
            {views[screen]}
            {i > 0 &&
              i < 5 &&
              btn(
                edit ? "Done" : "Continue",
                () =>
                  draft.name.trim()
                    ? Alert.alert(
                        "Save your entry first",
                        "Tap Add or Save changes, or clear the name.",
                      )
                    : next(),
                true,
              )}
          </ScrollView>
        )}
      </KeyboardAvoidingView>
      {i < 0 && (
        <View
          style={{ flexDirection: "row", borderTopWidth: 1, borderColor: line }}
        >
          {tabs.map((t) => (
            <Pressable
              key={t}
              accessibilityRole="tab"
              accessibilityState={{ selected: t === tab }}
              onPress={() => {
                search("");
                setTab(t);
              }}
              style={{
                flex: 1,
                minHeight: 52,
                alignItems: "center",
                justifyContent: "center",
                borderTopWidth: 3,
                borderColor: t === tab ? accent : bg,
              }}
            >
              {text(t, 15, t === tab)}
            </Pressable>
          ))}
        </View>
      )}
      <Modal visible={web !== null} onRequestClose={() => open(null)}>
        <SafeAreaView style={{ flex: 1, backgroundColor: bg }}>
          {btn("‹ Close", () => open(null))}
          {web !== null && <ShellComponent initial={HOME + web} />}
        </SafeAreaView>
      </Modal>
    </SafeAreaView>
  );
}
