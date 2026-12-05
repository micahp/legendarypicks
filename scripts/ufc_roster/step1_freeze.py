# Step 1: freeze the LP UFC population and reconcile single-list counts. Cached data only.
import re, json, sqlite3, unicodedata, collections, csv
S = "/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/"
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
p = sqlite3.connect("file:/root/legendarypicks/backend/data/picks.db?mode=ro", uri=True)
LP = p.execute("select id, name, espn_id, team, active from players where league='ufc' order by id").fetchall()
with open("lp_population_frozen.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["player_id", "name", "espn_id", "team_raw", "active_raw"]); w.writerows(LP)
print("frozen LP population:", len(LP))
res = json.load(open(S + "ufcal/compare_result.json"))
rows = {r[0]: r for r in res["espn_rows"]}   # espn_id -> (id, name, status, in_rw, in_uc, cat)
html = open(S + "roster_watch/index.html", encoding="utf-8", errors="replace").read()
R = {norm(n) for n in re.findall(r'data-fighter="([^"]+)"', html)}
ufcal = json.load(open(S + "ufcal/ufcal_slugs.json"))
clean = lambda t: re.sub(r"\s+\d+-\d+-\d+$", "", re.sub(r"^(Champion|#\d+)\s+", "", t)).strip()
U = {norm(clean(t)) for t in ufcal.values()}
linked = [(pid, name, str(eid)) for pid, name, eid, _, _ in LP if eid and str(eid) in rows]
c = collections.Counter()
rec = []
for pid, name, eid in linked:
    n = norm(name)
    rw, uc = n in R, n in U
    c["on_rw"] += rw; c["on_uc"] += uc
    key = "both" if rw and uc else ("rw_only" if rw else ("uc_only" if uc else "neither"))
    c[key] += 1
    rec.append((pid, name, eid, rw, uc, key))
print("ESPN-linked LP:", len(linked), dict(c))
print("implied exactly-one (452+432-2*408):", 452 + 432 - 2 * 408)
print("exactly-one by name-only check:", c["rw_only"] + c["uc_only"])
with open("lp_linked_membership.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["player_id", "name", "espn_id", "on_roster_watch", "on_ufcalendar", "category"]); w.writerows(rec)
