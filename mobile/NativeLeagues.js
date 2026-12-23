import React, { useContext, useEffect, useState } from "react";
import { View, Pressable } from "react-native";
import SportIcon from "./SportIcon";
import { Notice } from "./Boards";
import { useResource } from "./data";
import { Theme, T, Button, Item, Segments, horizontal, wrap } from "./ui";
import {
  LEAGUES,
  leagueById,
  leagueTabs,
  standingsColumns,
  standingsValue,
  standingsPath,
  standingsGroups,
  leadersPath,
  formatValue,
  seasonLabel,
} from "./leagues.cjs";

export function Leagues({ navigate }) {
  const c = useContext(Theme);
  return (
    <>
      <T size={34} bold>
        Leagues
      </T>
      <View>
        {LEAGUES.map((league) => (
          <Item
            key={league.id}
            title={league.label}
            subtitle={league.description}
            leading={<SportIcon sport={league.sport} size={24} color={c.fg} />}
            onPress={() => navigate(league.path || "/leagues/" + league.id)}
          />
        ))}
      </View>
    </>
  );
}
export function League({ id, open, navigate }) {
  const tabs = leagueTabs(id);
  const [tab, setTab] = useState(tabs[0]);
  return (
    <>
      <T size={34} bold>
        {leagueById(id).label}
      </T>
      {tabs.length > 1 && <Segments options={tabs} value={tab} choose={setTab} />}
      {tab === "Standings" ? (
        <Standings id={id} />
      ) : tab === "Leaders" ? (
        <Leaders id={id} open={open} />
      ) : id === "tennis" ? (
        <TennisRankings key={tab} tour={tab.toLowerCase()} open={open} />
      ) : (
        <UfcRankings navigate={navigate} />
      )}
    </>
  );
}
function Seasons({ id, data, choose }) {
  const c = useContext(Theme);
  const seasons = data.available_seasons || [];
  if (seasons.length < 2)
    return <T color={c.muted}>{seasonLabel(id, data.season)} season</T>;
  const labels = seasons.map((season) => seasonLabel(id, season));
  return (
    <Segments
      options={labels}
      value={seasonLabel(id, data.season)}
      choose={(label) => choose(seasons[labels.indexOf(label)])}
    />
  );
}
function Row({ rank, name, detail, values, onPress, header }) {
  const c = useContext(Theme);
  const Container = onPress ? Pressable : View;
  const color = header ? c.muted : c.fg;
  return (
    <Container
      onPress={onPress}
      accessibilityRole={onPress ? "button" : undefined}
      style={[
        horizontal,
        { gap: 6, borderTopWidth: header ? 0 : 1, borderColor: c.line, minHeight: header ? 32 : 48, paddingVertical: 6 },
      ]}
    >
      <T size={14} color={c.muted} style={{ width: 26 }}>
        {rank}
      </T>
      <View style={{ flex: 1 }}>
        <T size={header ? 13 : 15} bold={!header} color={color}>
          {name}
        </T>
        {!!detail && (
          <T size={13} color={c.muted}>
            {detail}
          </T>
        )}
      </View>
      {values.map((value, i) => (
        <T
          key={i}
          size={header ? 13 : 15}
          bold={!header && i === values.length - 1}
          color={color}
          style={{ minWidth: 34, textAlign: "right", fontVariant: ["tabular-nums"] }}
        >
          {value}
        </T>
      ))}
    </Container>
  );
}
function Standings({ id }) {
  const c = useContext(Theme);
  const [season, setSeason] = useState(null);
  const resource = useResource(standingsPath(id, season));
  const data = resource.data;
  const groups = standingsGroups(data);
  const columns = standingsColumns(id);
  return (
    <>
      {data && <Seasons id={id} data={data} choose={setSeason} />}
      {!!data?.standings_date && (
        <T color={c.muted}>
          As of {new Date(data.standings_date + "T12:00:00").toLocaleDateString()}
        </T>
      )}
      {!groups.length && <Notice resource={resource} empty="No standings available." />}
      {groups.map(({ group, rows }) => (
        <View key={group}>
          {!!group && (
            <T size={20} bold>
              {group}
            </T>
          )}
          <Row header name="Team" values={columns.map(([label]) => label)} />
          {rows.map((row) => (
            <Row
              key={row.abbrev || row.name}
              rank={row.rank}
              name={row.name || row.abbrev}
              values={columns.map(([, key]) => standingsValue(row, key))}
            />
          ))}
        </View>
      ))}
    </>
  );
}
function Leaders({ id, open }) {
  const [query, setQuery] = useState({});
  const [shown, setShown] = useState(null);
  const resource = useResource(leadersPath(id, query));
  // The choices stay on screen while the next list loads.
  useEffect(() => {
    if (resource.data) setShown(resource.data);
  }, [resource.data]);
  const data = resource.data;
  const categories = shown?.categories || [];
  const categoryKey = query.category || shown?.category;
  const category = categories.find((x) => x.key === categoryKey);
  const stat = query.stat || (data || shown)?.stat;
  const column = category?.stats.find((x) => x.key === stat);
  return (
    <>
      {shown && (
        <Seasons
          id={id}
          data={{ ...shown, season: query.season || shown.season }}
          choose={(season) => setQuery({ season })}
        />
      )}
      {categories.length > 1 && (
        <Segments
          options={categories.map((x) => x.label)}
          value={category?.label}
          choose={(label) => {
            const next = categories.find((x) => x.label === label);
            setQuery({ season: query.season, category: next.key, stat: next.stats[0].key });
          }}
        />
      )}
      {category?.stats.length > 1 && (
        <View style={wrap}>
          {category.stats.map((x) => (
            <Button
              key={x.key}
              label={x.label}
              selected={x.key === stat}
              onPress={() => setQuery({ season: query.season, category: category.key, stat: x.key })}
            />
          ))}
        </View>
      )}
      {!data?.leaders?.length ? (
        <Notice resource={resource} empty="No leaders available." />
      ) : (
        <View>
          <Row header name="Player" values={[column?.label || ""]} />
          {data.leaders.map((player, i) => (
            <Row
              key={player.player_id ?? player.name}
              rank={i + 1}
              name={player.name}
              detail={[player.team, player.games && player.games + " games"].filter(Boolean).join(" · ")}
              values={[formatValue(player[stat], column?.format)]}
              onPress={
                player.player_id
                  ? () => open({ type: "Player", person: { id: player.player_id, name: player.name, league: id } })
                  : undefined
              }
            />
          ))}
        </View>
      )}
    </>
  );
}
function TennisRankings({ tour, open }) {
  const c = useContext(Theme);
  const resource = useResource("tennis/rankings?tour=" + tour + "&limit=50");
  const ranking = resource.data?.tours?.find((x) => x.tour === tour);
  if (!ranking?.rankings?.length)
    return <Notice resource={resource} empty="No rankings available." />;
  return (
    <>
      <T color={c.muted}>As of {new Date(ranking.captured_at).toLocaleDateString()}</T>
      <View>
        <Row header name="Player" values={["Points"]} />
        {ranking.rankings.map((player) => (
          <Row
            key={player.rank + player.player_name}
            rank={player.rank}
            name={player.player_name}
            values={[player.points ?? "–"]}
            onPress={
              player.player_id
                ? () => open({ type: "Player", person: { id: player.player_id, name: player.player_name, league: tour } })
                : undefined
            }
          />
        ))}
      </View>
    </>
  );
}
function UfcRankings({ navigate }) {
  const resource = useResource("ufc/rankings");
  const divisions = resource.data?.divisions || [];
  return (
    <>
      <Button label="UFC picks and lineups" onPress={() => navigate("/leagues/ufc?tab=predict")} />
      {!divisions.length && <Notice resource={resource} empty="No rankings available." />}
      {divisions.map(({ division, champion, ranked }) => (
        <View key={division}>
          <T size={20} bold>
            {division}
          </T>
          {!!champion && <Row rank="C" name={champion} detail="Champion" values={[]} />}
          {(ranked || []).map((x) => (
            <Row key={x.rank + x.fighter} rank={x.rank} name={x.fighter} values={[]} />
          ))}
        </View>
      ))}
    </>
  );
}
