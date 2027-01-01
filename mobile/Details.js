import React, { useContext, useState, useEffect } from "react";
import { View, Share, Linking, Alert } from "react-native";
import { Theme, T, Item, Button, Search, wrap } from "./ui";
import { usePickRecord, useReloadWhenActive } from "./PickRecord";
import { logOnce } from "./participation";
import { RankedResults } from "./FollowDetail";
import { Notice } from "./Boards";
import { athletes, followedAthletes } from "./coverage.cjs";
import { fold, schools } from "./directory.cjs";
import { useResource } from "./data";
import { stories } from "./pilot.cjs";
import NativeScoreDetail from "./NativeScoreDetail";
import { statLine } from "./playerStats.cjs";
import { route as nbaPreviewRoute } from "./nbaDfsRules.cjs";

export function Explore({ p, open, follow }) {
  const c = useContext(Theme),
    [q, set] = useState(""),
    [query, search] = useState("");
  const term = q.trim();
  useEffect(() => {
    const t = setTimeout(() => search(term), 300);
    return () => clearTimeout(t);
  }, [term]);
  const resource = useResource(
    query.length >= 2 ? "players/search?q=" + encodeURIComponent(query) : null,
  );
  const normalized = fold(term);
  const matches = athletes.filter((a) => fold(a.name).includes(normalized));
  const followed = term ? [] : followedAthletes(p);
  const hits = term.length >= 2 && query === term ? resource.data : null;
  const rows = hits || matches.slice(0, 10);
  const teams = [...new Set(athletes.map((a) => a.team))].filter((t) =>
    fold(t).includes(normalized),
  );
  return (
    <>
      <T size={34} bold>
        Search
      </T>
      <Search
        placeholder="Search people or teams"
        value={q}
        onChangeText={set}
      />
      {term.length >= 2 && resource.error && (
        <Button label="Search unavailable · Retry" onPress={resource.retry} />
      )}
      {stories
        .filter((s) =>
          fold([s.name, s.tie, s.team, s.places].join(" ")).includes(
            fold(term),
          ),
        )
        .map((story) => (
          <Item
            key={story.id}
            title={story.name}
            subtitle={story.title}
            onPress={() => open({ type: "Story", story })}
          />
        ))}
      {!!followed.length && (
        <T bold size={19}>
          Following
        </T>
      )}
      <View>
        {(term ? rows : followed).map((a) => (
          <Item
            key={a.id}
            title={a.name}
            subtitle={[a.league.toUpperCase(), a.team]
              .filter(Boolean)
              .join(" · ")}
            onPress={() => open({ type: "Player", person: a })}
          />
        ))}
      </View>
      {!!term && !rows.length && (
        <T color={c.muted}>
          {!hits && !resource.error && term.length >= 2
            ? "Searching…"
            : "No matches."}
        </T>
      )}
      {teams.slice(0, 8).map((team) => (
        <View key={team}>{follow(team, team)}</View>
      ))}
    </>
  );
}
// Player opened from a link has only an id; one opened from a list also has a name and league.
export function Player({ person: given, open, follow }) {
  const c = useContext(Theme);
  const resource = useResource(
    "player/" +
      given.id +
      (given.league ? "?league=" + encodeURIComponent(given.league) : ""),
    (value) => {
      if (
        String(value.id) !== String(given.id) ||
        (given.league && value.league !== given.league) ||
        (given.name && value.name !== given.name)
      )
        throw Error();
      return value;
    },
  );
  const data = resource.data;
  const person = {
    ...given,
    id: data?.id ?? given.id,
    name: given.name || data?.name,
    league: given.league || data?.selected_league || data?.league,
  };
  const specialized = ["ufc", "atp", "wta"].includes(person.league) && !!person.name;
  const entry = athletes.find((x) => x.league === person.league && String(x.id) === String(person.id));
  const followId = entry?.follow || ((data || specialized) && person.league && "athlete:" + person.league + ":" + person.id);
  return (
    <>
      <T bold size={34}>
        {person.name || "Player"}
      </T>
      <T color={c.muted}>
        {[person.league?.toUpperCase(), !specialized && data?.team, data?.position]
          .filter(Boolean)
          .join(" · ")}
      </T>
      {!!entry?.school && <T>{schools[entry.school][0]}</T>}
      <View style={wrap}>
        {followId && follow(followId, person.name, entry ? undefined : {
          id: person.id, name: person.name, league: person.league, team: specialized ? undefined : data?.team,
        })}
        {(data || specialized) && (
          <Button
            label="Prop history"
            onPress={() => open({ type: "Prop history", person })}
          />
        )}
      </View>
      {specialized && <RankedResults person={person} open={open} />}
      {(!specialized || !!data?.recent_games?.length) && <>
      <T bold size={23}>
        Recent games
      </T>
      {!data?.recent_games?.length ? (
        <Notice resource={resource} empty="No recent game logs available." />
      ) : (
        data.recent_games.slice(0, 8).map((g, i) => (
          <Item
            key={i}
            title={[g.date, g.opponent && (g.home === false ? "at " : "vs ") + g.opponent]
              .filter(Boolean)
              .join(" · ")}
            subtitle={statLine(person.league, g.stats)}
          />
        ))
      )}
      </>}
    </>
  );
}
export function History({ person }) {
  const c = useContext(Theme),
    [max, more] = useState(12);
  const resource = useResource(
    "props/player/" + person.id + "/history",
    (value) => {
      if (value.player_id !== person.id || !Array.isArray(value.history))
        throw Error();
      return value.history;
    },
  );
  return (
    <>
      <T bold size={29}>
        {person.name}
      </T>
      <T bold>Prop history</T>
      {!resource.data?.length ? (
        <Notice
          resource={resource}
          empty="No recorded lines for this player."
        />
      ) : (
        <>
          <T color={c.muted}>
            Lines by capture date. Results appear after settlement.
          </T>
          <View>
            {resource.data.slice(0, max).map((h) => (
              <Item
                key={h.id}
                title={
                  h.market.split("___")[0].replaceAll("_", " ") +
                  " · " +
                  h.side +
                  " " +
                  (h.line ?? "—")
                }
                subtitle={[
                  new Date(h.captured_at).toLocaleDateString(),
                  h.hit == null ? "Pending" : h.hit ? "Hit" : "Miss",
                  h.actual_value != null ? "Actual " + h.actual_value : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              />
            ))}
          </View>
          {max < resource.data.length && (
            <Button label="Show more" onPress={() => more(max + 12)} />
          )}
        </>
      )}
    </>
  );
}
export function Game({ game, follow, active }) {
  useReloadWhenActive(active);
  return (
    <NativeScoreDetail path={"/game/" + game.id} game={game} active={active}>
      <View style={wrap}>
        {game.teams.filter((t) => t !== "TBD").map((t) => follow(t, t))}
      </View>
    </NativeScoreDetail>
  );
}

function CompetitionCard({ item, open }) {
  const c = useContext(Theme);
  const tone = item.status === "live" ? c.live : item.status === "open" ? c.action : c.muted;
  return (
    <View style={{ gap: 4, paddingVertical: 12, borderTopWidth: 1, borderColor: c.line }}>
      <T bold size={18}>{item.title}</T>
      <T size={14} color={c.muted}>{item.rules}</T>
      <T bold size={14} color={tone}>{item.statusLabel}</T>
      {item.kind === "dfs" && (
        <Button label={item.status === "open" ? "Build a lineup" : "View contest"} onPress={() => open(nbaPreviewRoute())} />
      )}
      {item.kind === "picks" && (
        <Button label={item.status === "locked" || item.status === "final" ? "See picks" : "Make picks"} onPress={() => open({ type: "Predict", league: item.league })} />
      )}
    </View>
  );
}

export function Play({ p, jump, open, navigate, active, nbaPreviewEnabled = false }) {
  const c = useContext(Theme);
  const record = usePickRecord();
  useReloadWhenActive(active);
  useEffect(() => {
    if (active && record.items.length) logOnce("play-competitions", "competition_seen", "play");
  }, [active, record.items.length, record.status]);
  const items = record.items;
  return (
    <>
      <T bold size={34}>
        Play
      </T>
      <T bold size={22}>Competitions</T>
      {!items.length && record.status === "ready" && <T color={c.muted}>Nothing is open right now. New games open on their game day.</T>}
      {record.dfsEnabled && record.lobbyFailed && <T color={c.muted}>NBA Daily Fantasy isn’t available right now.</T>}
      <View>
        {items.map((item) => (
          <CompetitionCard key={item.id} item={item} open={open} />
        ))}
      </View>
      <T bold size={22}>
        More ways to play
      </T>
      <View>
        {[
          ["UFC picks", "Pick winners on the next card", "/leagues/ufc?tab=predict"],
          ["UFC lineup", "Turn your picks into a DraftKings-style lineup", "/leagues/ufc?tab=lineup"],
          ["Bracket Challenge", "College football playoff bracket", "/brackets"],
          ["Predict", "Pick winners in every sport, your record and history", "/predict"],
        ].map(([title, subtitle, path]) => (
          <Item key={path} title={title} subtitle={subtitle} onPress={() => navigate(path)} />
        ))}
      </View>
    </>
  );
}
export function Story({ story, open, follow, p, save }) {
  const c = useContext(Theme);
  const person =
    story.id === "hills"
      ? { id: 10093, name: story.name, league: "nfl" }
      : story.id === "nba:4066328"
        ? athletes.find((a) => a.id === 29436)
        : null;
  return (
    <>
      <T bold color={c.muted}>
        ARCHIVE · {story.date}
      </T>
      <T size={32} bold>
        {story.name}
      </T>
      <T size={24} bold>
        {story.title}
      </T>
      <T size={18}>{story.body}</T>
      <T color={c.muted}>{story.tie}</T>
      {follow(story.id, story.name)}
      {person && (
        <Button
          label="Player profile"
          onPress={() => open({ type: "Player", person })}
        />
      )}
      <Button
        label="Read story ↗"
        onPress={() =>
          Linking.openURL(story.url).catch(() =>
            Alert.alert("Story unavailable"),
          )
        }
      />
      <Button
        label="Share"
        onPress={() =>
          Share.share({
            message: story.name + " · " + story.title + " " + story.url,
          })
        }
      />
      <View style={wrap}>
        {["known", "hidden"].map((k) => (
          <Button
            key={k}
            label={k === "known" ? "Already knew them" : "Hide suggestion"}
            selected={p[k].includes(story.id)}
            onPress={() =>
              save({
                [k]: p[k].includes(story.id)
                  ? p[k].filter((id) => id !== story.id)
                  : [...p[k], story.id],
              })
            }
          />
        ))}
      </View>
    </>
  );
}
