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
  AppState,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Notifications from "expo-notifications";
import Constants from "expo-constants";
import Storage from "expo-sqlite/kv-store";
import { preferences, states } from "./directory.cjs";
import { reconcileLeagues, changeFollow } from "./mobileFollows.cjs";
import { upgrade, legacyEntity, keyOf, followed, destination, choiceById, leagueOfFeed, syncPayload, mergeRemote, hometownLabel, nextStep, previousStep } from "./discovery.cjs";
import { track, measure, flush, setOwner, setActivityPrefs, clearActivity, useArm, useActivity } from "./discoveryEvents";
import { FollowingSection, DiscoverSection, MutedList } from "./Following";
import { requestJson } from "./apiClient.cjs";
import { games, stories } from "./pilot.cjs";
import { athletes, followedAthletes } from "./coverage.cjs";
import { CompetitionTeam } from "./FollowDetail";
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
import { AuthProvider, AccountPanel, useAuth } from "./AuthContext";
import { PickRecordProvider, usePickRecord, useReloadWhenActive } from "./PickRecord";
import { recordText, streakText, recordByLeague } from "./pickRecord.cjs";
import { ordinal } from "./competitions.cjs";
import { readPrefs, setPref } from "./pickReminders";
import { route as dfsRoute } from "./nbaDfsRules.cjs";
import NativeNbaDfs, { NBA_PREVIEW_ENABLED, NBA_PREVIEW_ROUTE, useNbaDfs } from "./NativeNbaDfs";

// These screens scroll by themselves, so the shell must not wrap them in its own ScrollView.
const fullHeightScreens = new Set(["Home", "Scores", "Props", "Predict", "Esports", "Watch", "Collection", "UFC", "Bracket",
  "News", "Game article", "News article", "Matchup", "Game"]);
const screenTitles = { CompetitionTeam: "Team", [NBA_PREVIEW_ROUTE]: "NBA Daily Fantasy", UFC: "UFC picks", Bracket: "Bracket Challenge", Matchup: "Game", Explore: "Search" };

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
    return reconcileLeagues(upgrade(preferences(JSON.parse(Storage.getItemSync(key) || "{}"))));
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
            <AccountSync {...{ p, save }} />
            <Experience {...{ p, save }} />
          </RadioProvider>
        </AuthProvider>
      </SafeAreaView>
    </Theme.Provider>
  );
}
// Deliberate opens across the app, for "Learn from activity". One open is weak evidence; the
// scorer counts each entity once per session and lets older visits fade (activity.cjs).
function activityFor(screen) {
  const sportOf = (league) => leagueOfFeed(league)?.sport || null;
  switch (screen.type) {
    case "Player": {
      const l = screen.person?.league;
      return [{ action: "open", entity: l ? "athlete:" + l + ":" + screen.person.id : null, sport: sportOf(l), content: String(screen.person?.id ?? "") }];
    }
    case "Prop history": {
      const l = screen.person?.league;
      return [{ action: "research", entity: l ? "athlete:" + l + ":" + screen.person.id : null, sport: sportOf(l), content: String(screen.person?.id ?? "") }];
    }
    case "Game":
      return (screen.game?.teams || []).map((team) => ({ action: "open", entity: "team:" + screen.game.league + ":" + team, sport: sportOf(screen.game.league), content: screen.game.id }));
    case "Matchup": {
      const [, , league, id] = String(screen.path || "").split("/");
      return [{ action: "open", sport: sportOf(league), content: league + "/" + id }];
    }
    case "League":
      return [{ action: "open", entity: "league:" + screen.league, sport: sportOf(screen.league) }];
    case "Roster":
      return [{ action: "open", entity: "team:pwhl:" + screen.team?.id, sport: "hockey" }];
    case "Esports":
      return [{ action: "open", entity: "league:esports", sport: "esports" }];
    default:
      return [];
  }
}

