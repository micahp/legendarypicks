import React from "react";
import { View } from "react-native";
import { T, Button, Item } from "./ui";
import { useResource } from "./data";
import { contenders, esportsRows } from "./discoveryFeeds.cjs";

export function CompetitionTeam({ team, follow, open }) {
  const esports = team.league === "esports";
  const resource = useResource(esports ? "esports/upcoming" : "ligamx/standings");
  const data = resource.data;
  const club = data?.teams?.find(t => t.name === team.name);
  const matches = (data?.matches || []).filter(m =>
    esportsRows({ matches: [m] }).some(r => r.entity.id === team.id));
  return (
    <View style={{ gap: 14 }}>
      <T bold size={27}>{team.name}</T>
      <T>{esports ? team.detail || "Esports" : "Liga MX"}</T>
      {follow(team, team.name)}
      {resource.error ? <Button label="Reload team" onPress={resource.retry} /> : !data ? <T>Loading…</T> :
        esports ? matches.length ? matches.slice(0, 5).map(m =>
          <Item key={m.matchKey || m.psId} title={m.teamA + " vs " + m.teamB}
            subtitle={m.title + " · " + new Date(m.startTime).toLocaleString()} />)
          : <T>No upcoming matches listed.</T>
        : club ? <T>{data.season_label} · {club.wins} wins · {club.losses} losses</T>
          : <T>Club standings unavailable.</T>}
      <Button label={esports ? "Esports schedule" : "Scores"} onPress={() => open({ type: esports ? "Esports" : "Scores" })} />
    </View>
  );
}

// Ranking-only athletes can have no generic game logs. Keep normal player history
// and prop research available alongside these independent, ID-checked records.
function FighterRanking({ name }) {
  const { data, error } = useResource("ufc/rankings");
  const fighter = contenders(data).find(f => f.fighter === name);
  return <T>{fighter?.detail || (data || error ? "No recent fight results available." : "Loading…")}</T>;
}

export function RankedResults({ person, open }) {
  const ufc = person.league === "ufc";
  const resource = useResource(ufc ? "ufc/fighter/" + person.id + "/form"
    : "tennis/rankings?tour=" + person.league + "&limit=150");
  const tour = resource.data?.tours?.find(t => t.tour === person.league);
  const rank = tour?.rankings.find(a => String(a.player_id) === String(person.id));
  const fights = String(resource.data?.player_id) === String(person.id) ? resource.data.fights : [];
  return (
    <View style={{ gap: 8 }}>
      {resource.error ? <Button label="Reload results" onPress={resource.retry} /> : !resource.data ? <T>Loading…</T> :
        ufc ? fights?.length ? fights.map(f =>
          <Item key={f.fight_id} title={f.result + " · " + f.opponent} subtitle={f.method + " · " + f.date} />)
          : <FighterRanking name={person.name} />
        : rank ? <T>World No. {rank.rank} · {rank.points} points · {tour.captured_at.slice(0, 10)}</T>
          : <T>Outside the available rankings.</T>}
      <Button label={ufc ? "UFC rankings" : "Tennis rankings"} onPress={() => open({ type: "League", league: ufc ? "ufc" : "tennis" })} />
    </View>
  );
}
