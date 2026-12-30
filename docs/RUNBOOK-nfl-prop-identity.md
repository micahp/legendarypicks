# NFL prop identity repair on production

Start with the [December 29 audit](evaluation/open-nfl-props/2026-12-29/REPORT.md). The 5,772 IDs were **open** at capture. The estimates of 5,580 grades, 128 voids and 64 pending predate stricter evidence checks. Do not target those counts. The 170 later offers on suspect IDs, preseason, duplicate games and the Desrosiers split require separate review. Never bulk change all props on a player ID.

## 1. Verify the code and evidence

Use the managed host and a clean, current dev checkout. Record the SHA. Check AGENTS.md and the [promotion runbook](RUNBOOK-prod-promotion.md). Verify which checkout runs the host timers and which image serves production. A dev pull alone cannot update the production API. Use the normal authorized release process for the backend. Keep old writers from reversing the repair.

Check disk, inodes, load and memory. Allow for two complete SQLite backups, WAL growth and reports. Use a private directory off the web root. The reports include betting lines and must stay off GitHub. Run the following in one Bash session. Use the host's test interpreter if lp-python lacks pytest.

```bash
set -euo pipefail
umask 077
cd /root/legendarypicks
git status --short --branch
git rev-parse HEAD
df -h . && df -i . && uptime && free -h
PY=/usr/local/bin/lp-python
PROD=$PWD/backend/data/picks.db
du -h "$PROD"*
D=$(mktemp -d /root/nfl-identity.XXXXXXXX)
echo "$D"
export LP_DB_PATH="$D/scratch.db"
(cd backend && "$PY" -m pytest -q test_repair_nfl_props.py test_nfl_prop_identity.py \
  test_ingest_rotowire_props.py test_settlement*.py test_settle_props_runner.py \
  test_bovada_player_attribution.py test_nfl_prop_market_history.py)
```

Three catalog checks require archived payloads in backend/data/rotowire-archive. Resolve any real failures. Verify the 2026 schedule, game logs, snap counts and availability are current through the reviewed games. If inputs are stale, follow the existing NFL availability workflow separately, verify coverage and start again with fresh backups. Do not run scripts/nfl-availability.sh as a dry run. It writes both databases.

## 2. Rehearse on a production copy

Use SQLite online backup so committed WAL data is included. Keep before.db untouched. The default repair command takes a writer lock, executes the real changes and rolls back. Run it on the rehearsal copy. The audit files must be the original committed files.

```bash
backup_nfl_database() {
  "$PY" - "$1" "$2" <<'PY'
import pathlib, sqlite3, sys
src, dst = map(pathlib.Path, sys.argv[1:])
if dst.exists():
    raise SystemExit("Refusing to overwrite backup")
a = sqlite3.connect(src.resolve(strict=True).as_uri()+"?mode=ro", uri=True)
b = sqlite3.connect(dst)
a.backup(b, pages=2048)
if b.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
    raise SystemExit("Bad backup")
a.close()
b.close()
PY
}
backup_nfl_database "$PROD" "$D/before.db"
backup_nfl_database "$D/before.db" "$D/rehearsal.db"
"$PY" backend/repair_nfl_props.py --db "$D/rehearsal.db" --report "$D/plan.json"
```

Read plan.json before applying. Each binding is [before, after, audited target]. Key corrections are independent of prop moves and include the preseason Frank Gore key. Require exact ESPN and GSIS agreement with publisher records and check the RotoWire links for all 13 keys. Stop on unexplained missing, third-party or changed IDs. Inspect held reasons and match every move to the correct game-day club, player and source. Check the four Cody White games independently against box scores and archived Bovada offers where available. The original raw name was not stored. If any planned change is doubtful, stop and revise the reviewed scope. Editing JSON cannot authorize a different replay.

```bash
DIGEST=$("$PY" -c 'import json,sys;print(json.load(open(sys.argv[1]))["digest"])' "$D/plan.json")
"$PY" backend/repair_nfl_props.py --db "$D/rehearsal.db" --apply "$DIGEST" --report "$D/copy.json"
"$PY" backend/repair_nfl_props.py --db "$D/rehearsal.db" --report "$D/repeat.json"
```

