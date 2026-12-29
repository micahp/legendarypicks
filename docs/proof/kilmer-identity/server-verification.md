# Billy Kilmer identity fix: server verification (read-only on live data)

Candidate branch: `fix/nfl-identity-kilmer` (micahp; the code commits are d0b36310 and 0974373e).
Nothing here writes to picks.db or picks.dev.db. Every write goes to copies under $C.
Don't run step 4 within 30 minutes of the 04:10 daily job.

## 0. Candidate code in its own worktree

```
git -C /root/legendarypicks fetch origin fix/nfl-identity-kilmer
git -C /root/legendarypicks worktree add /root/lp-kilmer origin/fix/nfl-identity-kilmer
git -C /root/lp-kilmer log --format='%h %an %s' -3
```

## 1. Back up both databases, then work only on copies

```
C=/root/backups/kilmer-$(date +%Y%m%d-%H%M); mkdir -p "$C"
for db in picks.db picks.dev.db; do
  sqlite3 /root/legendarypicks/backend/data/$db ".backup $C/$db.orig"
  sqlite3 "$C/$db.orig" "PRAGMA quick_check;"
  cp "$C/$db.orig" "$C/$db"            # the working copy step 4 writes to
done
df -h /root | tail -1
```

## 2. Raw publisher records

```
# ESPN's own athlete record (birth date must be 1939-09-05 for the reviewed entry to stand)
flock /run/lock/legendarypicks-provider-espn.lock curl -s \
  "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/athletes/2548591" \
  | jq '{id, fullName, dateOfBirth, debutYear, experience, active, position: .position.abbreviation, college: .college["$ref"], team: .team["$ref"]}'

# ESPN fantasy universe entry the ADP job reads
flock /run/lock/legendarypicks-provider-espn.lock curl -s \
  -H 'x-fantasy-filter: {"players":{"filterIds":{"value":[2548591]}}}' \
  "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2026/players?scoringPeriodId=0&view=kona_player_info" \
  | jq '.[] | {id, fullName, proTeamId, defaultPositionId, active, injuryStatus}'

# nflverse register: KIL638910, and whether anything carries ESPN 2548591
curl -sL -o "$C/players.parquet" https://github.com/nflverse/nflverse-data/releases/download/players/players.parquet
/root/envs/lp-py312/bin/python -c "
import pandas as pd; p = pd.read_parquet('$C/players.parquet')
cols = ['gsis_id','display_name','birth_date','position','college_name','espn_id','pfr_id','rookie_season','last_season','latest_team','status']
print(p[(p.gsis_id=='KIL638910') | (p.espn_id.astype(str)=='2548591') | (p.display_name.str.contains('Kilmer', na=False))][cols].to_string())"
```

## 3. The real Kilmer rows on both databases (read from the .orig copies)

```
for db in picks.db picks.dev.db; do echo "== $db"; sqlite3 -header "$C/$db.orig" "
  SELECT id,name,team,position,espn_id,nfl_gsis_id,active,updated_at FROM players
   WHERE league='nfl' AND (name LIKE '%Kilmer%' OR espn_id='2548591' OR nfl_gsis_id='KIL638910');
  SELECT source,source_player_key,player_id FROM player_source_ids
   WHERE source_player_key IN ('2548591','KIL638910');
  SELECT source,raw_name,team,source_player_key,reason,count,first_seen FROM unresolved_players
   WHERE source_player_key='2548591';
  SELECT m.snapshot_id,m.team,m.roster_status FROM roster_memberships m
   WHERE m.source_player_key='2548591' ORDER BY m.snapshot_id DESC LIMIT 3;"; done
```

## 4. Full daily job, candidate code, against the copies

```
sed -e 's#^cd /root/legendarypicks/backend#cd /root/lp-kilmer/backend#' \
    -e 's#^PY=.*#PY=/root/legendarypicks/backend/venv/bin/python#' \
    -e "s#^DEV_DB=.*#DEV_DB=$C/picks.dev.db#" \
    -e "s#^PROD_DB=.*#PROD_DB=$C/picks.db#" \
    -e 's#^\. /root/legendarypicks/scripts/news-lib.sh#. /root/lp-kilmer/scripts/news-lib.sh#' \
    /root/lp-kilmer/scripts/nfl-daily.sh > "$C/nfl-daily-copy.sh"
grep -n "^cd \|^PY=\|_DB=\|news-lib" "$C/nfl-daily-copy.sh"     # confirm every path points at $C or the worktree
LP_NFL_LOG="$C/nfl-daily.log" bash "$C/nfl-daily-copy.sh"; echo "job exit: $?"
grep -n "OK:\|WARN:\|TIMEOUT:\|step(s) failed\|FAILED\|refusing\|reviewed\|Left out\|NOT APPLIED" "$C/nfl-daily.log"
```

## 5. Merge criteria (all must hold on BOTH copies)

- Job exit 0; log shows `--- DEV: 0 step(s) failed`, `--- PROD: 0 step(s) failed`, `=== nfl daily done ===`, no `step(s) FAILED`.
- ADP step: `Left out, reviewed not-current ESPN entries: 1` with `espn_id=2548591 Billy Kilmer`.
- roster_sync step: `reviewed, not a current player (espn_id=2548591)`, status complete.
- Kilmer rows identical before and after, and no new player row duplicating an existing ESPN-less name:

```
for db in picks.db picks.dev.db; do echo "== $db"; sqlite3 -header "$C/$db" "
  ATTACH '$C/$db.orig' AS b;
  SELECT p.id,p.name,p.team,p.espn_id,p.nfl_gsis_id,p.active FROM players p
   WHERE p.league='nfl' AND (p.name LIKE '%Kilmer%' OR p.espn_id='2548591')
  EXCEPT SELECT q.id,q.name,q.team,q.espn_id,q.nfl_gsis_id,q.active FROM b.players q
   WHERE q.league='nfl' AND (q.name LIKE '%Kilmer%' OR q.espn_id='2548591');
  SELECT p.id,p.name,p.team,p.espn_id,p.active FROM players p
   WHERE p.league='nfl' AND p.id NOT IN (SELECT id FROM b.players)
     AND EXISTS (SELECT 1 FROM b.players q WHERE q.league='nfl' AND q.name=p.name AND q.espn_id IS NULL);"; done
```
  Both queries must return no rows.
- If the run stops on any other `refusing ADP name+team identity backfill` (for example `ambiguous_name_team_rows`, which the wider WAS/WSH lookup can surface), that is a new real identity case. Report it with its rows; do not skip it.

## 6. After the merge into dev

The next 04:10 run on the real databases must meet the same criteria:
```
systemctl show -p Result,ExecMainStatus,InactiveEnterTimestamp legendarypicks-nfl-daily.service
grep -n "Left out\|reviewed, not a current\|step(s) failed\|FAILED\|nfl daily done" /var/log/legendarypicks-nfl-daily.log | tail -12
```
Cleanup when done: `git -C /root/legendarypicks worktree remove /root/lp-kilmer` (keep $C until Micah says).
