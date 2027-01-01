import React, { useContext } from "react";
import { StyleSheet, View } from "react-native";
import { Image } from "expo-image";
import Svg, { Defs, LinearGradient, Path, Rect, Stop } from "react-native-svg";
import { T, Theme } from "./ui";
import TeamLogo from "./TeamLogo";
import SportIcon from "./SportIcon";
import { choiceById } from "./discovery.cjs";
import { markFor } from "./discoveryPresentation.cjs";

// Editorial photography never feeds team marks. See assets/discovery/SOURCES.md.
const covers = {
  reyes: require("./assets/discovery/dynamo.jpg"),
  hills: require("./assets/discovery/texas.jpg"),
  gideon: require("./assets/discovery/texas.jpg"),
  allen: require("./assets/discovery/allen-story.jpg"),
};
const portraits = {
  "athlete:nba:29436": require("./assets/discovery/allen.jpg"),
  "athlete:nba:29346": require("./assets/discovery/wembanyama.jpg"),
  "athlete:pwhl:329": require("./assets/discovery/janecke.jpg"),
};
const emblem = "M232.66,346.27h-33.32c-2.35,0-4.25,1.9-4.25,4.25v11.57c0,2.35,1.9,4.25,4.25,4.25h33.32c2.35,0,4.25-1.9,4.25-4.25v-11.57c0-2.35-1.9-4.25-4.25-4.25ZM137.24,319.21c3.09,0,5.94-1.7,7.4-4.43,6.5-12.08,23.69-44.05,23.69-44.05l-76.47-142.16c-3.39-6.31-9.98-10.24-17.14-10.24H13.92l108.06,200.88h15.27ZM340.13,128.57l-76.47,142.16,23.7,44.06c1.46,2.72,4.31,4.42,7.4,4.42h15.26l108.06-200.88h-60.81c-7.16,0-13.75,3.93-17.14,10.24ZM265.99,126.78l-41.7,77.52,12.95,24.08,59.19-110.04h-16.31c-5.91,0-11.34,3.25-14.14,8.45ZM194.75,259.22l-36.52,67.9c-2.44,4.54-7.18,7.37-12.34,7.37h-70.64l17.13,31.85h53.34c10.66,0,20.45-5.85,25.5-15.24l36.48-67.81-12.95-24.07ZM273.77,327.12l-107.77-200.34c-2.8-5.2-8.23-8.45-14.14-8.45h-16.31l125.21,232.78c5.05,9.38,14.84,15.24,25.5,15.24h53.34l17.13-31.85h-70.63c-5.16,0-9.9-2.83-12.34-7.37Z";

export function DiscoveryMark({ entity, size = 50, hideTeam = false }) {
  const c = useContext(Theme);
  const mark = markFor(entity);
  const [failed, setFailed] = React.useState(null);
  if (mark === "team") return <TeamLogo league={entity.league} team={entity} size={size} />;
  if (mark === "pwhl") return (
    <Svg width={size} height={size} viewBox="-26 95 484 295" accessible={false}>
      <Path d={emblem} fill={c.dark ? "#fff" : "#502891"} />
    </Svg>
  );
  const circle = { width: size, height: size, borderRadius: size / 2, backgroundColor: c.surface };
  if (portraits[mark]) return <Image accessible={false} source={portraits[mark]} contentFit="cover" style={circle} />;
  if (entity.portrait && entity.portrait !== failed) return <Image accessible={false} source={{ uri: entity.portrait }}
    recyclingKey={entity.portrait} onError={() => setFailed(entity.portrait)} contentFit="cover" style={circle} />;
  const initials = entity.name.split(/\s+/).filter(Boolean).slice(0, 2).map(word => word[0]).join("");
  return (
    <View accessible={false} style={[circle, { justifyContent: "center", alignItems: "center" }]}>
      {mark === "sport" ? <SportIcon sport={choiceById[entity.league]?.sport} size={26} color={c.action} /> : (
        <>
          <T bold size={16}>{initials}</T>
          {!hideTeam && !!entity.team && <View style={{ position: "absolute", right: -2, bottom: -2 }}>
            <TeamLogo league={entity.league} team={{ name: entity.team }} size={21} />
          </View>}
        </>
      )}
    </View>
  );
}

export function StoryCover({ intro }) {
  const title = intro.id === "reyes" ? "From Alief to the Dynamo" : intro.title;
  return (
    <View style={{ minHeight: 204, borderRadius: 18, overflow: "hidden", justifyContent: "flex-end", backgroundColor: "#141416", padding: 16, gap: 5 }}>
      <Image source={covers[intro.id]} accessible={false} contentFit="cover" style={StyleSheet.absoluteFill} />
      <Svg style={StyleSheet.absoluteFill} pointerEvents="none">
        <Defs><LinearGradient id="discoveryShade" x1="0" y1="0" x2="0" y2="1">
          <Stop offset="0" stopColor="#000" stopOpacity={0.05} />
          <Stop offset="0.60" stopColor="#000" stopOpacity={0.55} />
          <Stop offset="1" stopColor="#000" stopOpacity={0.94} />
        </LinearGradient></Defs>
        <Rect width="100%" height="100%" fill="url(#discoveryShade)" />
      </Svg>
      <T bold size={11} color="#fff" style={{ letterSpacing: 1 }}>{intro.kicker?.join(" · ").toUpperCase()}</T>
      <T bold size={26} color="#fff" accessibilityRole="header">{title}</T>
    </View>
  );
}