Require zero repeat moves and key changes. In outcomes, null is pending, [null, null] is a void and a numeric actual with a null hit is a push. Verify numeric values, pushes and voids against stored ESPN summaries and published weekly data. Sample every affected athlete and market, including fractional sacks. Inspect every void and pending reason. Do not infer zero from missing stats.

## 3. Compare before and after

Run this on the copy and again immediately after live application while writers are paused. It checks the full props and results tables, so reserve time for reads. Use the same baseline only while no other changes occurred.

```bash
check_nfl_repair() {
  "$PY" - "$D/before.db" "$1" "$D/plan.json" <<'PY'
import json, pathlib, sqlite3, sys
def ro(path):
    return sqlite3.connect(pathlib.Path(path).resolve(strict=True).as_uri()+"?mode=ro", uri=True)
a,b = map(ro,sys.argv[1:3])
plan = json.load(open(sys.argv[3]))
if b.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
    raise SystemExit("Database check failed")
for table, key in [("props","id"), ("prop_results","prop_id")]:
    expected = plan["changes"] if table=="props" else {k:v for k,v in plan["outcomes"].items() if v is not None}
    cols = [r[1] for r in a.execute("pragma table_info("+table+")")]
    query = "select * from "+table+" order by "+key
    left, right = a.execute(query), b.execute(query)
    old = next(left,None)
    count = 0
    for row in right:
        k = str(row[cols.index(key)])
        if k in expected:
            count += 1
            if table=="prop_results":
                if list(row[cols.index(c)] for c in ("actual_value","hit")) != expected[k]:
                    raise SystemExit("Bad outcome "+k)
                continue
            adjusted = list(old)
            if adjusted[cols.index("player_id")] != expected[k][1]:
                raise SystemExit("Wrong prior owner "+k)
            adjusted[cols.index("player_id")] = expected[k][2]
            old = tuple(adjusted)
        if old != row:
            raise SystemExit("Unexpected change in "+table+" at "+k)
        old = next(left,None)
    if old is not None or count != len(expected):
        raise SystemExit("Missing rows in "+table)
    print(table, count, "verified changes")
for key, (before,after,target) in plan["bindings"].items():
    sql = "select player_id from player_source_ids where league='nfl' and source='rotowire' and source_player_key=?"
    if a.execute(sql,(key,)).fetchall()!=[(before,)] or b.execute(sql,(key,)).fetchall()!=[(target,)]:
        raise SystemExit("Check binding "+key)
PY
}
check_nfl_repair "$D/rehearsal.db"
```

## 4. Apply during the authorized production maintenance window

Pause all relevant writers using host procedures. If other writes occurred since the rehearsal backup, repeat steps 2–3 in a fresh private directory under the pause. Keep the verified final backup and the reviewed digest. Confirm the production path and release. Apply only after every check passes.

```bash
"$PY" backend/repair_nfl_props.py --db "$PROD" --apply "$DIGEST" --report "$D/live.json"
check_nfl_repair "$PROD"
```

A changed replay digest or command exception before commit rolls back. Never bypass a mismatch by using a new digest without reviewing a new rehearsal. If post-commit checks fail, keep writers paused, preserve the failed state and restore the verified pre-apply backup using the host SQLite recovery procedure with connections closed. Never replace a running SQLite file or discard intervening writes.

Resume writers. Verify one real RotoWire and Bovada ingestion, an odds refresh and a settlement cycle. Inspect nfl_prop_evidence for new and refreshed props, unresolved_players for source_identity_conflict and settlement logs for NFL identity holds. Confirm the production API and mobile game and history views show the correct athlete, team, line and outcome for Harrison Jr., Hurst III and Murphy II. Re-run the original read-only audit with fresh evidence, a current Eastern cutoff and a separate output directory. Search later offers on all suspect IDs including still-upcoming games. Report remaining exceptions separately, including the original 170 later offers. Do not move them using the December manifest.

Return commit and release IDs, backup and report locations, digest, key changes, moves, grades, pushes, voids, pending and skipped counts by reason, before/after comparisons, fresh audit totals and live examples. Keep private lines and odds out of public reports.
