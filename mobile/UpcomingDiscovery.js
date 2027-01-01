import React, { useEffect, useState } from "react";
import { T, Theme } from "./ui";
import { getJson } from "./apiClient.cjs";

// Fixtures have provider IDs, not LP player IDs. Show them as context only.
export default function UpcomingDiscovery({ league }) {
  const c = React.useContext(Theme);
  const [event, set] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    const get = path => getJson(path, { signal: controller.signal, maxAgeMs: 300000 });
    async function load() {
      if (league === "ufc") {
        const card = await get("/ufc/upcoming");
        return card.fights?.filter(f => f.state === "pre" && Date.parse(f.date) > Date.now())
          .sort((a, b) => Date.parse(a.date) - Date.parse(b.date))[0];
      }
      // Scores partitions games by UTC day. Only look ahead if today's slate is over.
      for (const offset of [0, 1]) {
        const date = new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
        const replies = await Promise.allSettled(["atp", "wta"].map(t => get("/" + t + "/games?date=" + date)));
        const next = replies.flatMap(r => Array.isArray(r.value) ? r.value : [])
          .filter(g => g.state === "pre" && Date.parse(g.date) > Date.now() && g.home?.name && g.away?.name)
          .sort((a, b) => Date.parse(a.date) - Date.parse(b.date))[0];
        if (next) return next;
        if (controller.signal.aborted) break;
      }
    }
    load().then(next => { if (!controller.signal.aborted) set(next); })
      .catch(() => { if (!controller.signal.aborted) set(null); });
    return () => controller.abort();
  }, [league]);
  if (!event?.event) return null;
  const label = league === "ufc" ? event.event : event.home.name + " vs " + event.away.name;
  return <T color={c.muted} size={14} style={{ marginBottom: 8 }}>
    {new Date(event.date).toLocaleDateString(undefined, { month: "short", day: "numeric" }) + " · " + label}
  </T>;
}
