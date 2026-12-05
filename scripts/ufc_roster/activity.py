# Activity test: fought in the last 12 months, OR has a scheduled bout. Cached data only.
import csv, re, gzip, glob, collections, datetime as dt, unicodedata
S = "/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/"
TODAY = dt.date(2026, 12, 4)
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
# UFCStats: fight dates per fighter from cached event pages
last_uf = {}; dates_seen = collections.Counter()
for f in glob.glob("/root/legendarypicks/backend/data/ufcstats-archive/*.html.gz"):
    t = gzip.open(f, "rt", encoding="utf-8", errors="replace").read()
    m = re.search(r"Date:\s*</[^>]+>\s*([A-Za-z]+ \d{1,2}, \d{4})", t) or re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4})", t)
    if not m: continue
    try: d = dt.datetime.strptime(m.group(1), "%B %d, %Y").date()
    except ValueError: continue
    dates_seen[d.year] += 1
    for fm in re.finditer(r'fighter-details/[0-9a-f]{16}"[^>]*>\s*([^<]+?)\s*<', t):
        n = norm(fm.group(1))
        if n not in last_uf or d > last_uf[n]: last_uf[n] = d
print("UFCStats event years parsed:", dict(dates_seen))
print("fighters with a UFCStats fight date:", len(last_uf), "| latest event date in cache:", max(last_uf.values()) if last_uf else None)
html = open(S + "roster_watch/index.html", encoding="utf-8", errors="replace").read()
RW = {}
for m in re.finditer(r'<tr[^>]*data-fighter="([^"]+)"([^>]*)>', html):
    g = lambda k: (re.search(k + r"=([^ >]+)", m.group(2)) or [None, None])[1]
    RW[norm(m.group(1))] = {"prev": g("data-prev"), "next": g("data-next")}
members = list(csv.DictReader(open(S + "impl/candidate/ufc_roster_candidate_members.csv")))
out = []; c = collections.Counter()
for m in members:
    n = norm(m["display_name"]); rw = RW.get(n, {})
    cands = []
    if rw.get("prev"): cands.append(("roster.watch", dt.date.fromisoformat(rw["prev"])))
    if n in last_uf: cands.append(("ufcstats", last_uf[n]))
    src, last = max(cands, key=lambda x: x[1]) if cands else ("", None)
    nxt = rw.get("next") or ""
    nxt_ok = bool(nxt) and dt.date.fromisoformat(nxt) >= TODAY
    recent = last is not None and (TODAY - last).days <= 365
    if recent or nxt_ok: status = "active"
    elif last is None: status = "unknown_no_fight_history"
    else: status = "not_active_no_recent_fight_or_booking"
    c[status] += 1
    out.append([m["display_name"], m.get("espn_id", ""), m["membership_sources"], last.isoformat() if last else "", src, nxt, status])
print(dict(c), "of", len(members))
with open(S + "impl/activity_test.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["name","espn_id","list_membership","last_fight","last_fight_source","next_fight","activity_status"]); w.writerows(out)