// Signed-in follows across devices: on sign-in, the phone's choices merge into the account with
// no duplicates (newest change per key wins), then every later change is saved to the account.
// The activity log is kept per account and per guest, so signing out never mixes histories.
function AccountSync({ p, save }) {
  const auth = useAuth();
  const id = auth.me?.id || null;
  const token = auth.token;
  const merged = useRef(null);
  // A league tap while the sign-in request is in flight must survive its reply.
  const latest = useRef({ p, save });
  latest.current = { p, save };
  const payload = JSON.stringify(syncPayload(p));
  useEffect(() => { setOwner(id); }, [id]);
  useEffect(() => {
    if (!token || !id || merged.current === id) return;
    let active = true;
    requestJson("/compete/preferences", { headers: { Authorization: "Bearer " + token } })
      .then((remote) => {
        if (!active) return;
        merged.current = id;
        const next = reconcileLeagues(mergeRemote(latest.current.p, remote && remote.preferences));
        if (!latest.current.save(next)) return;
        return requestJson("/compete/preferences", { method: "PUT", headers: { Authorization: "Bearer " + token }, body: syncPayload(next) });
      })
      .catch(() => {});
    return () => { active = false; };
  }, [token, id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!token || merged.current !== id) return;
    const timer = setTimeout(() => {
      requestJson("/compete/preferences", { method: "PUT", headers: { Authorization: "Bearer " + token }, body: JSON.parse(payload) }).catch(() => {});
    }, 1500);
    return () => clearTimeout(timer);
  }, [payload, token, id]);
  useEffect(() => { if (!token) merged.current = null; }, [token]);
  return null;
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
  const open = (screen) => {
    for (const event of activityFor(screen)) track({ ...event, surface: "app" });
    setStack((old) => [...old, screen]);
  };
  const arm = useArm();
  const activity = useActivity(p.activityOff);
  useEffect(() => { setActivityPrefs({ activityOff: p.activityOff, arm }); }, [p.activityOff, arm]);
  // A session start, for the 7- and 30-day return measure.
  useEffect(() => {
    measure("app_open", { surface: "app", version: arm === "activity" && !p.activityOff ? "activity-v1" : "baseline-v1" });
    const sub = AppState.addEventListener("change", (state) => { if (state === "active") { measure("app_open", { surface: "app" }); flush(); } });
    return () => sub.remove();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // Active reading: a story counts as read after 15 seconds on screen with the app in front.
  const top = stack.at(-1);
  useEffect(() => {
    if (!top || !["Story", "Game article", "News article"].includes(top.type)) return;
    const story = top.story || {};
    const timer = setTimeout(() => {
      if (AppState.currentState !== "active") return;
      track({ action: "read", sport: leagueOfFeed(story.league)?.sport || null, surface: "reader",
        content: String(story.id || story.game_id || story.url || "").slice(0, 120) });
    }, 15000);
    return () => clearTimeout(timer);
  }, [top]);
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
    if (save({ step: "Home", editing: false, completedAt: p.completedAt || Date.now() })) {
      jump("Home");
    }
  };
  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (stack.length) close();
      else if (p.step !== "Home" && previousStep(p.step)) save({ step: previousStep(p.step) });
      else if (p.editing) done();
      else if (tab !== "Home") jump("Home");
      else return false;
      return true;
    });
    return () => sub.remove();
  });
  // One follow state for onboarding, Home, Explore, Player, Story and Profile. Only a deliberate
  // Follow creates membership; activity never does.
  const setFollowing = (entity, on, { surface = "app", intro } = {}) => {
    if (!save(changeFollow(p, entity, on))) return false;
    track({ action: on ? "follow" : "unfollow", entity: keyOf(entity), sport: leagueOfFeed(entity.league)?.sport || null, surface, intro });
  };
  const follow = (id, name, person, ctx) => {
    const isStory = typeof id === "string" && !legacyEntity(id, {}) && stories.some((s) => s.id === id);
    if (isStory) {
      const yes = p.savedStories.includes(id);
      return (
        <Button key={id} selected={yes} label={yes ? "Saved · " + name : "Save story"}
          onPress={() => save({ savedStories: yes ? p.savedStories.filter((x) => x !== id) : [...p.savedStories, id] })} />
      );
    }
    const parsed = typeof id === "object" ? id : legacyEntity(id, {}) || (person ? { type: "athlete", ...person } : null);
    if (!parsed) return null;
    const entity = { ...parsed, ...(person || {}), type: parsed.type, id: String(parsed.id), name: (person && person.name) || (typeof id === "object" ? parsed.name : name) || parsed.name };
    const yes = !!p.followSet[keyOf(entity)]?.on;
    return (
      <Button
        key={keyOf(entity)}
        selected={yes}
        label={name ? (yes ? "Following · " : "Follow ") + name : "Unfollow"}
        onPress={() => setFollowing(entity, !yes, ctx || {})}
      />
    );
  };
  if (p.step !== "Home")
    return <><Onboarding {...{ p, save, done }} follow={setFollowing} editing={p.editing} /><RadioBar key="radio" /></>;
  const shared = { p, save, follow, setFollowing, activity, open, jump, edit, navigate, openExternal, homeRefresh, nbaPreviewRecord, nbaPreviewEnabled:NBA_PREVIEW_ENABLED };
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
      return <NativeHome navigate={navigate} refreshToken={props.homeRefresh} active={props.active} onPicks={(league) => navigate(predictPath(league))} openDfs={() => open(dfsRoute())} onPersonalize={() => props.edit("From")}
        people={followedAthletes(props.p)} openPlayer={person => open({ type: "Player", person })} prefs={props.p} activity={props.activity}
        openSheet={() => open({ type: "Explore" })}>
        <FollowingSection {...props} />
        <DiscoverSection {...props} />
        <HomeAreas {...props} />
      </NativeHome>;
    case "Scores":
      return <NativeScores active={props.active} openGame={navigate} />;
    case "Scoreboard":
      return <Scoreboard {...props} area={screen.area} />;
    case "Players":
      return <AllPlayers area={screen.area} open={open} />;
    case "CompetitionTeam":
      return <CompetitionTeam team={screen.team} {...props} />;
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
function Profile({ p, save, edit, follow, setFollowing, open, jump, active }) {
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
      <T color={c.muted}>{picks.account ? "Leagues, follows and hidden suggestions are saved to your account. Hometown and schools stay on this phone." : "Saved on this phone. Sign in to keep your follows on any phone."}</T>
      <View>
        <Item title="Leagues and sports" subtitle={p.sports.join(" · ") || "Choose at least one"} onPress={() => edit("Follow")} />
        <Item title="Hometown and schools"
          subtitle={[hometownLabel(p), ...p.inputs.filter((a) => a.kind === "school").map((a) => a.name)].filter(Boolean).join(" · ") || "Add your hometown or school"}
          onPress={() => edit("From")} />
        <Item title="Discover something new" subtitle="See who you might follow" onPress={() => edit("Discover")} />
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
      {!followed(p).length && <T color={c.muted}>Nobody yet. Follow athletes, teams and leagues to see their updates on Home.</T>}
      <View>
        {followed(p).map((f) => {
          const to = destination(f);
          return (
            <Item key={f.key} title={f.name}
              subtitle={f.type === "league" ? "League" : [{ athlete: "Athlete", team: "Team" }[f.type], choiceById[f.league]?.label || f.league?.toUpperCase(), f.team].filter(Boolean).join(" · ")}
              trailing={<Button plain label="Unfollow" onPress={() => setFollowing(f, false, { surface: "profile" })} />}
              onPress={to ? () => open(to) : undefined} />
          );
        })}
      </View>
      <Button label="Find people and teams" onPress={() => open({ type: "Explore" })} />
      {!!p.savedStories.length && <T size={19} bold>Saved stories</T>}
      <View>
        {p.savedStories.map((id) => stories.find((s) => s.id === id)).filter(Boolean).map((story) => (
          <Item key={story.id} title={story.name} subtitle={story.title} onPress={() => open({ type: "Story", story })} />
        ))}
      </View>
      <MutedList p={p} save={save} />
      <T size={22} bold>
        Suggestions from your activity
      </T>
      <T color={c.muted}>
        When this is on, the games, players and stories you open, the highlights you watch and the props you research on this phone help order suggestions. Your follows never change on their own, and places, schools, searches and pick details are never used. History older than a few weeks counts less.
      </T>
      <View style={wrap}>
        <Button label="Use my activity" selected={!p.activityOff} onPress={() => save({ activityOff: !p.activityOff })} />
        <Button label="Clear activity history" onPress={() => Alert.alert("Clear activity history?", "Your follows stay. Suggestions go back to your leagues, follows and connections.", [
          { text: "Cancel", style: "cancel" },
          { text: "Clear", style: "destructive", onPress: () => clearActivity() },
        ])} />
      </View>
      <T size={13} color={c.muted}>{appVersion}</T>
    </>
  );
}
