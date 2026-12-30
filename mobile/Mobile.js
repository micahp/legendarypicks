import React, { useState, useEffect, useContext, useRef } from "react";
import {
  View,
  Pressable,
  ScrollView,
  Alert,
  StatusBar,
  useColorScheme,
  BackHandler,
  KeyboardAvoidingView,
  Platform,
  Linking,
  Modal,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Notifications from "expo-notifications";
import Constants from "expo-constants";
import Storage from "expo-sqlite/kv-store";
import { preferences, states } from "./directory.cjs";
import { games, stories } from "./pilot.cjs";
import { athletes, followedAthletes } from "./coverage.cjs";
import Onboarding from "./Onboarding";
import {
  Theme,
  palette,
  T,
  Button,
  Item,
  Icon,
  horizontal,
  wrap,
  content,
} from "./ui";
import { HomeAreas, Scoreboard, AllPlayers } from "./Boards";
import {
  Explore,
  Player,
  Story,
  Game,
  Play,
  History,
} from "./Details";
import NativeHome from "./NativeHome";
import { RadioProvider, RadioBar } from "./NativeRadioButton";
import NativeScores from "./NativeScores";
import { Leagues, League, LeadersTable, Roster } from "./NativeLeagues";
import NativeProps from "./NativeProps";
import NativePredict from "./NativePredict";
import NativeEsports from "./NativeEsports";
import NativeWatch from "./NativeWatch";
import NativeUfc from "./NativeUfc";
import NativeBracket from "./NativeBracket";
import NativeNews, { GameStoryDetail, ConversationDetail } from "./NativeNews";
import NativeScoreDetail from "./NativeScoreDetail";
import Collection from "./Collection";
import { classifyUrl } from "./navigation.cjs";
import { MORE, nativePathFor, predictPath, screenFor } from "./nativeRoutes.cjs";
import { AuthProvider, AccountPanel } from "./AuthContext";
import { PickRecordProvider, usePickRecord, useReloadWhenActive } from "./PickRecord";
import { recordText, streakText, recordByLeague } from "./pickRecord.cjs";
import { ordinal } from "./competitions.cjs";
import { readPrefs, setPref } from "./pickReminders";
import { route as dfsRoute } from "./nbaDfsRules.cjs";
import NativeNbaDfs, { NBA_PREVIEW_ENABLED, NBA_PREVIEW_ROUTE, useNbaDfs } from "./NativeNbaDfs";

// These screens scroll by themselves, so the shell must not wrap them in its own ScrollView.
const fullHeightScreens = new Set(["Home", "Scores", "Props", "Predict", "Esports", "Watch", "Collection", "UFC", "Bracket",
  "News", "Game article", "News article", "Matchup", "Game"]);
const screenTitles = { [NBA_PREVIEW_ROUTE]: "NBA Daily Fantasy", UFC: "UFC picks", Bracket: "Bracket Challenge", Matchup: "Game", Explore: "Search" };

const key = "pilot.v1";
const tabs = ["Home", "Scores", "Props", "Play", "Profile", "More"];
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: false,
    shouldSetBadge: false,
  }),
});

