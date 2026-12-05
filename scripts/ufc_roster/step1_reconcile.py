# Reconcile the 53 / 68 / 44 single-list counts with explicit, consistent definitions.
import re, json, csv, unicodedata, collections
S = "/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/"
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
html = open(S + "roster_watch/index.html", encoding="utf-8", errors="replace").read()
RW = {}
for m in re.finditer(r'<tr[^>]*data-fighter="([^"]+)"([^>]*)>', html):
    d = re.search(r"data-dob=([0-9-]+)", m.group(2))
    RW[norm(m.group(1))] = d.group(1) if d else None
E = {}
for l in open(S + "ufc_audit/espn_athletes.jsonl"):
    r = json.loads(l); E[str(r["espn_id"])] = r
ufcal = json.load(open(S + "ufcal/ufcal_slugs.json"))
clean = lambda t: re.sub(r"\s+\d+-\d+-\d+$", "", re.sub(r"^(Champion|#\d+)\s+", "", t)).strip()
U = {norm(clean(t)) for t in ufcal.values()}
rows = list(csv.DictReader(open(S + "impl/lp_linked_membership.csv")))
defs = collections.Counter()
table = []
for r in rows:
    n = norm(r["name"]); e = E.get(r["espn_id"])
    rw_name = n in RW
    rw_dob = rw_name and RW[n] and e and e.get("date_of_birth") and e["date_of_birth"][:10] == RW[n]
    rw_corr = bool(rw_dob)
    uc = n in U
    table.append((r["player_id"], r["name"], r["espn_id"], rw_name, rw_corr, uc))
    defs["rw_name"] += rw_name; defs["rw_corroborated"] += rw_corr; defs["uc_name"] += uc
    defs["both_name"] += rw_name and uc; defs["both_corroborated"] += rw_corr and uc
    defs["exactly_one_name"] += (rw_name != uc); defs["exactly_one_corroborated"] += (rw_corr != uc)
    defs["neither_corroborated"] += (not rw_corr and not uc)
print(dict(defs))
with open("lp_linked_definitions.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["player_id","name","espn_id","rw_name","rw_name_dob_corroborated","uc_name"]); w.writerows(table)
