import json, sys, collections
d = json.load(open(sys.argv[1]))
g = d["games"][0]
if "seed_records" not in g and "plays" in g:
    g = {"seed_records": d["games"]}
recs = g["seed_records"] if "seed_records" in g else [g]
seeds = sorted(r["seed"] for r in recs)
print("seeds:", len(recs), "range:", seeds[0], "to", seeds[-1])
null = down = dup = noafter = ledger_bad = 0
plays_total = 0
for r in recs:
    ps = r["plays"]
    plays_total += len(ps)
    null += sum(1 for p in ps if p["state_before"].get("home_score") is None or p["state_before"].get("away_score") is None)
    hs = [p["state_before"]["home_score"] for p in ps]
    as_ = [p["state_before"]["away_score"] for p in ps]
    down += 0 if (all(a <= b for a, b in zip(hs, hs[1:])) and all(a <= b for a, b in zip(as_, as_[1:]))) else 1
    dup += 0 if len(set(p["id"] for p in ps)) == len(ps) else 1
    noafter += sum(1 for p in ps if not p.get("state_after"))
    if r.get("scoring") and ps:
        last = ps[-1]["state_after"] or ps[-1]["state_before"]
        pts = collections.Counter()
        for row in r["scoring"]:
            pts[row[2]] += row[4]
        ledger_bad += 0 if (pts.get("A", 0) == last.get("home_score") and pts.get("B", 0) == last.get("away_score")) else 1
print("plays total:", plays_total, "| per seed:", min(len(r["plays"]) for r in recs), "to", max(len(r["plays"]) for r in recs))
print("null-score plays:", null, "| seeds where score went down:", down, "| seeds with repeated ids:", dup, "| plays without state_after:", noafter, "| seeds where ledger != last score:", ledger_bad)