function load() {
  try {
    return preferences(JSON.parse(Storage.getItemSync(key) || "{}"));
  } catch {
    return null;
  }
}
export default function Mobile() {
  const [p, set] = useState(load);
  const system = useColorScheme();
  if (!p)
    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: palette(true).bg }}>
        <Pressable onPress={() => set(load())}>
          <View>
            <StatusBar barStyle="light-content" />
            <Theme.Provider value={palette(true)}>
              <T>Cannot read saved choices. Tap to retry.</T>
            </Theme.Provider>
          </View>
        </Pressable>
      </SafeAreaView>
    );
  const colors = palette(
    p.theme === "Dark" || (p.theme === "System" && system === "dark"),
  );
  function save(change) {
    const next = { ...p, ...change };
    try {
      Storage.setItemSync(key, JSON.stringify(next));
      set(next);
      return true;
    } catch {
      Alert.alert(
        "Could not save changes",
        "Check device storage and try again.",
      );
      return false;
    }
  }
  return (
    <Theme.Provider value={colors}>
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }}>
        <StatusBar barStyle={colors.dark ? "light-content" : "dark-content"} />
        <AuthProvider>
          <RadioProvider>
            <Experience {...{ p, save }} />
          </RadioProvider>
        </AuthProvider>
      </SafeAreaView>
    </Theme.Provider>
  );
}
function Experience({ p, save }) {
  const c = useContext(Theme);
  const [tab, setTab] = useState("Home"),
    [stack, setStack] = useState([]),
    [visited, setVisited] = useState(["Home"]),
    [homeRefresh, setHomeRefresh] = useState(0),
    [moreOpen, setMoreOpen] = useState(false),
    [fromMore, setFromMore] = useState(false);
  // Tabs stay mounted after the first visit, so filters and scroll position survive a switch.
  const jump = (next) => {
    setStack([]);
    setFromMore(false);
    setTab(next);
    setVisited((old) => (old.includes(next) ? old : [...old, next]));
  };
  const nbaPreviewRecord = useNbaDfs(NBA_PREVIEW_ENABLED);
  const open = (screen) => setStack((old) => [...old, screen]);
  const close = () => setStack((old) => old.slice(0, -1));
  const navigate = (path, item) => {
    const next = screenFor(path, item);
    if (!next) return Alert.alert("This page is not available in the app");
    if (next.tab) return jump(next.tab);
    const [, , league] = path.split("/");
    // An esports match has its own page. Other games open with the pick, players and follow buttons.
    const game = next.type === "Matchup" && item && league !== "call-of-duty" && games([item], league)[0];
    open(game ? { type: "Game", game } : next);
  };
  // A More screen replaces the open stack, so Back returns to the tab under it.
  const openMore = (path) => {
    setMoreOpen(false);
    setStack([]);
    setFromMore(true);
    navigate(path);
  };
  const openExternal = (url) => {
    const path = classifyUrl(url) === "internal" && nativePathFor(url);
    if (path) return navigate(path);
    if (classifyUrl(url) === "block") return Alert.alert("Link unavailable");
    Linking.openURL(url).catch(() => Alert.alert("Link unavailable"));
  };
  const lastNotification = useRef(null);
  useEffect(() => {
    let active = true;
    const opened = (response) => {
      const request = response?.notification?.request;
      if (!active || !request?.identifier || request.content?.data?.screen !== "brackets" ||
          lastNotification.current === request.identifier) return;
      lastNotification.current = request.identifier;
      open({ type: "Bracket" });
      Notifications.clearLastNotificationResponseAsync().catch(() => {});
    };
    const sub = Notifications.addNotificationResponseReceivedListener(opened);
    Notifications.getLastNotificationResponseAsync().then(opened).catch(() => {});
    return () => { active = false; sub.remove(); };
  }, []);
  const edit = (step) => save({ step, editing: true });
  const done = () => {
    if (save({ step: "Home", editing: false })) {
      jump("Home");
    }
  };
  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (stack.length) close();
      else if (p.step === "Interests") save({ step: "Schools" });
      else if (p.step === "Schools") save({ step: "Places" });
      else if (p.editing) done();
      else if (tab !== "Home") jump("Home");
      else return false;
      return true;
    });
    return () => sub.remove();
  });
  if (p.step !== "Home")
    return <><Onboarding {...{ p, save, done }} editing={p.editing} /><RadioBar key="radio" /></>;
  const follow = (id, name, person) => {
    const yes = p.follows.includes(id);
    return (
      <Button
        key={id}
        selected={yes}
        label={name ? (yes ? "Following · " : "Follow ") + name : "Unfollow"}
        onPress={() => {
          const followedPlayers = { ...p.followedPlayers };
          if (yes) delete followedPlayers[id];
          else if (person) followedPlayers[id] = person;
          save({
            follows: yes
              ? p.follows.filter((x) => x !== id)
              : [...p.follows, id],
            followedPlayers,
          });
        }}
      />
    );
  };
  const shared = { p, save, follow, open, jump, edit, navigate, openExternal, homeRefresh, nbaPreviewRecord, nbaPreviewEnabled:NBA_PREVIEW_ENABLED };
  return (
    <>
      <PickRecordProvider phonePicks={p.picks} dfsEnabled={NBA_PREVIEW_ENABLED}>
        <View
          style={[
            horizontal,
            {
              justifyContent: "space-between",
              paddingHorizontal: 20,
              minHeight: 58,
            },
          ]}
        >
          {stack.length ? (
            <Button icon="back" plain label="Back" onPress={close} />
          ) : (
            <T bold size={17} color={c.action}>
              LEGENDARY PICKS
            </T>
          )}
          {stack.length ? (
            <T bold numberOfLines={1}>{screenTitles[stack.at(-1).type] || stack.at(-1).type}</T>
          ) : (
            <Button
              label="Search"
              icon="search"
              plain
              onPress={() => open({ type: "Explore" })}
            />
          )}
        </View>
        <KeyboardAvoidingView
          style={{ flex: 1 }}
          behavior={Platform.OS === "ios" ? "padding" : undefined}
        >
          {[
            ...visited.map((type) => ({ screen: { type }, key: type, active: type === tab && !stack.length })),
            ...stack.map((screen, i) => ({ screen, key: i + screen.type, active: i === stack.length - 1 })),
          ].map(({ screen, key, active }) => (fullHeightScreens.has(screen.type) || (screen.type === NBA_PREVIEW_ROUTE && screen.stage === "draft")) ? (
            <View key={key} style={{ flex: 1, display: active ? "flex" : "none" }}>
              <Screen screen={screen} {...shared} active={active} />
            </View>
          ) : (
            <ScrollView
              key={key}
              style={{ display: active ? "flex" : "none" }}
              scrollsToTop={active}
              keyboardShouldPersistTaps="handled"
              contentContainerStyle={content}
            >
              <Screen screen={screen} {...shared} active={active} />
            </ScrollView>
          ))}
        </KeyboardAvoidingView>
      </PickRecordProvider>
      <RadioBar key="radio" />
      <View
        style={{
          flexDirection: "row",
          borderTopWidth: 1,
          borderColor: c.line,
          paddingVertical: 5,
        }}
      >
        {tabs.map((t) => {
          const inMore = moreOpen || (fromMore && stack.length > 0);
          const selected = inMore ? t === "More" : t === tab;
          const color = selected ? c.action : c.muted;
          return (
            <Pressable
              key={t}
              accessibilityRole="tab"
              accessibilityLabel={t}
              accessibilityState={{ selected }}
              onPress={() => {
                if (t === "More") return setMoreOpen(true);
                if (t === "Home" && selected && !stack.length) setHomeRefresh((x) => x + 1);
                jump(t);
              }}
              style={{
                flex: 1,
                minHeight: 56,
                alignItems: "center",
                justifyContent: "center",
                gap: 5,
              }}
            >
              <Icon name={t} color={color} size={22} />
              <T size={12} bold={selected} color={color}>
                {t}
              </T>
            </Pressable>
          );
        })}
      </View>
      <MoreSheet visible={moreOpen} close={() => setMoreOpen(false)} choose={openMore} />
    </>
  );
}
function MoreSheet({ visible, close, choose }) {
  const c = useContext(Theme);
  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={close}>
      <SafeAreaView style={{ flex: 1, justifyContent: "flex-end" }} edges={["top", "left", "right"]}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Close More"
          onPress={close}
          style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0, backgroundColor: "rgba(0,0,0,0.5)" }}
        />
        <SafeAreaView
          accessibilityViewIsModal
          edges={["bottom"]}
          style={{
            flexShrink: 1,
            backgroundColor: c.bg,
            borderTopLeftRadius: 24,
            borderTopRightRadius: 24,
            paddingHorizontal: 20,
            paddingVertical: 12,
          }}
        >
          <View style={[horizontal, { justifyContent: "space-between", marginBottom: 8 }]}>
            <T size={24} bold accessibilityRole="header">More</T>
            <Button label="Done" plain onPress={close} />
          </View>
          <ScrollView style={{ flexGrow: 0 }}>
            {MORE.map((item) => (
              <Item key={item.path} title={item.label} subtitle={item.description} onPress={() => choose(item.path)} />
            ))}
          </ScrollView>
        </SafeAreaView>
      </SafeAreaView>
    </Modal>
  );
}
function Screen({ screen, ...props }) {
  const { open, navigate, openExternal } = props;
  switch (screen.type) {
    case "Home":
      return <NativeHome navigate={navigate} refreshToken={props.homeRefresh} active={props.active} onPicks={(league) => navigate(predictPath(league))} openDfs={() => open(dfsRoute())} onPersonalize={() => props.edit("Places")}
        people={followedAthletes(props.p)} prefs={props.p} openPlayer={person => open({ type: "Player", person })}
        openSheet={() => open({ type: "Explore" })}><HomeAreas {...props} /></NativeHome>;
    case "Scores":
      return <NativeScores active={props.active} openGame={navigate} />;
    case "Scoreboard":
      return <Scoreboard {...props} area={screen.area} />;
    case "Players":
      return <AllPlayers area={screen.area} open={open} />;
    case "Player":
      return <Player {...props} person={screen.person} />;
    case "Game":
      return <Game {...props} game={screen.game} />;
    case "Props":
      return <NativeProps />;
    case "Explore":
      return <Explore {...props} />;
    case "Prop history":
      return <History person={screen.person} />;
    case "Play":
      return <Play {...props} />;
    case NBA_PREVIEW_ROUTE:
      return <NativeNbaDfs screen={screen} record={props.nbaPreviewRecord} open={open} />;
    case "Story":
      return <Story {...props} story={screen.story} />;
    case "Profile":
      return <Profile {...props} />;
    case "Predict":
      return <NativePredict navigate={navigate} initialLeague={screen.league} />;
    case "Esports":
      return <NativeEsports navigate={navigate} />;
    case "Watch":
      return <NativeWatch />;
    case "Collection":
      return <Collection active={props.active} />;
    case "UFC":
      return <NativeUfc route={screen.route} />;
    case "Leagues":
      return <Leagues {...props} />;
    case "League":
      return <League {...props} id={screen.league} />;
    case "Leaders":
      return <LeadersTable {...screen} open={open} />;
    case "Roster":
      return <Roster team={screen.team} />;
    case "Bracket":
      return <NativeBracket />;
    case "News":
      return <NativeNews active={props.active} openExternal={openExternal}
        onStory={story=>open({type:story.kind ? "Game article" : "News article", story})} />;
    case "Game article":
      return <GameStoryDetail story={screen.story}
        navigate={navigate} />;
    case "News article":
      return <ConversationDetail story={screen.story} openExternal={openExternal} />;
    case "Matchup":
      return <NativeScoreDetail key={screen.path} path={screen.path} active={props.active} />;
  }
}
function DfsRecord({ contests, open }) {
  const done = contests?.completed || [];
  const ranked = done.filter((x) => x.rank);
  const best = ranked.length ? Math.min(...ranked.map((x) => x.rank)) : null;
  const subtitle = done.length || contests?.live?.length || contests?.upcoming?.length
    ? [`${done.length} completed`, contests?.live?.length ? `${contests.live.length} live` : null,
       contests?.upcoming?.length ? `${contests.upcoming.length} upcoming` : null, best ? `best finish ${ordinal(best)}` : null]
      .filter(Boolean).join(" · ")
    : "No contests entered yet";
  return <Item title="NBA Daily Fantasy" subtitle={subtitle} onPress={() => open(dfsRoute())} />;
}

