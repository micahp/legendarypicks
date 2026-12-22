import React, { useContext, useMemo, useState, useEffect } from "react";
import { View, Pressable, Linking, Alert } from "react-native";
import {
  T,
  Button,
  Icon,
  Item,
  Theme,
  Segments,
  horizontal,
  wrap,
  Search,
} from "./ui";
import { scoreboard, headlines, athletes, region } from "./coverage.cjs";
import { sports, colleges, fold } from "./directory.cjs";
import { useResource, useScores } from "./data";
import { classifyUrl } from "./navigation.cjs";
import { stories } from "./pilot.cjs";
import { getJson } from "./apiClient.cjs";
import { conversations } from "./homeData.cjs";
import { gameStories, gameStoryLabel, feedKey, homeFeed } from "./gameStoryFeed.cjs";

const localLeagues = ["nfl", "nba", "ncaaf", "nhl", "mlb", "mls"];
const time = (d) =>
  d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
export function Notice({ resource, empty }) {
  const c = useContext(Theme);
  return resource.error ? (
    <Button label="Couldn’t load · Retry" onPress={resource.retry} />
  ) : (
    <T color={c.muted}>{resource.data ? empty : "Loading…"}</T>
  );
}
function Score({ game, open }) {
  const c = useContext(Theme);
  const live = game.state === "Live";
  const status =
    game.state === "Scheduled" && !game.dayOnly
      ? time(new Date(game.time))
      : live && game.detail
        ? "Live · " + game.detail
        : game.state;
  return (
    <Pressable
      onPress={() => open({ type: "Game", game })}
      accessibilityRole="button"
      accessibilityLabel={[game.subtitle, game.title, status].filter(Boolean).join(", ")}
      style={[
        horizontal,
        { borderTopWidth: 1, borderColor: c.line, paddingVertical: 10 },
      ]}
    >
      <View style={{ flex: 1, gap: 4 }}>
        <T size={12} bold color={live ? c.live : c.muted}>
          {game.league.toUpperCase()} · {status}
        </T>
        {!!game.subtitle && <T bold size={14}>{game.subtitle}</T>}
        {game.teams.map((t, i) => (
          <View key={i} style={horizontal}>
            <T style={{ flex: 1 }} bold size={17}>
              {t}
            </T>
            {game.scores && (
              <T bold size={18} style={{ fontVariant: ["tabular-nums"] }}>
                {game.scores[i]}
              </T>
            )}
          </View>
        ))}
      </View>
      <Icon name="right" size={16} color={c.muted} />
    </Pressable>
  );
}
function Games({ board, p, area, open, limit = Infinity }) {
  const c = useContext(Theme);
  if (!board.rows) return <T color={c.muted}>Loading scores…</T>;
  const rows = scoreboard(board.rows, p, area);
  const failed = board.failed.filter((l) =>
    area?.school ? l === "ncaaf" : !area || localLeagues.includes(l),
  );
  return (
    <>
      {rows.slice(0, limit).map((g) => (
        <Score key={g.id} game={g} open={open} />
      ))}
      {!rows.length && (
        <T color={c.muted}>
          {area && !area.teams.length
            ? "No team scores connected here yet."
            : failed.length
              ? "No matches in the scores that loaded."
              : "No matching games on this date."}
        </T>
      )}
      {!!failed.length && (
        <Button
          plain
          label={failed.join(", ").toUpperCase() + " unavailable · Retry"}
          onPress={board.refresh}
        />
      )}
      <T size={12} color={c.muted}>
        LP Scores · Checked {time(board.at)}
      </T>
    </>
  );
}
export function Players({
  rows,
  open,
  limit = 3,
  empty = "No connected players yet.",
}) {
  const c = useContext(Theme);
  if (!rows.length) return <T color={c.muted}>{empty}</T>;
  return (
    <>
      {rows.slice(0, limit).map((a) => (
        <Item
          key={a.id}
          title={a.name}
          subtitle={a.league.toUpperCase() + " · " + a.team}
          leading={
            <View
              style={{
                width: 42,
                height: 42,
                borderRadius: 21,
                alignItems: "center",
                justifyContent: "center",
                backgroundColor: c.tint,
              }}
            >
              <T color={c.action} bold size={14}>
                {a.name
                  .split(" ")
                  .slice(0, 2)
                  .map((x) => x[0])
                  .join("")}
              </T>
            </View>
          }
          onPress={() => open({ type: "Player", person: a })}
        />
      ))}
      <T color={c.muted} size={12}>
        NFL & NBA · Rosters as of Dec 13, 2026
      </T>
    </>
  );
}
function News({ area, open }) {
  const c = useContext(Theme);
  const resource = useResource("news", (data) => headlines(data, area));
  const archive = stories.filter(
    (s) =>
      area.teams.includes(s.team) ||
      (area.school?.schoolId === "0" && s.id === "hills"),
  );
  return (
    <>
      {resource.data?.length ? (
        resource.data.slice(0, 3).map((article) => (
          <Item
            key={article.url}
            title={article.headline}
            subtitle={
              article.source +
              " · " +
              new Date(article.published).toLocaleDateString() +
              " ↗"
            }
            onPress={() => {
              if (classifyUrl(article.url) === "block")
                return Alert.alert("Link unavailable");
              Linking.openURL(article.url).catch(() =>
                Alert.alert("Link unavailable"),
              );
            }}
          />
        ))
      ) : (
        <Notice
          resource={resource}
          empty="No matching headlines in the latest feed."
        />
      )}
      {!!archive.length && (
        <T size={13} bold color={c.muted}>
          FROM THE ARCHIVE
        </T>
      )}
      {archive.slice(0, 2).map((story) => (
        <Item
          key={story.id}
          title={story.title}
          subtitle={story.name + " · " + story.date}
          onPress={() => open({ type: "Story", story })}
        />
      ))}
    </>
  );
}
function Section({ p, area, board, open }) {
  const c = useContext(Theme),
    isSchool = !!area.school;
  const options = isSchool
    ? ["In the pros", "Scores", "News"]
    : ["Scoreboard", "Players", "News"];
  const [selected, choose] = useState(options[0]);
  const scores = ["Scoreboard", "Scores"].includes(selected);
  return (
    <View style={{ gap: 10, paddingVertical: 6 }}>
      <View style={horizontal}>
        <View
          style={{ backgroundColor: c.tint, padding: 10, borderRadius: 13 }}
        >
          <Icon name={isSchool ? "school" : "pin"} />
        </View>
        <View style={{ flex: 1, gap: 3 }}>
          <T bold size={26}>
            {area.title}
          </T>
          {isSchool && area.school.name !== area.title ? (
            <T size={14} color={c.muted}>
              {area.school.name}
            </T>
          ) : (
            !isSchool &&
            !!p.hometown && (
              <T size={14} color={c.muted}>
                {p.hometown + ", " + p.homeState}
              </T>
            )
          )}
        </View>
      </View>
      <Segments options={options} value={selected} choose={choose} />
      {selected === "News" ? (
        <News area={area} open={open} />
      ) : scores ? (
        <>
          <Games {...{ p, board, area, open }} limit={3} />
          {!!area.teams.length && (
            <Button
              plain
              label={"View " + area.title.replace(/^Your /, "") + " scoreboard"}
              onPress={() => open({ type: "Scoreboard", area })}
            />
          )}
        </>
      ) : (
        <>
          <Players rows={area.people} open={open} />
          {area.people.length > 3 && (
            <Button
              plain
              label={
                isSchool
                  ? "Explore " +
                    area.title.replace(/^Your /, "") +
                    " in the pros"
                  : "All " + area.title + " players"
              }
              onPress={() => open({ type: "Players", area })}
            />
          )}
        </>
      )}
    </View>
  );
}
function EditorialFeed({open, active}) {
  const c = useContext(Theme);
  const [data, setData] = useState({});
  const [failed, setFailed] = useState([]);
  const [busy, setBusy] = useState(true);
  const [revision, setRevision] = useState(0);
  const [clock, setClock] = useState(Date.now());
  useEffect(()=>{
    if (!active) return;
    const controller = new AbortController();
    const refresh=()=>{
      setClock(Date.now());
      setBusy(true);
      Promise.allSettled(['/news','/news/game-stories?limit=5'].map(path=>getJson(path,{signal:controller.signal})))
        .then(results=>{
          if (controller.signal.aborted) return;
          const [news, games] = results;
          setData({news:news.value, games:games.value});
          setFailed(results.flatMap((r,i)=>r.status==='rejected' || (i===1 && !Array.isArray(r.value?.stories)) ? [i] : []));
          setBusy(false);
        });
    };
    refresh();
    const timer=setInterval(()=>setClock(Date.now()),30000);
    return ()=>{ controller.abort(); clearInterval(timer); };
  },[active,revision]);
  const items=homeFeed(conversations(data.news),gameStories(data.games,clock));
  return <View style={{gap:10}}>
    <View style={[horizontal,{justifyContent:'space-between'}]}>
      <T size={23} bold>News & analysis</T>
      <Button label="All news" plain onPress={()=>open({type:"News"})}/>
    </View>
    {!!failed.length && <Button plain label="Some news unavailable · Retry" onPress={()=>setRevision(x=>x+1)} />}
    {!items.length && <T color={c.muted}>{busy?"Loading news…":failed.length?"No news loaded.":"No recent stories."}</T>}
    {items.map(story=><Item key={feedKey(story)} title={story.title}
      subtitle={[story.league?.toUpperCase(),story.kind?gameStoryLabel(story):"Legendary Picks",story.excerpt||story.paragraph||story.narrative].filter(Boolean).join(" · ")}
      onPress={()=>open({type:story.kind?"Game article":"News article",story})}/>)}
  </View>;
}
export function Home({ p, open, edit, jump, discovery, active }) {
  const c = useContext(Theme);
  const chosen = p.inputs.filter((a) => a.kind === "school");
  const [schoolId, choose] = useState(null);
  const school = chosen.find((a) => a.id === schoolId) || chosen[0];
  const stateArea = useMemo(() => (p.homeState ? region(p) : null), [p]);
  const schoolArea = useMemo(
    () => (school ? region(p, school) : null),
    [p, school],
  );
  const extras = p.sports
    .flatMap((s) => sports[s] || [])
    .filter((l) => !localLeagues.includes(l));
  const board = useScores(
    [
      ...new Set([
        ...(stateArea
          ? localLeagues
          : school
            ? ["ncaaf"]
            : p.sports.length
              ? p.sports.flatMap((s) => sports[s])
              : localLeagues),
        ...extras,
      ]),
    ],
    0,
    active,
  );
  const day = board.day;
  const national = board.rows?.filter((g) => extras.includes(g.league));
  const followed = athletes.filter((a) => p.follows.includes(a.follow));
  return (
    <>
      <View style={{ gap: 3 }}>
        <T bold color={c.muted}>
          {day.toLocaleDateString(undefined, {
            weekday: "long",
            month: "long",
            day: "numeric",
          })}
        </T>
        <View style={wrap}>
          <T size={36} bold style={{ flexGrow: 1 }}>
            Your {day.toLocaleDateString(undefined, { weekday: "long" })}
          </T>
          <Button
            label="Personalize"
            plain
            icon="edit"
            onPress={() => edit("Places")}
          />
        </View>
      </View>
      {stateArea && <Section {...{ p, board, open }} area={stateArea} />}
      {chosen.length > 1 && (
        <View style={wrap}>
          {chosen.map((a) => (
            <Button
              key={a.id}
              label={colleges[a.schoolId]?.[0] || a.name}
              selected={school === a}
              onPress={() => choose(a.id)}
            />
          ))}
        </View>
      )}
      {schoolArea && (
        <Section key={school.id} {...{ p, board, open }} area={schoolArea} />
      )}
      {!stateArea && !schoolArea ? (
        <View style={{ gap: 10 }}>
          <T bold size={24}>
            Today’s games
          </T>
          <Games {...{ p, open, board }} limit={3} />
          <Button
            label="Choose your home state"
            onPress={() => edit("Places")}
          />
        </View>
      ) : (
        !!extras.length && (
          <View style={{ gap: 10 }}>
            <T bold size={23}>
              Also following
            </T>
            <Games
              {...{ p, open }}
              board={{
                ...board,
                rows: national,
                failed: board.failed?.filter((l) => extras.includes(l)),
              }}
              limit={3}
            />
          </View>
        )
      )}
      {!!followed.length && (
        <View>
          <T bold size={23}>
            Your players
          </T>
          <Players rows={followed} open={open} />
          <Button
            plain
            label="Manage following"
            onPress={() => jump("Profile")}
          />
        </View>
      )}
      {discovery}
      <EditorialFeed {...{open, active}} />
      <View>
        <T size={23} bold style={{ marginBottom: 12 }}>
          Your activity
        </T>
        <Item title="My picks" onPress={() => jump("Play")} />
        <Item title="Prop history" onPress={() => jump("Props")} />
        <Item
          title="College Football Playoff"
          onPress={() => open({ type: "College playoff" })}
        />
      </View>
    </>
  );
}
export function Scoreboard({ area, p, open, active }) {
  const [offset, change] = useState(0),
    [league, choose] = useState("All");
  const leagues = area?.school
    ? ["ncaaf"]
    : area
      ? localLeagues
      : league === "All"
        ? Object.values(sports).flat()
        : sports[league];
  const board = useScores(leagues, offset, active);
  return (
    <>
      <T size={31} bold>
        {area ? area.title.replace(/^Your /, "") + " scoreboard" : "Scores"}
      </T>
      {!area && (
        <Segments
          options={["All", ...Object.keys(sports)]}
          value={league}
          choose={choose}
        />
      )}
      <Segments
        options={["Yesterday", "Today", "Tomorrow"]}
        value={["Yesterday", "Today", "Tomorrow"][offset + 1]}
        choose={(v) =>
          change(["Yesterday", "Today", "Tomorrow"].indexOf(v) - 1)
        }
      />
      <T bold>
        {board.day.toLocaleDateString(undefined, {
          weekday: "long",
          month: "long",
          day: "numeric",
        })}
      </T>
      <Games {...{ area, board, p, open }} />
      <Button label="Refresh scores" onPress={board.refresh} />
    </>
  );
}
export function AllPlayers({ area, open }) {
  const [q, set] = useState(""),
    [max, more] = useState(20);
  const rows = area.people.filter((a) =>
    fold(a.name + " " + a.team).includes(fold(q)),
  );
  return (
    <>
      <T size={30} bold>
        {area.title}
      </T>
      <Search
        value={q}
        onChangeText={set}
        placeholder="Search by player or team"
      />
      <Players
        rows={rows}
        open={open}
        limit={max}
        empty="No matching players."
      />
      {rows.length > max && (
        <Button label="Show more" onPress={() => more(max + 20)} />
      )}
    </>
  );
}
