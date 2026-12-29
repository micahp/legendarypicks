import React, { useContext, useEffect, useRef, useState } from "react";
import { View, Pressable, ScrollView } from "react-native";
import SportIcon from "./SportIcon";
import TeamLogo from "./TeamLogo";
import { Notice } from "./Boards";
import { useResource } from "./data";
import { Theme, T, Button, Dropdown, Icon, Item, Segments, horizontal } from "./ui";
import {
  LEAGUES,
  leagueById,
  leagueTabs,
  standingsColumns,
  standingsValue,
  standingsPath,
  standingsGroups,
  leadersPath,
  leaderStats,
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
  const c = useContext(Theme);
  const tabs = leagueTabs(id);
  const [tab, setTab] = useState(tabs[0]);
  const league = leagueById(id);
  return (
    <>
      {/* The web league page's heading: the sport icon beside the name (24px by a 30px title there). */}
      <View style={[horizontal, { gap: 10 }]}>
        <SportIcon sport={league?.sport} size={28} color={c.fg} />
        <T size={34} bold style={{ flexShrink: 1 }}>
          {league?.label}
        </T>
      </View>
      {tabs.length > 1 && <Segments options={tabs} value={tab} choose={setTab} />}
      {tab === "Standings" ? (
        <Standings id={id} open={open} />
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
    <Dropdown
      label="Season"
      options={labels}
      value={seasonLabel(id, data.season)}
      choose={(label) => choose(seasons[labels.indexOf(label)])}
    />
  );
}
function Row({ rank, name, detail, values, onPress, header, league, team }) {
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
      {team && <TeamLogo league={league} team={team} />}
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
function Standings({ id, open }) {
  const c = useContext(Theme);
  const [season, setSeason] = useState(null);
  const resource = useResource(standingsPath(id, season));
  const data = resource.data;
  const groups = standingsGroups(data);
  const columns = standingsColumns(id);
  return (
    <>
      {!!data?.season && <Seasons id={id} data={data} choose={setSeason} />}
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
              league={id}
              team={row}
              values={columns.map(([, key]) => standingsValue(row, key))}
              onPress={
                id === "pwhl" ? () => open({ type: "Roster", team: { id: row.team_id, name: row.name } }) : undefined
              }
            />
          ))}
        </View>
      ))}
    </>
  );
}
const openPlayer = (open, league, player) =>
  player.player_id
    ? () => open({ type: "Player", person: { id: player.player_id, name: player.name, league } })
    : undefined;
