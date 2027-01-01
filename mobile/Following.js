// Home's Following and Discover something new (MOBILE-ONBOARDING.md, "Home layout"). Following is
// only what the fan chose; recommendations stay in their own section with a sourced reason.
import React, { useContext, useMemo, useState } from "react";
import { View, Linking, Alert } from "react-native";
import { T, Button, Item, Theme, wrap } from "./ui";
import { useScores } from "./data";
import {
  followed, destination, rankIntros, checksFor, factFor, keyOf, toggle, onIds, choiceById, introTitle,
} from "./discovery.cjs";
import { measure, track, useActivity, useArm, useVerified } from "./discoveryEvents";

const TYPE = { athlete: "Athlete", team: "Team", league: "League" };

function teamOf(f) {
  return f.type === "team" ? f.name : f.type === "athlete" ? f.team : null;
}
// The latest verified game for a followed team, or the team an athlete plays for. Finals and live
// games come from the same score feeds as Scores; nothing is shown when a feed has nothing.
function updateFor(f, rows) {
  const team = teamOf(f);
  if (!team) return null;
  const games = rows.filter((g) => g.teams.includes(team)).sort((a, b) => b.time - a.time);
  const g = games.find((x) => x.state === "Live") || games.find((x) => x.state === "Final") || games.find((x) => x.state === "Scheduled");
  if (!g) return null;
  const who = f.type === "athlete" ? f.name.split(" ").slice(-1)[0] + "’s team: " : "";
  if (g.state === "Scheduled") return who + "next " + g.title + " · " + new Date(g.time).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" });
  return who + (g.state === "Live" ? "Live · " : "Final · ") + g.title;
}

export function FollowingSection({ p, open, jump, active }) {
  const c = useContext(Theme);
  const list = followed(p);
  const leagues = [...new Set(list.map((f) => f.league).filter((l) => choiceById[l]?.leagues.includes(l)))];
  const today = useScores(leagues, 0, active && leagues.length > 0);
  const yesterday = useScores(leagues, -1, active && leagues.length > 0);
  const rows = [...(today.rows || []), ...(yesterday.rows || [])];
  return (
    <View style={{ gap: 6 }}>
      <View style={[wrap, { justifyContent: "space-between" }]}>
        <T bold size={23} accessibilityRole="header">Following</T>
        {!!list.length && <Button plain label="Manage" onPress={() => jump("Profile")} />}
      </View>
      {!list.length ? (
        <>
          <T color={c.muted}>You’re not following anyone yet.</T>
          <Button label="Find athletes and teams" onPress={() => open({ type: "Explore" })} />
        </>
      ) : (
        <View>
          {list.map((f) => {
            const to = destination(f);
            return (
              <Item key={f.key} title={f.name}
                subtitle={updateFor(f, rows) || (f.type === "league" ? "League" : [TYPE[f.type], choiceById[f.league]?.label || f.league?.toUpperCase(), f.team].filter(Boolean).join(" · "))}
                onPress={to ? () => { track({ action: "open", entity: f.key, sport: choiceById[f.league]?.sport, surface: "home_following" }); open(to); } : undefined} />
            );
          })}
        </View>
      )}
    </View>
  );
}

