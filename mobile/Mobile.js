import React, { useState, useEffect, useContext } from "react";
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
import Storage from "expo-sqlite/kv-store";
import { preferences, states } from "./directory.cjs";
import { rank, stories } from "./pilot.cjs";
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
import { Home, Scoreboard, AllPlayers } from "./Boards";
import {
  Research,
  Player,
  Story,
  Game,
  Play,
  History,
  Playoff,
} from "./Details";
import NativeProps from "./NativeProps";
import NativePredict from "./NativePredict";
import NativeEsports from "./NativeEsports";
import NativeUfc from "./NativeUfc";
import NativeBracket from "./NativeBracket";
import NativeNews, { GameStoryDetail, ConversationDetail } from "./NativeNews";
import NativeScoreDetail from "./NativeScoreDetail";
import { classifyUrl } from "./navigation.cjs";
import NativeNbaWeeklyLineup, { NBA_PREVIEW_ENABLED, NBA_PREVIEW_ROUTE, useNbaWeeklyPreview } from "./NativeNbaWeeklyLineup";

function openExternal(url) {
  if (typeof url !== "string" || classifyUrl(url) === "block") return Alert.alert("Link unavailable");
  Linking.openURL(url).catch(() => Alert.alert("Link unavailable"));
}
const fullHeightScreens = new Set(["News", "Game article", "News article", "Matchup", "Game"]);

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
  const [tab, jump] = useState("Home"),
    [stack, setStack] = useState([]);
  const nbaPreviewRecord = useNbaWeeklyPreview(NBA_PREVIEW_ENABLED);
  const open = (screen) => setStack((old) => [...old, screen]);
  const close = () => setStack((old) => old.slice(0, -1));
  const edit = (step) => save({ step, editing: true });
  const done = () => {
    if (save({ step: "Home", editing: false })) {
      jump("Home");
      setStack([]);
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
  const shared = { p, save, follow, open, jump, edit, nbaPreviewRecord, nbaPreviewEnabled:NBA_PREVIEW_ENABLED };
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
          <T bold numberOfLines={1}>{stack.at(-1).type === NBA_PREVIEW_ROUTE ? "NBA lineups" : stack.at(-1).type}</T>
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
        {[{ type: tab }, ...stack].map((screen, i) => (fullHeightScreens.has(screen.type) || (screen.type === NBA_PREVIEW_ROUTE && screen.stage === "create")) ? (
          <View key={i + screen.type} style={{ flex: 1, display: i === stack.length ? "flex" : "none" }}>
            <Screen screen={screen} {...shared} active={i === stack.length} />
          </View>
        ) : (
          <ScrollView
            key={i + screen.type}
            style={{ display: i === stack.length ? "flex" : "none" }}
            scrollsToTop={i === stack.length}
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={content}
          >
            <Screen screen={screen} {...shared} active={i === stack.length} />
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
                setStack([]);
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
  const { p, open } = props;
  switch (screen.type) {
    case "Home":
      return <Home {...props} discovery={<Discovery p={p} open={open} />} />;
    case "Scores":
    case "Scoreboard":
      return <Scoreboard {...props} area={screen.area} />;
    case "Players":
      return <AllPlayers area={screen.area} open={open} />;
    case "Player":
      return <Player {...props} person={screen.person} />;
    case "Game":
      return <Game {...props} game={screen.game} />;
    case "Props":
    case "Explore":
      return <Research {...props} explore={screen.type === "Explore"} />;
    case "Prop history":
      return <History person={screen.person} />;
    case "Play":
      return <Play {...props} />;
    case NBA_PREVIEW_ROUTE:
      return <NativeNbaWeeklyLineup screen={screen} record={props.nbaPreviewRecord} open={open} />;
    case "College playoff":
      return <Playoff />;
    case "Story":
      return <Story {...props} story={screen.story} />;
    case "Profile":
      return <Profile {...props} />;
    case "Native Props":
      return <NativeProps />;
    case "Predict":
      return <NativePredict navigate={()=>open({type:"Play"})}/>;
    case "Esports":
      return <NativeEsports navigate={()=>open({type:"Scores"})}/>;
    case "UFC":
      return <NativeUfc route={{tab:"predict"}}/>;
    case "Bracket":
      return <NativeBracket />;
    case "News":
      return <NativeNews active={props.active} openExternal={openExternal}
        onStory={story=>open({type:story.kind ? "Game article" : "News article", story})} />;
    case "Game article":
      return <GameStoryDetail story={screen.story}
        navigate={path=>open({type:"Matchup", path})} />;
    case "News article":
      return <ConversationDetail story={screen.story} openExternal={openExternal} />;
    case "Matchup":
      return <NativeScoreDetail key={screen.path} path={screen.path} active={props.active} />;
  }
}
function Discovery({ p, open }) {
  const inputs = p.inputs.filter((a) => a.kind === "school");
  if (p.hometown && p.homeState)
    inputs.push({
      kind: "place",
      state: p.homeState,
      name: p.hometown,
      role: "Hometown",
    });
  const story = rank({ ...p, inputs, interests: [] }).find((s) => s.score);
  if (!story) return null;
  return (
    <View style={{ gap: 10 }}>
      <T bold size={22}>
        Discover someone
      </T>
      <Item
        title={story.name + " · " + story.title}
        subtitle={story.reason + " · Archive"}
        onPress={() => open({ type: "Story", story })}
      />
    </View>
  );
}
function Profile({ p, save, edit, follow, open }) {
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
        ["Props board", "Native Props"],
        ["Predictions", "Predict"],
        ["Esports live", "Esports"],
        ["UFC picks and lineups", "UFC"],
        ["College playoff", "Bracket"],
        ["Sports news", "News"],
      ].map(([label,type])=><Item key={type} title={label} onPress={()=>open({type})}/>)}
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
