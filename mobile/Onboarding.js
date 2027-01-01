// The three-screen onboarding (docs/specifications/MOBILE-ONBOARDING.md, "First minute on mobile"):
// 1 What do you follow? (at least one league, no Skip), 2 Where are you from? (optional hometown
// and schools, a sourced Did you know?), 3 Discover something new (a verified introduction, More
// to follow and search). No welcome screen and no sign-in gate.
import React, { useContext, useEffect, useMemo, useRef, useState } from "react";
import { View, Modal, FlatList, Pressable, KeyboardAvoidingView, Platform, ScrollView, Keyboard, Linking, Alert } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import UpcomingDiscovery from "./UpcomingDiscovery";
import { useDiscoveryFeeds, usePlayerMatches } from "./useDiscoveryFeeds";
import { combine, unique } from "./discoveryFeeds.cjs";
import { DiscoveryMark, StoryCover } from "./DiscoveryArt";
import { changeFollow } from "./mobileFollows.cjs";
import { heading, sections, subtitle, discoverySearch, suggestions } from "./discoveryPresentation.cjs";
import * as Location from "expo-location";
import { searchDirectory, stateCode, schoolFor, colleges, fold } from "./directory.cjs";
import {
  LEAGUE_CHOICES, STEPS, factFor, checksFor, rankIntros, leagueEntity, searchHometown, hometownLabel,
  isFollowing, keyOf, toggle, destination,
} from "./discovery.cjs";
import { T, Button, Icon, Search, Item, Theme, wrap, horizontal, content } from "./ui";
import SportIcon from "./SportIcon";
import { measure, track, useActivity, useArm, useVerified } from "./discoveryEvents";

const TITLES = { Follow: "What do you follow?", From: "Where are you from?", Discover: "Discover something new" };
const ICON = { ligamx: "soccer", pwhl: "hockey" };

function Header({ index, onBack, onSkip, editing, onDone }) {
  const c = useContext(Theme);
  return (
    <View style={[horizontal, { justifyContent: "space-between", minHeight: 44 }]}>
      {index > 0 ? <Button label="Back" icon="back" plain onPress={onBack} />
        : <T bold size={26} color={c.brand} accessibilityLabel="Legendary Picks" style={{ fontStyle: "italic" }}>LP</T>}
      <View accessibilityLabel={"Step " + (index + 1) + " of 3"} style={{ flexDirection: "row", gap: 6, flex: 1, maxWidth: 150, marginHorizontal: 12 }}>
        {STEPS.map((s, i) => (
          <View key={s} style={{ height: 5, flex: 1, borderRadius: 3, backgroundColor: i <= index ? c.brand : c.line }} />
        ))}
      </View>
      {editing ? <Button plain label="Done" onPress={onDone} />
        : onSkip ? <Button plain label="Skip" onPress={onSkip} /> : <View style={{ width: 44 }} />}
    </View>
  );
}

// Screen 1. Every covered league on one page with visible checks. Continue waits for one.
function Leagues({ p, save }) {
  const c = useContext(Theme);
  const choose = (id) => save(changeFollow(p, leagueEntity(id), !p.leagues.includes(id)));
  return (
    <>
      <T color={c.muted} size={17}>Choose at least one league to follow. We’ll show its scores and picks first.</T>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
        {LEAGUE_CHOICES.map((choice) => {
          const yes = p.leagues.includes(choice.id);
          return (
            <Pressable key={choice.id} onPress={() => choose(choice.id)} accessibilityRole="checkbox"
              accessibilityLabel={choice.label} accessibilityState={{ checked: yes }}
              style={({ pressed }) => [horizontal, {
                width: "47%", flexGrow: 1, minHeight: 56, paddingHorizontal: 14, borderRadius: 16,
                borderWidth: 1.5, borderColor: yes ? c.brand : c.line, backgroundColor: yes ? c.tint : c.surface,
                opacity: pressed ? 0.75 : 1,
              }]}>
              <SportIcon sport={ICON[choice.id] || choice.id} size={22} color={yes ? c.action : c.fg} />
              <T bold size={16} style={{ flex: 1 }}>{choice.label}</T>
              {yes && <Icon name="check" color={c.action} size={20} />}
            </Pressable>
          );
        })}
      </View>
    </>
  );
}

