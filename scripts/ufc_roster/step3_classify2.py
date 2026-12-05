import json, csv, collections
rows = json.load(open("step3_rows.json"))
out = []
for r in rows:
    es = [x.split(":")[1] for x in r["espn_exact"].split(";") if x]
    espn_status = "/".join(sorted(set(es))) if es else ""
    log = r["log_latest"].strip()
    if r["side"] == "roster_watch_only":
        if r["espn_exact"] and r["espn_dob_agrees"] is True:
            ident = "corroborated_dob"
        elif r["espn_exact"]:
            ident = "dob_conflict"
        elif r["espn_near"]:
            ident = "near_variant"
        else:
            ident = "no_espn_record"
    else:
        ident = "name_only" if r["espn_exact"] else ("near_variant" if r["espn_near"] else "no_espn_record")
    if ident == "corroborated_dob":
        tier = "candidate_high" if (espn_status == "Active" and not log.endswith("removed")) else "candidate_medium"
        disp = "candidate_member_roster_watch_only"
    else:
        tier = "exception"
        disp = {"name_only": "exception_identity_name_only", "dob_conflict": "exception_dob_conflict",
                "near_variant": "exception_near_variant", "no_espn_record": "exception_no_espn_record"}[ident]
    out.append([r["side"], r["name"], r["rw_dob"], r["espn_exact"], espn_status, r["espn_near"], ident,
                "ufcstats_event_seen" if r["ufcstats_event_mentions"] else ("lp_row_by_name" if r["lp_name_match"] else "none"),
                r["alias_in_lp"], log, tier, disp])
hdr = ["side","name","rw_dob","espn_exact","espn_status","espn_near","identity","history","alias","latest_transaction","tier","disposition"]
with open("step3_exclusive_disposition.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(hdr); w.writerows(out)
print("total", len(out))
print("identity:", collections.Counter(r[6] for r in out))
print("tier:", collections.Counter(r[10] for r in out))
print("by side x tier:", collections.Counter((r[0], r[10]) for r in out))
