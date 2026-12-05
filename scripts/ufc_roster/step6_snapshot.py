# Step 6: candidate UFC roster snapshot. Local only. Not published. Membership and identity kept separate.
import csv, json, sqlite3, collections, hashlib, datetime as dt
S = "/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/impl/"
overlap = list(csv.DictReader(open(S + "step4_overlap_649.csv")))
exclusive = list(csv.DictReader(open(S + "step3_exclusive_disposition.csv")))
p = sqlite3.connect("file:/root/legendarypicks/backend/data/picks.db?mode=ro", uri=True)
lp_rows = {pid: (name, eid) for pid, name, eid in p.execute("select id, name, espn_id from players where league='ufc'")}
espn = {}
for l in open("/tmp/claude-0/-root/ffab218f-6e49-4063-bd89-1f4270c60292/scratchpad/ufc_audit/espn_athletes.jsonl"):
    r = json.loads(l); espn[str(r["espn_id"])] = r
members, exceptions = [], []
def add(member, is_exc, reason):
    (exceptions if is_exc else members).append(dict(member, exception_reason=reason) if is_exc else member)
for r in overlap:
    ident = r["identity"]
    lp_id = int(r["lp_player_id_by_espn"]) if r["lp_player_id_by_espn"] else None
    e = espn.get(r["espn_id"], {})
    base = {"display_name": r["name"], "weight_class": e.get("weight_class", ""),
            "espn_id": r["espn_id"] or None, "lp_player_id": lp_id,
            "lp_name_match_pid": r["lp_name_match_pid"] or None,
            "identity_status": ident, "membership_sources": "roster_watch+ufcalendar",
            "membership_confidence": "two_lists", "ufcalendar_slug": r["ufcalendar_slug"],
            "rw_dob": r["rw_dob"] or None, "snapshot_status": "candidate"}
    members.append(base)  # two-list membership is kept whatever the ESPN identity status
    if ident != "espn_corroborated_dob":
        exceptions.append({"display_name": r["name"], "espn_id": r["espn_id"] or None,
                           "membership_sources": "roster_watch+ufcalendar", "identity_status": ident,
                           "exception_reason": "identity_unresolved_membership_kept", "snapshot_status": "exception"})
for r in exclusive:
    if r["tier"] == "candidate_high":
        m = {"display_name": r["name"], "weight_class": "", "espn_id": (r["espn_exact"].split(":")[0] if r["espn_exact"] else None),
             "lp_player_id": None, "lp_name_match_pid": None, "identity_status": "espn_corroborated_dob",
             "membership_sources": "roster_watch_only", "membership_confidence": "one_list_corroborated",
             "ufcalendar_slug": "", "rw_dob": r["rw_dob"] or None, "snapshot_status": "candidate"}
        members.append(m)
    else:
        exceptions.append({"display_name": r["name"], "espn_id": (r["espn_exact"].split(":")[0] if r["espn_exact"] else None),
                           "membership_sources": r["side"], "identity_status": r["identity"],
                           "exception_reason": r["disposition"], "snapshot_status": "exception"})
body = {"league": "ufc", "snapshot_status": "candidate_not_published", "member_count": len(members),
        "exception_count": len(exceptions), "members": members, "exceptions": exceptions}
raw = json.dumps(body, sort_keys=True).encode()
body["source_checksum_sha256"] = hashlib.sha256(raw).hexdigest()
json.dump(body, open(S + "candidate/ufc_roster_candidate.json", "w"), indent=1)
with open(S + "candidate/ufc_roster_candidate_members.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=sorted({k for m in members for k in m})); w.writeheader(); w.writerows(members)
with open(S + "candidate/ufc_roster_exceptions.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=sorted({k for m in exceptions for k in m})); w.writeheader(); w.writerows(exceptions)
c = collections.Counter((m["membership_confidence"], m["identity_status"], bool(m.get("lp_player_id"))) for m in members)
print("members", len(members), "exceptions", len(exceptions))
for k, v in sorted(c.items(), key=lambda x: -x[1]): print("  ", k, v)
print("exception reasons:", collections.Counter(e["exception_reason"] for e in exceptions))
