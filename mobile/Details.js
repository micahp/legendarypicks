import React, { useContext, useState, useEffect } from "react";
import { View, Share, Linking, Alert } from "react-native";
import { Theme, T, Item, Button, Search, wrap } from "./ui";
import { usePickRecord, useReloadWhenActive, PickRow, RecordNumbers } from "./PickRecord";
import { phoneOnlyPicks, streakText, teamForSide } from "./pickRecord.cjs";
import { logOnce } from "./participation";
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
  const entry = athletes.find((x) => String(x.id) === String(person.id));
  const followId = entry?.follow || (data && "lp/" + data.id);
  return (
    <>
      <T bold size={34}>
        {person.name || "Player"}
      </T>
      <T color={c.muted}>
        {[person.league?.toUpperCase(), data?.team, data?.position]
          .filter(Boolean)
          .join(" · ")}
      </T>
      {!!entry?.school && <T>{schools[entry.school][0]}</T>}
      <View style={wrap}>
        {followId && follow(followId, person.name, entry ? undefined : {
          id: person.id, name: person.name, league: person.league, team: data.team,
        })}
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
            title={[g.date, g.opponent && (g.home === false ? "at " : "vs ") + g.opponent]
              .filter(Boolean)
              .join(" · ")}
            subtitle={statLine(person.league, g.stats)}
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

function YourRecord({ p, jump }) {
  const c = useContext(Theme);
  const record = usePickRecord();
  const now = Date.now();
  const ahead = record.picks
    .filter((x) => !x.result)
    .sort((a, b) => (a.lockAt || 0) - (b.lockAt || 0));
  const graded = record.picks
    .filter((x) => x.result)
    .sort((a, b) => b.settledAt - a.settledAt);
  const { ungraded } = phoneOnlyPicks(p.picks, record.picks, now);
  const empty = record.status === "ready" && !record.picks.length;
  return (
    <>
      <T bold size={22}>
        Your record
      </T>
      {record.status === "loading" && !record.picks.length && <T color={c.muted}>Loading your picks…</T>}
      {record.status === "error" && (
        <Button label="Couldn’t load your picks · Retry" onPress={record.reload} />
      )}
      {record.status === "ready" && (
        <View style={{ gap: 4 }}>
          <RecordNumbers record={record.record} />
          {!!streakText(record.record) && <T color={c.muted}>{streakText(record.record)}</T>}
        </View>
      )}
      {!!record.failed.length && record.status === "ready" && (
        <T color={c.muted}>
          {"Couldn’t load your " + record.failed.map((x) => ({ sports: "game", ufc: "UFC", esports: "esports" })[x]).join(" and ") + " picks just now."}
        </T>
      )}
      {empty && <T color={c.muted}>Pick a winner from any upcoming game in Scores. Each pick is graded after the final and adds to your record.</T>}
      {!!ahead.length && (
        <>
          <T bold size={18}>Coming up</T>
          <View>{ahead.map((x) => <PickRow key={x.key} pick={x} now={now} />)}</View>
        </>
      )}
      {!!graded.length && (
        <>
          <T bold size={18}>Results</T>
          <View>{graded.map((x) => <PickRow key={x.key} pick={x} now={now} />)}</View>
        </>
      )}
      {!!ungraded.length && (
        <>
          <T bold size={18}>Earlier picks on this phone</T>
          <T color={c.muted}>These were saved before picks were graded, so they don’t count toward your record.</T>
          <View>
            {ungraded.map(({ team, game }) => (
              <Item
                key={game.id}
                title={team}
                subtitle={game.teams.join(" at ") + " · " + new Date(game.time).toLocaleDateString()}
              />
            ))}
          </View>
        </>
      )}
      <Button primary label="Pick a game" onPress={() => jump("Scores")} />
    </>
  );
}

function CompetitionCard({ item, open, onPick }) {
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
      {item.kind === "picks" && item.status !== "locked" && <Button label="Pick these games" onPress={onPick} />}
    </View>
  );
}

const clock = (time) => new Date(time).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });

// The next games to pick, right here: the next competition starts from Play.
function NextPicks({ items }) {
  const c = useContext(Theme);
  const record = usePickRecord();
  const [saving, setSaving] = useState(null);
  const [notice, setNotice] = useState("");
  const now = Date.now();
  const upcoming = items
    .filter((i) => i.kind === "picks")
    .flatMap((i) => i.matches)
    .filter((m) => !m.live && !m.finished && m.startTime > now)
    .sort((a, b) => a.startTime - b.startTime)
    .slice(0, 10);
  if (!upcoming.length) return null;
  const mine = new Map(record.picks.map((x) => [x.key, x]));
  const choose = async (m, team) => {
    setSaving(m.matchKey + team);
    setNotice("");
    try {
      await record.choose({ league: m.league, game_id: m.gameId, teams: [m.teamA, m.teamB], time: m.startTime, state: "Scheduled" }, team);
    } catch (error) {
      setNotice(error.message);
    } finally {
      setSaving(null);
    }
  };
  return (
    <>
      <T bold size={22}>Pick the next games</T>
      <T color={c.muted}>Each pick locks at tip-off and is graded after the final.</T>
      {upcoming.map((m) => {
        const pick = mine.get(m.matchKey);
        const chosen = pick && teamForSide(pick);
        return (
          <View key={m.matchKey} style={{ gap: 6, paddingVertical: 10, borderTopWidth: 1, borderColor: c.line }}>
            <T size={14} bold color={c.muted}>{m.title} · {clock(m.startTime)}</T>
            <View style={wrap}>
              {[m.teamA, m.teamB].map((team) => (
                <Button key={team} label={saving === m.matchKey + team ? "Saving…" : team} selected={chosen === team}
                  onPress={() => !saving && choose(m, team)} />
              ))}
            </View>
          </View>
        );
      })}
      {!!notice && <T color={c.live}>{notice}</T>}
    </>
  );
}

export function Play({ p, jump, open, navigate, active, nbaPreviewEnabled = false }) {
  const c = useContext(Theme);
  const record = usePickRecord();
  const [picking, setPicking] = useState(false);
  useReloadWhenActive(active);
  useEffect(() => {
    if (active && record.items.length) logOnce("play-competitions", "competition_seen", "play");
    if (active && record.status === "ready") logOnce("play-record", "record_seen", "play");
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
          <CompetitionCard key={item.id} item={item} open={open} onPick={() => setPicking(true)} />
        ))}
      </View>
      {(picking || items.some((i) => i.kind === "picks" && i.status === "open")) && <NextPicks items={items} />}
      <YourRecord p={p} jump={jump} />
      <T bold size={22}>
        More ways to play
      </T>
      <View>
        {[
          ["UFC picks", "Pick winners on the next card", "/leagues/ufc?tab=predict"],
          ["UFC lineup", "Turn your picks into a DraftKings-style lineup", "/leagues/ufc?tab=lineup"],
          ["Bracket Challenge", "College football playoff bracket", "/brackets"],
          ["Predict", "Matchup predictions and models", "/predict"],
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