// One fresh introduction at a time. Followed, hidden, muted and already-known subjects never
// return; "Less like this" lowers similar ones and can be undone.
export function DiscoverSection({ p, save, open, follow }) {
  const c = useContext(Theme);
  const arm = useArm();
  const activity = useActivity(p.activityOff);
  const revision = [p.homeState, p.hometown, (p.leagues || []).join("|")].join("/");
  const verified = useVerified(checksFor(p), revision);
  const ranked = useMemo(() => rankIntros(p, { verified, activity, arm, fact: factFor(p, verified) }), [p, verified, activity, arm]);
  const [why, setWhy] = useState(false);
  const [undo, setUndo] = useState(null);
  const intro = ranked[0];
  React.useEffect(() => {
    if (intro) measure("intro_impression", { intro: intro.id, reason: intro.reason.code, rank: intro.rank, version: intro.version, surface: "home", entity: keyOf(intro.entity) });
  }, [intro && intro.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!intro && !undo) return null;
  const less = () => {
    save({ lessSet: toggle(p.lessSet, intro.id, true), hideSet: toggle(p.hideSet, intro.id, true), hidden: [...new Set([...(p.hidden || []), intro.id])] });
    track({ action: "less", entity: keyOf(intro.entity), sport: (intro.sports || [])[0], surface: "home", intro });
    setUndo(intro);
  };
  const restore = () => {
    save({ lessSet: toggle(p.lessSet, undo.id, false), hideSet: toggle(p.hideSet, undo.id, false), hidden: (p.hidden || []).filter((x) => x !== undo.id) });
    setUndo(null);
  };
  return (
    <View style={{ gap: 8 }}>
      <T bold size={23} accessibilityRole="header">Discover something new</T>
      {undo && (
        <View style={wrap}>
          <T color={c.muted}>Showing less like {undo.title.split(" · ")[0]}.</T>
          <Button plain label="Undo" onPress={restore} />
        </View>
      )}
      {intro && (
        <View style={{ gap: 6 }}>
          {!!intro.kicker && <T bold size={13} color={c.action}>{intro.kicker.join(" · ").toUpperCase()}{intro.dated ? " · STORY FROM " + intro.dated.toUpperCase() : ""}</T>}
          <T bold size={20}>{intro.title}</T>
          {!!(intro.body || intro.detail) && <T color={c.muted}>{intro.body || intro.detail}</T>}
          {why && <T size={14} color={c.muted}>{intro.reason.text}{intro.sources[0] ? " Source: " + intro.sources[0].replace(/^https:\/\/(www\.)?/, "").split("/")[0] + "." : ""}</T>}
          {why && intro.entity && (
            <Button plain label={"Don’t suggest " + intro.entity.name} onPress={() => {
              save({ muteSet: toggle(p.muteSet, keyOf(intro.entity), true) });
              track({ action: "mute", entity: keyOf(intro.entity), surface: "home", intro });
              setWhy(false);
            }} />
          )}
          <View style={wrap}>
            {destination(intro.entity) && follow(intro.entity, intro.followLabel ? intro.followLabel.replace(/^Follow /, "") : intro.entity.name, null, { surface: "home", intro })}
            {!!intro.sources[0] && <Button plain label={intro.story ? "Read ↗" : "Source ↗"} onPress={() => {
              measure("intro_open", { intro: intro.id, reason: intro.reason.code, rank: intro.rank, version: intro.version, surface: "home", entity: keyOf(intro.entity) });
              track({ action: "read", entity: keyOf(intro.entity), sport: (intro.sports || [])[0], surface: "home", intro });
              Linking.openURL(intro.sources[0]).catch(() => Alert.alert("Story unavailable"));
            }} />}
            <Button plain label={why ? "Hide reason" : "Why this?"} onPress={() => setWhy(!why)} />
            <Button plain label="Less like this" onPress={less} />
          </View>
        </View>
      )}
    </View>
  );
}

// Profile: muted and hidden suggestions with undo.
export function MutedList({ p, save }) {
  const hidden = onIds(p.hideSet), muted = onIds(p.muteSet);
  if (!hidden.length && !muted.length && !(p.known || []).length) return null;
  return (
    <View>
      {[...new Set([...hidden, ...(p.known || [])])].map((id) => (
        <Item key={id} title={introTitle(id)} subtitle="Hidden suggestion"
          trailing={<Button plain label="Suggest again" onPress={() => save({
            hideSet: toggle(p.hideSet, id, false), lessSet: toggle(p.lessSet, id, false),
            hidden: (p.hidden || []).filter((x) => x !== id), known: (p.known || []).filter((x) => x !== id),
          })} />} />
      ))}
      {muted.map((key) => (
        <Item key={key} title={key.split(":").slice(2).join(":") || key} subtitle="Muted"
          trailing={<Button plain label="Unmute" onPress={() => save({ muteSet: toggle(p.muteSet, key, false) })} />} />
      ))}
    </View>
  );
}