function Picker({ kind, select, close }) {
  const c = useContext(Theme), [query, set] = useState("");
  const rows = useMemo(() => (kind === "hometown" ? searchHometown(query) : searchDirectory("school", query, "").slice(0, 60)), [kind, query]);
  const choose = (item) => { Keyboard.dismiss(); select(item); close(); };
  return (
    <Modal visible onRequestClose={close} animationType="slide">
      <SafeAreaView style={{ flex: 1, backgroundColor: c.bg }}>
        <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1, paddingHorizontal: 20, gap: 12 }}>
          <View style={[horizontal, { justifyContent: "space-between" }]}>
            <T bold size={24}>{kind === "hometown" ? "Hometown" : "College or university"}</T>
            <Button plain label="Cancel" onPress={close} />
          </View>
          <Search autoFocus placeholder={kind === "hometown" ? "City and state, like Las Vegas, NV" : "Search schools or mascots"}
            value={query} onChangeText={set} maxLength={100} returnKeyType="search"
            onSubmitEditing={() => { if (fold(query) && rows.length === 1) choose(rows[0]); }} />
          <FlatList data={rows} keyboardShouldPersistTaps="handled" initialNumToRender={12} keyExtractor={(x) => x.id}
            renderItem={({ item }) => <Item title={kind === "hometown" ? item.label : item.name} subtitle={item.detail} onPress={() => choose(item)} />}
            ListEmptyComponent={fold(query) ? <T color={c.muted}>No matches. Try a different spelling.</T>
              : <T color={c.muted}>{kind === "hometown" ? "Type a city. Searches stay on this phone." : "Type a school name."}</T>} />
        </KeyboardAvoidingView>
      </SafeAreaView>
    </Modal>
  );
}

function Field({ label, optional, value, hint, icon, onPress }) {
  const c = useContext(Theme);
  return (
    <View style={{ gap: 8 }}>
      <T bold size={15}>{label}{optional ? <T size={15} color={c.muted}> (optional)</T> : null}</T>
      <Pressable accessibilityRole="button" accessibilityLabel={label + (value ? ", " + value : "")} onPress={onPress}
        style={[horizontal, { borderRadius: 14, backgroundColor: c.surface, paddingHorizontal: 16, minHeight: 56 }]}>
        <Icon name={icon} color={c.muted} />
        <T style={{ flex: 1 }} size={17} color={value ? c.fg : c.muted}>{value || hint}</T>
      </Pressable>
    </View>
  );
}

// Screen 2. Both answers are optional and Continue never waits. Location is only used after the
// person confirms the city it found.
function From({ p, save, pick, fact }) {
  const c = useContext(Theme);
  const [busy, setBusy] = useState(false), [suggest, setSuggest] = useState(null), [error, setError] = useState("");
  const schools = p.inputs.filter((a) => a.kind === "school");
  async function locate() {
    setBusy(true); setError(""); setSuggest(null);
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) { setError("Location is off. You can search by name."); return; }
      const { coords } = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Low });
      const [address] = await Location.reverseGeocodeAsync({ latitude: coords.latitude, longitude: coords.longitude });
      const code = stateCode(address?.region);
      if (!code || !address?.city || address.isoCountryCode !== "US") throw Error();
      setSuggest({ homeState: code, hometown: address.city });
    } catch {
      setError("Couldn’t find a U.S. city. Try searching by name.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <T color={c.muted} size={17}>Find teams and athletes with ties to you.</T>
      <Field label="Hometown" icon="pin" value={hometownLabel(p)} hint="Search city and state" onPress={() => pick("hometown")} />
      <View style={wrap}>
        <Button icon="pin" plain disabled={busy} label={busy ? "Finding your city…" : "Use current location"} onPress={locate} />
        {!!p.homeState && <Button plain label="Remove hometown" onPress={() => save({ homeState: "", hometown: "" })} />}
      </View>
      {!!error && <T color={c.muted}>{error}</T>}
      {suggest && (
        <View style={{ gap: 8 }}>
          <T>Use {suggest.hometown}, {suggest.homeState} as your hometown?</T>
          <View style={wrap}>
            <Button label="Use this city" onPress={() => { save(suggest); setSuggest(null); }} />
            <Button plain label="Not now" onPress={() => setSuggest(null)} />
          </View>
        </View>
      )}
      <Field label="College or university" optional icon="search" hint={schools.length ? "Add another school" : "Search schools"} onPress={() => pick("school")} />
      {schools.map((a) => (
        <Item key={a.id} title={a.name} subtitle={[colleges[a.schoolId]?.[2], a.city, a.state].filter(Boolean).join(" · ")}
          trailing={<Button plain label="Remove" onPress={() => save({ inputs: p.inputs.filter((x) => x.id !== a.id) })} />} />
      ))}
      {fact && (
        <View accessibilityLiveRegion="polite" style={{ gap: 4 }}>
          <T bold size={17} color={c.action}>Did you know?</T>
          <T size={17}>{fact.text}</T>
          <Pressable accessibilityRole="link" onPress={() => Linking.openURL(fact.sources[0]).catch(() => Alert.alert("Source unavailable"))}>
            <T size={14} color={c.muted}>Source ↗</T>
          </Pressable>
        </View>
      )}
    </>
  );
}

