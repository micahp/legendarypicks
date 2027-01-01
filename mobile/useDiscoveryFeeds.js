import { useEffect, useState } from "react";
import { getJson } from "./apiClient.cjs";
import { loadLeague, searchPlayers } from "./discoveryFeeds.cjs";

const empty = {};
export function useDiscoveryFeeds(leagues) {
  const key = leagues.join(",");
  const [state, set] = useState({});
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    const { signal } = controller;
    const get = path => getJson(path, { signal, maxAgeMs: attempt ? 0 : 300000 });
    set({ key, feeds: {}, failed: [], pending: key.split(",").length });
    for (const id of key.split(",")) {
      loadLeague(id, get).catch(() => []).then(rows => {
        if (signal.aborted) return;
        set(old => ({ key, pending: old.pending - 1, feeds: { ...old.feeds, [id]: rows },
          failed: rows.length ? old.failed : [...old.failed, id] }));
      });
    }
    return () => controller.abort();
  }, [key, attempt]);
  return { feeds: state.key === key ? state.feeds : empty, loading: !!key && (state.key !== key || state.pending > 0),
    failed: state.key === key ? state.failed : [], retry: () => retry(n => n + 1) };
}

// Only the explicit athlete search goes to the existing Explore endpoint.
// School and hometown inputs never appear in this request.
export function usePlayerMatches(query) {
  const term = query.trim();
  const [result, set] = useState(null);
  useEffect(() => {
    if (term.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      getJson("/players/search?q=" + encodeURIComponent(term), { signal: controller.signal })
        .then(searchPlayers).then(rows => set({ term, rows }))
        .catch(() => { if (!controller.signal.aborted) set({ term, rows: [], error: true }); });
    }, 300);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [term]);
  return result?.term === term ? result : null;
}
