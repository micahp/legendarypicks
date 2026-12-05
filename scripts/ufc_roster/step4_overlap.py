# Step 4: all 649 overlap candidates, kept whether or not they have an ESPN ID.
import re, json, csv, unicodedata, sqlite3, collections
S = "/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/"
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
html = open(S + "roster_watch/index.html", encoding="utf-8", errors="replace").read()
RW = {}
for m in re.finditer(r'<tr[^>]*data-fighter="([^"]+)"([^>]*)>', html):
    d = re.search(r"data-dob=([0-9-]+)", m.group(2)); RW[norm(m.group(1))] = {"name": m.group(1), "dob": d.group(1) if d else None}
ufcal = json.load(open(S + "ufcal/ufcal_slugs.json"))
clean = lambda t: re.sub(r"\s+\d+-\d+-\d+$", "", re.sub(r"^(Champion|#\d+)\s+", "", t)).strip()
UC = {}
for slug, t in ufcal.items(): UC.setdefault(norm(clean(t)), {"name": clean(t), "slug": slug})
E = collections.defaultdict(list)
for l in open(S + "ufc_audit/espn_athletes.jsonl"):
    r = json.loads(l); E[norm(r["display_name"])].append(r)
p = sqlite3.connect("file:/root/legendarypicks/backend/data/picks.db?mode=ro", uri=True)
LP = collections.defaultdict(list)
for pid, name, eid in p.execute("select id, name, espn_id from players where league='ufc'"): LP[norm(name)].append((pid, eid))
lp_by_espn = {str(eid): pid for pid, name, eid in p.execute("select id, name, espn_id from players where league='ufc' and espn_id is not null and espn_id<>''")}
overlap = [n for n in RW if n in UC]
rows = []
c = collections.Counter()
for n in overlap:
    rw = RW[n]; uc = UC[n]; es = E.get(n, [])
    dob_ok = [e["espn_id"] for e in es if rw["dob"] and (e.get("date_of_birth") or "")[:10] == rw["dob"]]
    if len(dob_ok) == 1: eid, ident = dob_ok[0], "espn_corroborated_dob"
    elif len(es) == 1 and not rw["dob"]: eid, ident = es[0]["espn_id"], "espn_name_only"
    elif es: eid, ident = "", "espn_ambiguous_or_dob_conflict"
    else: eid, ident = "", "no_espn_record"
    lp_pid = lp_by_espn.get(eid, "") if eid else ""
    lp_name = [pid for pid, _ in LP.get(n, [])]
    if lp_pid: link = "lp_linked_by_espn_id"
    elif lp_name: link = "lp_name_match_unlinked"
    else: link = "no_lp_row"
    c[ident] += 1; c[link] += 1
    rows.append([rw["name"], rw["dob"] or "", eid, ident, lp_pid, lp_name[0] if lp_name else "", link, uc["slug"], "both_lists"])
with open("step4_overlap_649.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["name","rw_dob","espn_id","identity","lp_player_id_by_espn","lp_name_match_pid","lp_link","ufcalendar_slug","membership_sources"]); w.writerows(rows)
print("overlap", len(overlap), dict(c))
