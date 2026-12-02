import json, sys, collections
d = json.load(open(sys.argv[1]))
g = d["games"][0]
r = g["seed_records"][0]
plays = r["plays"]
print("game:", g["home"], "home /", g["away"], "away; mean points", g.get("mean_home_points"), g.get("mean_away_points"))
print("plays:", len(plays), "drives:", r["drives"] if isinstance(r["drives"], int) else len(r["drives"]))
print("play keys:", sorted(plays[0].keys()))
print("plays with null score before:", sum(1 for p in plays if p["state_before"].get("home_score") is None or p["state_before"].get("away_score") is None))
hs = [p["state_before"]["home_score"] for p in plays]
as_ = [p["state_before"]["away_score"] for p in plays]
print("score never decreases:", all(a <= b for a, b in zip(hs, hs[1:])) and all(a <= b for a, b in zip(as_, as_[1:])))
print("event types:", collections.Counter(p["event_type"] for p in plays).most_common(8))
print("state_after present:", sum(1 for p in plays if p.get("state_after")), "of", len(plays))
print("ids unique:", len(set(p["id"] for p in plays)) == len(plays))
print("team stat keys:", sorted(r["stats"].keys()))
last = plays[-1]
print("last play score before:", last["state_before"].get("home_score"), last["state_before"].get("away_score"), "after:", (last.get("state_after") or {}).get("home_score"), (last.get("state_after") or {}).get("away_score"))
print("final score from result:", g.get("mean_home_points"), g.get("mean_away_points"), "(one seed)")
