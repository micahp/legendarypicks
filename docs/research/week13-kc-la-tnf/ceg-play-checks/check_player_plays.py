import json, sys, collections
d = json.load(open(sys.argv[1]))
g = d["games"][0]
plays = g["plays"]
print("home/away:", g["home"], g["away"], "team_codes:", g.get("team_codes"))
print("plays:", len(plays), "drives:", g["drives"] if isinstance(g["drives"], int) else len(g["drives"]))
print("null scores before:", sum(1 for p in plays if p["state_before"].get("home_score") is None or p["state_before"].get("away_score") is None))
hs = [p["state_before"]["home_score"] for p in plays]
as_ = [p["state_before"]["away_score"] for p in plays]
print("score never decreases:", all(a <= b for a, b in zip(hs, hs[1:])) and all(a <= b for a, b in zip(as_, as_[1:])))
print("ids unique:", len(set(p["id"] for p in plays)) == len(plays))
print("event types:", collections.Counter(p["event_type"] for p in plays).most_common(8))
last = plays[-1]["state_after"] or plays[-1]["state_before"]
print("last play score (home, away):", last.get("home_score"), last.get("away_score"))
pts = collections.Counter()
for row in g["scoring"]:
    pts[row[2]] += row[4]
print("scoring ledger by team code:", dict(pts))
print("player_boxscores entries:", len(g.get("player_boxscores") or []))
pb = (g.get("player_boxscores") or [None])[0]
print("player box sample keys:", sorted(pb.keys())[:20] if isinstance(pb, dict) else type(pb).__name__)
