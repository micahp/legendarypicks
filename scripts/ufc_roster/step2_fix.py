import re, json, gzip, glob, csv, unicodedata, sqlite3
S = "/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/"
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
html = open(S + "roster_watch/index.html", encoding="utf-8", errors="replace").read()
RW = {}
for m in re.finditer(r'<tr[^>]*data-fighter="([^"]+)"([^>]*)>', html):
    d = re.search(r"data-dob=([0-9-]+)", m.group(2)); RW[norm(m.group(1))] = d.group(1) if d else None
ufcal = json.load(open(S + "ufcal/ufcal_slugs.json"))
clean = lambda t: re.sub(r"\s+\d+-\d+-\d+$", "", re.sub(r"^(Champion|#\d+)\s+", "", t)).strip()
UC = {norm(clean(t)) for t in ufcal.values()}
E = {}
for l in open(S + "ufc_audit/espn_athletes.jsonl"):
    r = json.loads(l); E[str(r["espn_id"])] = r
linked = {r["espn_id"] for r in csv.DictReader(open(S + "impl/lp_linked_membership.csv")) if r["espn_id"]}
def rw_corr(k):
    n = norm(E[k]["display_name"]); d = RW.get(n)
    return bool(d and E[k].get("date_of_birth") and E[k]["date_of_birth"][:10] == d)
cons = [k for k, e in E.items() if e.get("status") == "Active" and rw_corr(k) and norm(e["display_name"]) in UC]
unl = [k for k in cons if k not in linked]
print("consensus (ESPN Active + roster.watch DOB-corroborated + UFCalendar name):", len(cons), "| linked:", len(cons) - len(unl), "| unlinked:", len(unl))
uf = {}
for f in glob.glob("/root/legendarypicks/backend/data/ufcstats-archive/*.html.gz"):
    t = gzip.open(f, "rt", encoding="utf-8", errors="replace").read()
    for m in re.finditer(r'fighter-details/([0-9a-f]{16})"[^>]*>\s*([^<]+?)\s*<', t):
        uf.setdefault(norm(m.group(2)), set()).add(m.group(1))
rows = []
for k in unl:
    e = E[k]; n = norm(e["display_name"])
    rows.append([k, e["display_name"], e.get("weight_class"), (e.get("date_of_birth") or "")[:10],
                 ";".join(sorted(uf.get(n, []))), (norm(e["display_name"]) in RW)])
with open("step2_consensus_unlinked.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["espn_id","espn_name","weight_class","date_of_birth","ufcstats_fighter_ids","on_roster_watch_name"]); w.writerows(rows)
print("with UFCStats fighter ID:", sum(1 for r in rows if r[4]), "| without:", sum(1 for r in rows if not r[4]))