// Opt-in reminders: both off until turned on here.
function Reminders() {
  const c = useContext(Theme);
  const [prefs, setPrefs] = useState(() => readPrefs());
  const [notice, setNotice] = useState("");
  const toggle = async (name) => {
    const next = await setPref(name, !prefs[name]);
    setNotice(next.denied ? "Notifications are off for Legendary Picks in your phone's settings." : "");
    setPrefs(readPrefs());
  };
  return (
    <>
      <T size={22} bold>
        Reminders
      </T>
      <T color={c.muted}>Off unless you turn them on. You never need them to play.</T>
      <View style={wrap}>
        <Button label="30 minutes before my picks lock" selected={prefs.beforeLock} onPress={() => toggle("beforeLock")} />
        <Button label="When a pick is graded" selected={prefs.onResult} onPress={() => toggle("onResult")} />
      </View>
      {!!notice && <T color={c.live}>{notice}</T>}
    </>
  );
}

// From app.json, plus the commit app.config.js adds.
const appVersion = ["Legendary Picks " + Constants.expoConfig?.version, Constants.expoConfig?.extra?.commit].filter(Boolean).join(" · ");
function Profile({ p, save, edit, follow, open, jump, active }) {
  const c = useContext(Theme);
  const picks = usePickRecord();
  useReloadWhenActive(active);
  return (
    <>
      <T size={34} bold>
        Profile
      </T>
      <AccountPanel />
      <T size={22} bold>
        Your record
      </T>
      <T color={c.muted}>
        {picks.account ? "Saved to your account, on every phone you sign in on." : "Saved on this phone. Sign in to keep your picks on any phone."}
      </T>
      <View>
        <Item
          title="All picks"
          subtitle={picks.status === "ready"
            ? [recordText(picks.record), streakText(picks.record)].filter(Boolean).join(" · ")
            : picks.status === "error" ? "Couldn’t load your picks" : "Loading…"}
          onPress={() => open({ type: "Predict" })}
        />
        {recordByLeague(picks.picks).map((row) => (
          <Item key={row.league} title={row.label} subtitle={`${row.wins}-${row.losses}${row.voids ? "-" + row.voids : ""}`} onPress={() => open({ type: "Predict", league: row.league })} />
        ))}
        {picks.dfsEnabled && <DfsRecord contests={picks.myContests} open={open} />}
      </View>
      <Reminders />
      <T size={22} bold>
        Preferences
      </T>
      <T color={c.muted}>Saved on this device</T>
      <View>
        <Item
          title="Home state and hometown"
          subtitle={
            [p.hometown, states[p.homeState]].filter(Boolean).join(", ") ||
            "Choose a state"
          }
          onPress={() => edit("Places")}
        />
        <Item
          title="Schools"
          subtitle={
            p.inputs
              .filter((a) => a.kind === "school")
              .map((a) => a.name)
              .join(", ") || "Add a school"
          }
          onPress={() => edit("Schools")}
        />
        <Item
          title="Favorite sports"
          subtitle={p.sports.join(" · ") || "Choose sports"}
          onPress={() => edit("Interests")}
        />
      </View>
      <T size={22} bold>
        Appearance
      </T>
      <View style={wrap}>
        {["System", "Light", "Dark"].map((theme) => (
          <Button
            key={theme}
            label={theme}
            selected={theme === p.theme}
            onPress={() => save({ theme, themeChosen: true })}
          />
        ))}
      </View>
      <T size={22} bold>
        Following
      </T>
      {p.follows.map((id) => {
        const person = athletes.find((a) => a.follow === id) || p.followedPlayers?.[id],
          story = stories.find((s) => s.id === id);
        if (!person && !story) return follow(id, id);
        return (
          <Item
            key={id}
            title={person?.name || story.name}
            trailing={follow(id)}
            onPress={() =>
              open(
                person ? { type: "Player", person } : { type: "Story", story },
              )
            }
          />
        );
      })}
      <Button
        label="Find people and teams"
        onPress={() => open({ type: "Explore" })}
      />
      {[...new Set([...p.known, ...p.hidden])].map((id) => (
        <Button
          key={id}
          label={"Suggest " + stories.find((s) => s.id === id)?.name + " again"}
          onPress={() =>
            save({
              known: p.known.filter((x) => x !== id),
              hidden: p.hidden.filter((x) => x !== id),
            })
          }
        />
      ))}
      <T size={13} color={c.muted}>{appVersion}</T>
    </>
  );
}
