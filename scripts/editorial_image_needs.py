"""Players who need a library image: everyone on the LP prop board (NFL, NBA, NHL, NCAAF) in the
last 7 days, from the production API, with how often each was on the board or led the homepage
today and what the image library holds for them.

  python scripts/editorial_image_needs.py backend/data/picks.db \\
      docs/research/editorial-images/players-needing-images.csv
"""
import csv, datetime as dt, json, sys, time, urllib.request, collections
API = "https://legendarypicks.xyz/api"
def get(path):
    for i in range(3):
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "lp-image-list"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    print("fail", path, err, file=sys.stderr); return None
today = dt.date.today()
days = [(today - dt.timedelta(days=d)).isoformat() for d in range(7)]
players = {}
board_days = collections.defaultdict(set); props = collections.Counter()
for league in ["nfl", "nba", "nhl", "ncaaf"]:
    for day in days:
        off = 0
        while True:
            rows = get(f"/props?league={league}&date={day}&limit=500&offset={off}")
            if not rows: break
            for r in rows:
                pid = r["player_id"]
                players[pid] = (r.get("league") or league, r.get("player_team") or "", r.get("player_name") or "")
                board_days[pid].add(day); props[pid] += 1
            if len(rows) < 500: break
            off += 500; time.sleep(0.2)
        print(league, day, len(players), file=sys.stderr)
ed = get("/home/edition") or {}
leads = collections.Counter()
for l in [ed.get("lead")] + list(ed.get("discoveries") or []):
    if l and (l.get("featured") or {}).get("player_id"): leads[int(l["featured"]["player_id"])] += 1
free = {int(c["player_id"]) for c in ed.get("free_research") or [] if c.get("player_id")}
import sqlite3
lib = collections.defaultdict(list)
db = sqlite3.connect(sys.argv[1])
try:
    for pid, asset, status in db.execute("SELECT player_id, id, status FROM athlete_images"):
        lib[str(pid)].append(f"{asset} ({status})")
except sqlite3.OperationalError:
    pass  # no library table yet: every player is "none"
out = []
for pid, (league, team, name) in players.items():
    out.append({"league": league, "team": team, "lp_player_id": pid, "player": name,
                "days_on_prop_board_last_7": len(board_days[pid]), "prop_lines_last_7": props[pid],
                "lead_or_discovery_today": leads.get(int(pid), 0), "free_card_today": int(int(pid) in free),
                "library_status": "; ".join(lib.get(str(pid), [])) or "none"})
out.sort(key=lambda r: (r["league"], -r["lead_or_discovery_today"], -r["days_on_prop_board_last_7"], -r["prop_lines_last_7"], r["player"]))
with open(sys.argv[2], "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print("rows", len(out), collections.Counter(r["league"] for r in out), file=sys.stderr)