function FollowButton({ p, entity, onFollow, label }) {
  const yes = isFollowing(p, entity);
  return <Button selected={yes} label={yes ? "Following" : label || "+ Follow"}
    onPress={() => onFollow(entity, !yes)} style={{ minHeight: 44, paddingHorizontal: 12, maxWidth: "58%", flexShrink: 1 }} />;
}

// Screen 3. The best verified introduction, why it fits, its source and its own Follow.
function Discover({ p, save, ranked, more, onFollow, feed }) {
  const c = useContext(Theme);
  const lead = ranked[0];
  const [query, setQuery] = useState("");
  const remote = usePlayerMatches(query);
  const hits = useMemo(() => {
    const q = fold(query);
    if (q.length < 2) return [];
    const matches = Object.values(feed.feeds).flat().filter(r => fold(r.title).includes(q));
    return unique([...matches, ...discoverySearch(query), ...(remote?.rows || [])]).slice(0, 12);
  }, [query, remote, feed.feeds]);
  useEffect(() => {
    for (const r of ranked.slice(0, 3)) measure("intro_impression", { intro: r.id, reason: r.reason.code, rank: r.rank, version: r.version, surface: "onboarding", entity: keyOf(r.entity) });
  }, [ranked.map((r) => r.id).join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  const readStory = (intro) => {
    measure("intro_open", { intro: intro.id, reason: intro.reason?.code, rank: intro.rank, version: intro.version, surface: "onboarding", entity: keyOf(intro.entity) });
    Linking.openURL(intro.sources[0]).catch(() => Alert.alert("Story unavailable"));
  };
  const hide = (intro, kind) => {
    if (kind === "known") save({ known: [...new Set([...(p.known || []), intro.id])] });
    else save({ hideSet: toggle(p.hideSet, intro.id, true), hidden: [...new Set([...(p.hidden || []), intro.id])] });
    track({ action: kind === "known" ? "known" : "hide", entity: keyOf(intro.entity), surface: "onboarding", intro });
  };
  const [menu, setMenu] = useState(null);
  const row = (r, shared = false) => {
    const detail = subtitle(r);
    return (
      <View key={keyOf(r.entity)} style={[horizontal, { paddingLeft: shared ? 18 : 0, minHeight: 68, paddingVertical: 7, gap: 12 }]}>
        <DiscoveryMark entity={r.entity} hideTeam={shared} />
        <View style={{ flex: 1, gap: 3 }}>
          <T bold size={16}>{r.entity.name}</T>
          {!shared && !!detail && <T size={13} color={c.muted}>{detail}</T>}
        </View>
        <FollowButton p={p} entity={r.entity} onFollow={(e, on) => onFollow(e, on, r)} />
      </View>
    );
  };
  const open = !!lead && menu === lead.id;
  const options = lead && (
    <Pressable accessibilityRole="button" accessibilityLabel="Why this suggestion and more options"
      accessibilityState={{ expanded: open }} onPress={() => setMenu(open ? null : lead.id)}
      style={{ minHeight: 44, minWidth: 44, alignItems: "center", justifyContent: "center" }}>
      <T bold color={c.muted}>•••</T>
    </Pressable>
  );
  const compact = lead && !lead.story && !lead.sources.length;
  const body = lead?.id === "reyes"
    ? "Jordy Reyes grew up cheering for the Dynamo with his parents. Years later, he represented Houston in eMLS."
    : lead?.body;
  return (
    <>
      {lead ? (
        <View style={{ gap: 10 }}>
          {compact ? (
            <>
              <View style={[horizontal, { justifyContent: "space-between" }]}>
                <T bold size={20} style={{ flex: 1 }} accessibilityRole="header">{heading(lead, p)}</T>
                {options}
              </View>
              {row(lead)}
            </>
          ) : lead.story ? (
            <>
              <StoryCover intro={lead} />
              {!!body && <T size={15} color={c.fg} style={{ lineHeight: 22 }}>{body}</T>}
            </>
          ) : (
            <>
              <T bold size={20} accessibilityRole="header">{heading(lead, p)}</T>
              <View style={[horizontal, { gap: 14 }]}>
                <DiscoveryMark entity={lead.entity} size={70} />
                <View style={{ flex: 1, gap: 4 }}>
                  <T bold size={23} accessibilityRole="header">{lead.title}</T>
                  <T color={c.muted} size={14}>{subtitle(lead)}</T>
                </View>
              </View>
              {!!body && body !== lead.detail && <T size={15}>{body}</T>}
            </>
          )}
          {!!lead.dated && <T size={13} color={c.muted}>Story from {lead.dated}</T>}
          {!compact && <View style={[horizontal, { gap: 6 }]}>
            {!!lead.sources[0] && <Button plain label={lead.story ? "Read the story" : "Source"} onPress={() => readStory(lead)} />}
            <View style={{ flexGrow: 1 }} />
            {destination(lead.entity) && <FollowButton p={p} entity={lead.entity} label={lead.followLabel} onFollow={(e, on) => onFollow(e, on, lead)} />}
            {options}
          </View>}
          {open && <View>
            <T size={14} color={c.muted}>{lead.reason.text}</T>
            <View style={wrap}>
              <Button plain label="Already knew them" onPress={() => { setMenu(null); hide(lead, "known"); }} />
              <Button plain label="Not for me" onPress={() => { setMenu(null); hide(lead, "hide"); }} />
            </View>
          </View>}
        </View>
      ) : !more.length ? (
        <T bold size={24} accessibilityRole="header">{feed.loading ? "Finding suggestions…" : "Who else do you follow?"}</T>
      ) : null}
      {sections(more, p, lead).map(({ label, items, showHeading, shared }) => (
        <View key={label} style={!showHeading && compact ? { marginTop: -20 } : undefined}>
          {showHeading && <T bold size={20} accessibilityRole="header" style={{ marginBottom: 6 }}>{label}</T>}
          {label === "Tennis" && <UpcomingDiscovery league="tennis" />}
          {label === "UFC fighters" && <UpcomingDiscovery league="ufc" />}
          {items.map((item, i) => row(item, shared && i > 0))}
        </View>
      ))}
      {!!feed.failed.length && (
        <Button plain label="Retry unavailable suggestions" onPress={feed.retry} />
      )}
      <Search placeholder="Search athletes and teams" value={query} onChangeText={setQuery} returnKeyType="search" />
      {query.trim().length >= 2 && <View>{hits.length ? hits.map(item => row(item)) : <T color={c.muted}>{!remote ? "Searching…" : remote.error ? "Player search unavailable." : "No matches you can follow yet."}</T>}</View>}
    </>
  );
}

export default function Onboarding({ p, save, editing, done, follow }) {
  const c = useContext(Theme);
  const [kind, pick] = useState(null);
  const index = Math.max(0, STEPS.indexOf(p.step));
  const step = STEPS[index];
  const started = useRef(Date.now());
  const arm = useArm();
  const activity = useActivity(p.activityOff);
  // Every answer changes the revision, so a late live check can never show an old answer's fact.
  const revision = [p.homeState, p.hometown, p.inputs.map((a) => a.id).join("|"), p.leagues.join("|")].join("/");
  const verified = useVerified(checksFor(p), revision);
  const fact = factFor(p, verified);
  const [kept, keep] = useState([]); // followed during this visit: stay on screen 3 as Following
  useEffect(() => { if (step !== "Discover") keep([]); }, [step]);
  const ranked = useMemo(() => rankIntros(p, { verified, activity, arm, fact, keep: kept }), [p, verified, activity, arm, fact && fact.id, kept]); // eslint-disable-line react-hooks/exhaustive-deps
  const feed = useDiscoveryFeeds(step === "Discover" ? p.leagues : []);
  const more = useMemo(() => combine(p, ranked, suggestions(p, ranked, kept), feed.feeds, kept),
    [p, ranked, kept, feed.feeds]);
  const lastFact = useRef(null);
  useEffect(() => {
    if (!p.startedAt && !editing) { save({ startedAt: Date.now() }); measure("onboarding_start", { surface: "onboarding", version: null }); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { measure("onboarding_screen", { screen: step, surface: "onboarding" }); }, [step]);
  useEffect(() => {
    if (fact && lastFact.current !== fact.id) measure("fact_shown", { fact: fact.id, surface: "onboarding" });
    lastFact.current = fact ? fact.id : null;
  }, [fact && fact.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const finish = (exit) => {
    if (!editing) measure("onboarding_complete", { exit, ms: Date.now() - (p.startedAt || started.current), follows: p.follows.length,
      version: ranked[0]?.version || null, surface: "onboarding" });
    done();
  };
  const back = () => save({ step: STEPS[index - 1] });
  const next = () => (index === 2 ? finish("home") : save({ step: STEPS[index + 1] }));
  const choose = (item) => {
    if (kind === "hometown") save({ homeState: item.homeState, hometown: item.hometown });
    if (kind === "school" && !p.inputs.some((a) => a.schoolId === item.id)) save({ inputs: [...p.inputs, schoolFor(item.id)] });
  };
  const onFollow = (entity, on, intro) => {
    if (follow(entity, on, { surface: "onboarding", intro }) === false) return;
    if (on) keep(keys => [...new Set([...keys, keyOf(entity)])]);
  };

  return (
    <>
      <ScrollView style={{ flex: 1 }} key={index} contentContainerStyle={[content, { flexGrow: 1 }]} keyboardShouldPersistTaps="handled">
        <Header index={index} editing={editing} onDone={() => { if (p.leagues.length) done(); }}
          onBack={back} onSkip={index === 1 ? () => save({ step: "Discover" }) : index === 2 ? () => finish("skip") : null} />
        {step !== "Discover" && <T size={34} bold accessibilityRole="header">{TITLES[step]}</T>}
        {step === "Follow" && <Leagues p={p} save={save} />}
        {step === "From" && <From p={p} save={save} pick={pick} fact={fact} />}
        {step === "Discover" && <Discover p={p} save={save} ranked={ranked} more={more} feed={feed} onFollow={onFollow} />}
        {step !== "Discover" && <>
          <View style={{ flex: 1 }} />
          <Button primary label="Continue" onPress={next} disabled={index === 0 && !p.leagues.length} />
        </>}
        {index === 0 && !p.leagues.length && <T size={14} color={c.muted} style={{ textAlign: "center" }}>Choose at least one to continue.</T>}
        {kind && <Picker kind={kind} select={choose} close={() => pick(null)} />}
      </ScrollView>
      {step === "Discover" && (
        <View style={{ paddingHorizontal: 20, paddingVertical: 10, backgroundColor: c.bg }}>
          <Button primary label="Go to Home" onPress={next} />
        </View>
      )}
    </>
  );
}
