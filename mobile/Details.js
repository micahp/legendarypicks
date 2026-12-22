import React, { useContext, useState, useEffect } from "react";
import { View, Share, Linking, Alert } from "react-native";
import { Theme, T, Item, Button, Search, wrap } from "./ui";
import { Notice, Players } from "./Boards";
import { athletes } from "./coverage.cjs";
import { fold, schools } from "./directory.cjs";
import { useResource } from "./data";
import { stories } from "./pilot.cjs";
import { route as nbaPreviewRoute } from "./nbaWeeklyPreview.cjs";

export function Research({ p, open, explore = false, follow }) {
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
  const followed = term
    ? []
    : athletes.filter((a) => p.follows.includes(a.follow));
  const hits = term.length >= 2 && query === term ? resource.data : null;
  const rows = hits || matches.slice(0, 10);
  const teams = [...new Set(athletes.map((a) => a.team))].filter((t) =>
    fold(t).includes(normalized),
  );
  return (
    <>
      <T size={34} bold>
        {explore ? "Explore" : "Prop history"}
      </T>
      <Search
        placeholder={
          explore ? "Search people or teams" : "Search by player name"
        }
        value={q}
        onChangeText={set}
      />
      {term.length >= 2 && resource.error && (
        <Button label="Search unavailable · Retry" onPress={resource.retry} />
      )}
      {explore &&
        stories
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
      {!term && (
        <T bold size={19}>
          {followed.length ? "Following" : "Player directory"}
        </T>
      )}
      <View>
        {(followed.length ? followed : rows).map((a) => (
          <Item
            key={a.id}
            title={a.name}
            subtitle={[a.league.toUpperCase(), a.team]
              .filter(Boolean)
              .join(" · ")}
            onPress={() =>
              open({ type: explore ? "Player" : "Prop history", person: a })
            }
          />
        ))}
      </View>
      {!rows.length && (
        <T color={c.muted}>
          {!hits && !resource.error && term.length >= 2
            ? "Searching…"
            : "No matches."}
        </T>
      )}
      {explore &&
        teams
          .slice(0, 8)
          .map((team) => <View key={team}>{follow(team, team)}</View>)}
    </>
  );
}
export function Player({ person, open, follow }) {
  const c = useContext(Theme);
  const resource = useResource(
    "player/" + person.id + "?league=" + encodeURIComponent(person.league),
    (value) => {
      if (
        value.id !== person.id ||
        value.league !== person.league ||
        value.name !== person.name
      )
        throw Error();
      return value;
    },
  );
  const data = resource.data;
  const entry = athletes.find((x) => x.id === person.id);
  const stats =
    person.league === "nba"
      ? { PTS: "points", REB: "rebounds", AST: "assists" }
      : {
          pass_yds: "passing yds",
          rush_yds: "rushing yds",
          rec_yds: "receiving yds",
          rec: "catches",
        };
  return (
    <>
      <T bold size={34}>
        {person.name}
      </T>
      <T color={c.muted}>
        {[person.league.toUpperCase(), data?.team, data?.position]
          .filter(Boolean)
          .join(" · ")}
      </T>
      {!!entry?.school && <T>{schools[entry.school][0]}</T>}
      <View style={wrap}>
        {entry && follow(entry.follow, entry.name)}
        {data && (
          <Button
            label="Prop history"
            onPress={() => open({ type: "Prop history", person })}
          />
        )}
      </View>
      <T bold size={23}>
        Recent games
      </T>
      {!data?.recent_games?.length ? (
        <Notice resource={resource} empty="No recent game logs available." />
      ) : (
        data.recent_games.slice(0, 8).map((g, i) => (
          <Item
            key={i}
            title={[g.date, g.opponent && "vs " + g.opponent]
              .filter(Boolean)
              .join(" · ")}
            subtitle={Object.entries(stats)
              .filter(([k]) => Number.isFinite(g.stats?.[k]))
              .map(([k, label]) => g.stats[k] + " " + label)
              .join(" · ")}
          />
        ))
      )}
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
export function Game({ game, p, save, open, follow }) {
  const c = useContext(Theme);
  const players = athletes.filter((a) => game.teams.includes(a.team));
  const pick = p.picks?.[game.id];
  return (
    <>
      <T bold color={c.muted}>
        {game.league.toUpperCase() + " · " + game.state}
      </T>
      <T size={31} bold>
        {game.title}
      </T>
      <T>
        {game.dayOnly
          ? new Date(game.time).toLocaleDateString()
          : new Date(game.time).toLocaleString()}
      </T>
      {game.state === "Live" && !!game.detail && <T>{game.detail}</T>}
      {game.state === "Scheduled" &&
        !game.dayOnly &&
        game.time > Date.now() && (
          <>
            <T size={22} bold>
              Who wins?
            </T>
            <T color={c.muted}>Your pick stays on this device.</T>
            <View style={wrap}>
              {game.teams.map((team) => (
                <Button
                  key={team}
                  label={team}
                  selected={pick?.team === team}
                  onPress={() => {
                    if (Date.now() >= game.time)
                      return Alert.alert("Picks are closed");
                    save({ picks: { ...p.picks, [game.id]: { team, game } } });
                  }}
                />
              ))}
            </View>
          </>
        )}
      {!!players.length && (
        <>
          <T size={22} bold>
            Players
          </T>
          <Players rows={players} open={open} limit={6} />
        </>
      )}
      <View style={wrap}>
        {game.teams.filter((t) => t !== "TBD").map((t) => follow(t, t))}
      </View>
    </>
  );
}
export function Play({ p, jump, open, nbaPreviewEnabled = false }) {
  const c = useContext(Theme);
  const picks = Object.values(p.picks || {}).sort(
    (a, b) => b.game.time - a.game.time,
  );
  return (
    <>
      <T bold size={34}>
        Play
      </T>
      {nbaPreviewEnabled && <Item title="NBA weekly lineup" subtitle="Offline example · Create, review and simulate live scoring" onPress={()=>open(nbaPreviewRoute())} />}
      <T bold size={22}>
        My picks
      </T>
      <T color={c.muted}>
        {picks.length
          ? "Saved on this device"
          : "Open an upcoming matchup in Scores to pick a winner."}
      </T>
      {picks.map(({ team, game }) => (
        <Item
          key={game.id}
          title={team}
          subtitle={
            game.teams.join(" at ") +
            " · " +
            new Date(game.time).toLocaleDateString()
          }
        />
      ))}
      <Button primary label="Find a game" onPress={() => jump("Scores")} />
      <Item
        title="College Football Playoff"
        subtitle="View the field"
        onPress={() => open({ type: "College playoff" })}
      />
    </>
  );
}
export function Playoff() {
  const r = useResource("brackets/cfp-2026");
  return (
    <>
      <T size={30} bold>
        College Football Playoff
      </T>
      {r.data?.teams?.length ? (
        <>
          <T bold>
            {r.data.state === "official" ? "Official field" : "Projected field"}{" "}
            · {new Date(r.data.publishedAt).toLocaleDateString()}
          </T>
          <View>
            {r.data.teams.map((t) => (
              <Item
                key={t.id}
                title={t.seed + ". " + t.name}
                subtitle={t.record}
              />
            ))}
          </View>
        </>
      ) : (
        <Notice resource={r} empty="The field has not been published." />
      )}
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