// The last list stays on screen while the next one loads.
function useLeaders(id, query) {
  const resource = useResource(leadersPath(id, query));
  const [shown, setShown] = useState(null);
  useEffect(() => {
    if (resource.data) setShown(resource.data);
  }, [resource.data]);
  return { resource, data: resource.data || shown };
}
function Leaders({ id, open }) {
  const [season, setSeason] = useState(null);
  const { resource, data } = useLeaders(id, { season, limit: 3 });
  const stats = leaderStats(data);
  if (!stats.length) return <Notice resource={resource} empty="No leaders available." />;
  return (
    <>
      <Seasons id={id} data={{ ...data, season: season || data.season }} choose={setSeason} />
      {resource.error && <Notice resource={resource} />}
      {stats.map((stat) => (
        <StatLeaders key={stat.key} id={id} season={season || data.season} stat={stat} open={open} />
      ))}
    </>
  );
}
function StatLeaders({ id, season, stat, open }) {
  const c = useContext(Theme);
  const resource = useResource(leadersPath(id, { season, stat: stat.key, limit: 3 }));
  const leaders = resource.data?.leaders || [];
  return (
    <View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={stat.label + ", see all"}
        onPress={() => open({ type: "Leaders", league: id, season, stat: stat.key })}
        style={[horizontal, { justifyContent: "space-between", minHeight: 48 }]}
      >
        <T size={20} bold style={{ flexShrink: 1 }}>
          {stat.label}
        </T>
        <View style={[horizontal, { gap: 4 }]}>
          <T size={15} bold color={c.action}>
            See all
          </T>
          <Icon name="right" size={16} />
        </View>
      </Pressable>
      {leaders.map((player, i) => (
        <Row
          key={player.player_id ?? player.name}
          rank={i + 1}
          name={player.name}
          detail={player.team}
          values={[formatValue(player[stat.key], stat.format)]}
          onPress={openPlayer(open, id, player)}
        />
      ))}
      {!leaders.length && <Notice resource={resource} empty="No leaders available." />}
    </View>
  );
}
const COLUMN = 64;
const CELL = { height: 56, justifyContent: "center" };
// Each heading asks the API for the top players in that stat. Sorting the rows on screen would only
// reorder the leaders of the stat before it.
export function LeadersTable({ league: id, season: firstSeason, stat: firstStat, open }) {
  const c = useContext(Theme);
  const [season, setSeason] = useState(firstSeason);
  const [sort, setSort] = useState(firstStat);
  const { resource, data } = useLeaders(id, { season, stat: sort, limit: 50 });
  const scroll = useRef(null);
  const placed = useRef(false);
  const stats = leaderStats(data);
  const line = { borderTopWidth: 1, borderColor: c.line };
  // Open with the chosen stat in view. Later sorts keep the reader's place.
  const place = () => {
    if (placed.current) return;
    placed.current = true;
    scroll.current?.scrollTo({ x: stats.findIndex((x) => x.key === sort) * COLUMN, animated: false });
  };
  return (
    <>
      <T size={34} bold>
        {leagueById(id).label} leaders
      </T>
      {data && <Seasons id={id} data={{ ...data, season }} choose={setSeason} />}
      {(resource.error || !data?.leaders?.length) && <Notice resource={resource} empty="No leaders available." />}
      {!!data?.leaders?.length && (
        <View style={{ flexDirection: "row", opacity: resource.data ? 1 : 0.5 }}>
          <View style={{ width: 156, borderRightWidth: 1, borderColor: c.line }}>
            <View style={CELL}>
              <T size={13} color={c.muted}>
                Player
              </T>
            </View>
            {data.leaders.map((player, i) => (
              <Pressable
                key={player.player_id ?? player.name}
                accessibilityRole="button"
                disabled={!player.player_id}
                onPress={openPlayer(open, id, player)}
                style={[CELL, line, { paddingRight: 8 }]}
              >
                <T size={14} bold numberOfLines={1} maxFontSizeMultiplier={1.3}>
                  {player.name}
                </T>
                <T size={12} color={c.muted} numberOfLines={1} maxFontSizeMultiplier={1.3}>
                  {[i + 1, player.team, player.games && player.games + " GP"].filter(Boolean).join(" · ")}
                </T>
              </Pressable>
            ))}
          </View>
          <ScrollView ref={scroll} horizontal showsHorizontalScrollIndicator={false} onContentSizeChange={place}>
            {stats.map((stat) => {
              const on = stat.key === sort;
              return (
                <View key={stat.key} style={{ width: COLUMN }}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={"Sort by " + stat.label}
                    accessibilityState={{ selected: on }}
                    onPress={() => setSort(stat.key)}
                    style={[CELL, { alignItems: "flex-end" }]}
                  >
                    <T
                      size={12}
                      bold
                      maxFontSizeMultiplier={1.2}
                      color={on ? c.action : c.muted}
                      style={{ textAlign: "right" }}
                    >
                      {stat.short}
                    </T>
                    {on && <Icon name="down" size={12} />}
                  </Pressable>
                  {data.leaders.map((player) => (
                    <View key={player.player_id ?? player.name} style={[CELL, line]}>
                      <T
                        size={14}
                        bold={on}
                        numberOfLines={1}
                        maxFontSizeMultiplier={1.3}
                        style={{ textAlign: "right", fontVariant: ["tabular-nums"] }}
                      >
                        {formatValue(player[stat.key], stat.format)}
                      </T>
                    </View>
                  ))}
                </View>
              );
            })}
          </ScrollView>
        </View>
      )}
    </>
  );
}
export function Roster({ team }) {
  const resource = useResource("pwhl/teams/" + encodeURIComponent(team.id) + "/roster");
  const players = resource.data || [];
  return (
    <>
      <View style={[horizontal, { gap: 10 }]}>
        <TeamLogo league="pwhl" team={team} size={44} />
        <T size={34} bold style={{ flexShrink: 1 }}>{team.name}</T>
      </View>
      {players.length ? (
        <View>
          <Row header name="Player" values={["Position"]} />
          {players.map((player) => (
            <Row key={player.id} rank={player.number} name={player.name} values={[player.position]} />
          ))}
        </View>
      ) : (
        <Notice resource={resource} empty="No roster available." />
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
