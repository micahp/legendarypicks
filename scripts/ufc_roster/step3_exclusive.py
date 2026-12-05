# Step 3: the 152 names on exactly one of roster.watch / UFCalendar. Cached evidence only.
import re, json, gzip, glob, csv, unicodedata, sqlite3, difflib, collections
S = "/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/"
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
html = open(S + "roster_watch/index.html", encoding="utf-8", errors="replace").read()
RW = {}
for m in re.finditer(r'<tr[^>]*data-fighter="([^"]+)"([^>]*)>', html):
    attrs = m.group(2)
    g = lambda k: (re.search(k + r'=([^ >]+)', attrs) or [None, None])[1]
    RW[norm(m.group(1))] = {"name": m.group(1), "dob": g("data-dob"), "debut": g("data-debut"),
                            "prev": g("data-prev"), "next": g("data-next"), "wc": g("data-weightclass"),
                            "bouts": g("data-bouts")}
ufcal = json.load(open(S + "ufcal/ufcal_slugs.json"))
clean = lambda t: re.sub(r"\s+\d+-\d+-\d+$", "", re.sub(r"^(Champion|#\d+)\s+", "", t)).strip()
UC = {}
for slug, t in ufcal.items(): UC.setdefault(norm(clean(t)), {"name": clean(t), "slug": slug})
E = collections.defaultdict(list)
for l in open(S + "ufc_audit/espn_athletes.jsonl"):
    r = json.loads(l); E[norm(r["display_name"])].append(r)
ev = json.load(open(S + "roster_watch/log_events.json"))
latest = {}
for d, k, n in ev: latest.setdefault(norm(n), (d, k))
uf = collections.Counter()
for f in glob.glob("/root/legendarypicks/backend/data/ufcstats-archive/*.html.gz"):
    t = gzip.open(f, "rt", encoding="utf-8", errors="replace").read()
    for m in re.finditer(r'fighter-details/([0-9a-f]{16})"[^>]*>\s*([^<]+?)\s*<', t):
        uf[norm(m.group(2))] += 1
p = sqlite3.connect("file:/root/legendarypicks/backend/data/picks.db?mode=ro", uri=True)
alias = collections.defaultdict(list)
for a, pid in p.execute("select alias_norm, player_id from name_alias"): alias[a].append(pid)
lp_names = {norm(n): i for i, n in p.execute("select id, name from players where league='ufc'")}
espn_all = list(E.keys())
def near(n):
    return [m for m in difflib.get_close_matches(n, espn_all, n=3, cutoff=0.86)]
rows = []
exclusive = [("roster_watch_only", n) for n in RW if n not in UC] + [("ufcalendar_only", n) for n in UC if n not in RW]
for side, n in exclusive:
    rw = RW.get(n); uc = UC.get(n)
    name = rw["name"] if rw else uc["name"]
    espn_exact = E.get(n, [])
    espn_near = near(n) if not espn_exact else []
    dob_ok = ""
    if rw and rw["dob"] and espn_exact:
        dob_ok = any(e.get("date_of_birth", "")[:10] == rw["dob"] for e in espn_exact)
    rows.append({"side": side, "name": name, "rw_dob": rw["dob"] if rw else "", "rw_debut": rw["debut"] if rw else "",
                 "rw_last_fight": rw["prev"] if rw else "", "rw_next_fight": rw["next"] if rw else "",
                 "rw_bouts": rw["bouts"] if rw else "", "ufcal_slug": uc["slug"] if uc else "",
                 "espn_exact": ";".join(e["espn_id"] + ":" + e["status"] for e in espn_exact),
                 "espn_dob_agrees": dob_ok, "espn_near": ";".join(espn_near),
                 "ufcstats_event_mentions": uf.get(n, 0), "alias_in_lp": ";".join(str(x) for x in alias.get(n, [])),
                 "lp_name_match": lp_names.get(n, ""), "log_latest": (latest.get(n) or ("", ""))[0] + " " + (latest.get(n) or ("", ""))[1]})
json.dump(rows, open("step3_rows.json", "w"), indent=1)
c = collections.Counter()
for r in rows:
    if r["espn_exact"]: c[r["side"] + ":espn_exact"] += 1
    elif r["espn_near"]: c[r["side"] + ":espn_near_only"] += 1
    else: c[r["side"] + ":no_espn_candidate"] += 1
    c[r["side"] + ":ufcstats_seen"] += r["ufcstats_event_mentions"] > 0
    c[r["side"] + ":lp_name"] += bool(r["lp_name_match"])
    c[r["side"] + ":alias"] += bool(r["alias_in_lp"])
print(len(rows), dict(c))
