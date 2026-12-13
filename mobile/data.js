import { useEffect, useState } from "react";
import { AppState } from "react-native";
import { HOME } from "./navigation.cjs";
import { games } from "./pilot.cjs";

export function dateKey(day) {
  return [
    day.getFullYear(),
    String(day.getMonth() + 1).padStart(2, "0"),
    String(day.getDate()).padStart(2, "0"),
  ].join("-");
}
export function useResource(path, transform = (x) => x) {
  const [result, set] = useState(null),
    [attempt, retry] = useState(0);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let active = true;
    const timeout = setTimeout(() => controller.abort(), 15000);
    fetch(HOME + "api/" + path, { signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(transform)
      .then((data) => {
        if (active) set({ path, attempt, data });
      })
      .catch(() => {
        if (active) set({ path, attempt, error: true });
      })
      .finally(() => clearTimeout(timeout));
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [path, attempt]);
  return {
    ...(result?.path === path && result?.attempt === attempt ? result : {}),
    retry: () => retry((x) => x + 1),
  };
}
export function useScores(leagues, offset = 0, visible = true) {
  const [day, setDay] = useState(() => new Date()),
    [revision, update] = useState(0);
  const current = new Date(day);
  current.setDate(current.getDate() + offset);
  const date = dateKey(current),
    key = leagues.join(",");
  const [data, set] = useState({});
  useEffect(() => {
    if (!key || !visible) return;
    let active = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    const requests = key.split(",").map(async (league) => {
      const r = await fetch(HOME + "api/" + league + "/games?date=" + date, {
        signal: controller.signal,
      });
      if (!r.ok) throw Error();
      const payload = await r.json();
      const parsed = games(payload, league);
      return {
        partial: parsed.length !== payload.length,
        rows: parsed.filter((g) => dateKey(new Date(g.time)) === date),
      };
    });
    Promise.allSettled(requests).then((results) => {
      clearTimeout(timeout);
      if (active)
        set({
          date,
          key,
          at: new Date(),
          rows: [
            ...new Map(
              results
                .flatMap((r) => r.value?.rows || [])
                .map((game) => [game.id, game]),
            ).values(),
          ],
          failed: results.flatMap((r, i) =>
            r.status === "rejected" || r.value.partial ? [leagues[i]] : [],
          ),
        });
    });
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [key, date, revision, visible]);
  const refresh = () => {
    setDay(new Date());
    update((x) => x + 1);
  };
  useEffect(() => {
    if (!key || !visible) return;
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active") refresh();
    });
    const tick = setInterval(() => {
      if (AppState.currentState !== "background") refresh();
    }, 60000);
    return () => {
      sub.remove();
      clearInterval(tick);
    };
  }, [key, visible]);
  return {
    day: current,
    date,
    refresh,
    ...(data.date === date && data.key === key ? data : {}),
  };
}
