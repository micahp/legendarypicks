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
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Notifications from "expo-notifications";
import Storage from "expo-sqlite/kv-store";
import { preferences, states } from "./directory.cjs";
import { games, stories } from "./pilot.cjs";
import { athletes } from "./coverage.cjs";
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
import NativeScores from "./NativeScores";
import NativePwhl from "./NativePwhl";
import NativeProps from "./NativeProps";
import NativePredict from "./NativePredict";
import NativeEsports from "./NativeEsports";
import NativeUfc from "./NativeUfc";
import NativeBracket from "./NativeBracket";
import NativeNews, { GameStoryDetail, ConversationDetail } from "./NativeNews";
import NativeScoreDetail from "./NativeScoreDetail";
import { classifyUrl } from "./navigation.cjs";
import { nativePathFor, screenFor } from "./nativeRoutes.cjs";
import NativeNbaWeeklyLineup, { NBA_PREVIEW_ENABLED, NBA_PREVIEW_ROUTE, useNbaWeeklyPreview } from "./NativeNbaWeeklyLineup";

// These screens scroll by themselves, so the shell must not wrap them in its own ScrollView.
const fullHeightScreens = new Set(["Home", "Scores", "Props", "Predict", "Esports", "UFC", "Bracket", "PWHL",
  "News", "Game article", "News article", "Matchup", "Game"]);
const screenTitles = { [NBA_PREVIEW_ROUTE]: "NBA lineups", UFC: "UFC picks", Bracket: "Bracket Challenge", Matchup: "Game" };

const key = "pilot.v1";
const tabs = ["Home", "Scores", "Props", "Play", "Profile"];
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
      <SafeAreaView>
        <Pressable onPress={() => set(load())}>
          <View>
            <StatusBar barStyle="dark-content" />
            <Theme.Provider value={palette(false)}>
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
        <Experience {...{ p, save }} />
      </SafeAreaView>
    </Theme.Provider>
  );
}
function Experience({ p, save }) {
  const c = useContext(Theme);
  const [tab, setTab] = useState("Home"),
    [stack, setStack] = useState([]),
    [visited, setVisited] = useState(["Home"]),
    [homeRefresh, setHomeRefresh] = useState(0);
  // Tabs stay mounted after the first visit, so filters and scroll position survive a switch.
  const jump = (next) => {
    setStack([]);
    setTab(next);
    setVisited((old) => (old.includes(next) ? old : [...old, next]));
  };
  const nbaPreviewRecord = useNbaWeeklyPreview(NBA_PREVIEW_ENABLED);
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
  const openExternal = (url) => {
    const path = classifyUrl(url) === "internal" && nativePathFor(url);
    if (path) return navigate(path);
    if (classifyUrl(url) === "block") return Alert.alert("Link unavailable");
    Linking.openURL(url).catch(() => Alert.alert("Link unavailable"));
  };
  const lastNotification = useRef(null);
  useEffect(() => {
    const opened = (response) => {
      const request = response?.notification?.request;
      if (!request?.identifier || lastNotification.current === request.identifier) return;
      lastNotification.current = request.identifier;
      if (request.content?.data?.screen === "brackets") open({ type: "Bracket" });
    };
    const sub = Notifications.addNotificationResponseReceivedListener(opened);
    Notifications.getLastNotificationResponseAsync().then(opened).catch(() => {});
    return () => sub.remove();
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
    return <Onboarding {...{ p, save, done }} editing={p.editing} />;
  const follow = (id, name) => {
    const yes = p.follows.includes(id);
    return (
      <Button
        key={id}
        selected={yes}
        label={name ? (yes ? "Following · " : "Follow ") + name : "Unfollow"}
        onPress={() =>
          save({
            follows: yes
              ? p.follows.filter((x) => x !== id)
              : [...p.follows, id],
          })
        }
      />
    );
  };
  const shared = { p, save, follow, open, jump, edit, navigate, openExternal, homeRefresh, nbaPreviewRecord, nbaPreviewEnabled:NBA_PREVIEW_ENABLED };
  return (
    <>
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
        ].map(({ screen, key, active }) => (fullHeightScreens.has(screen.type) || (screen.type === NBA_PREVIEW_ROUTE && screen.stage === "create")) ? (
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
      <View
        style={{
          flexDirection: "row",
          borderTopWidth: 1,
          borderColor: c.line,
          paddingVertical: 5,
        }}
      >
        {tabs.map((t) => {
          const selected = t === tab;
          const color = selected ? c.action : c.muted;
          return (
            <Pressable
              key={t}
              accessibilityRole="tab"
              accessibilityLabel={t}
              accessibilityState={{ selected }}
              onPress={() => {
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
    </>
  );
}
function Screen({ screen, ...props }) {
  const { open, navigate, openExternal } = props;
  switch (screen.type) {
    case "Home":
      return <NativeHome navigate={navigate} refreshToken={props.homeRefresh} onPersonalize={() => props.edit("Places")}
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
      return <NativeNbaWeeklyLineup screen={screen} record={props.nbaPreviewRecord} open={open} />;
    case "Story":
      return <Story {...props} story={screen.story} />;
    case "Profile":
      return <Profile {...props} />;
    case "Predict":
      return <NativePredict navigate={navigate} />;
    case "Esports":
      return <NativeEsports navigate={navigate} />;
    case "UFC":
      return <NativeUfc route={screen.route} />;
    case "PWHL":
      return <NativePwhl />;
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
function Profile({ p, save, edit, follow, open, navigate }) {
  const c = useContext(Theme);
  return (
    <>
      <T size={34} bold>
        Profile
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
            onPress={() => save({ theme })}
          />
        ))}
      </View>
      <T size={22} bold>
        Following
      </T>
      {p.follows.map((id) => {
        const person = athletes.find((a) => a.follow === id),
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
      <T size={22} bold>Sports tools</T>
      {[
        ["UFC picks and lineups", "/leagues/ufc?tab=predict"],
        ["Bracket Challenge", "/brackets"],
        ["Predict", "/predict"],
        ["Esports", "/esports"],
        ["PWHL standings and rosters", "/leagues/pwhl"],
        ["News", "/news"],
      ].map(([label,path])=><Item key={path} title={label} onPress={()=>navigate(path)}/>)}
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
    </>
  );
}
