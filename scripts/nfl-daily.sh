#!/usr/bin/env bash
# nfl-daily.sh — the daily NFL refresh: ADP then transactions, DEV then PROD.
#
# Replaces FOUR units — legendarypicks-nfl-adp{,-prod} and
# legendarypicks-nfl-transactions{,-prod} — that ran the same two scripts against
# two databases on four schedules five minutes apart (04:10/04:15/04:20/04:25).
# The split was per ENVIRONMENT, never per league: both scripts already cover the
# whole league in one run.
#
# Sequential on purpose. Those five-minute offsets existed to stop DEV and PROD
# hitting ESPN in the same minute, and 2026-08-24 proved an offset only MOVES a
# collision rather than removing it (CONTEXT-2026-08-24 §11: "I moved the
# collision, I did not remove it"). One job running the environments in order
# GUARANTEES they never overlap.
#
# Step accounting is news-lib.sh's, not a second copy of it: every step runs even
# when an earlier one failed, and the JOB still exits non-zero naming what failed.
# LP_STEP_LABEL is what keeps DEV and PROD distinguishable in that list.
set -uo pipefail
cd /root/legendarypicks/backend

PY=/root/legendarypicks/backend/venv/bin/python
LOG="${LP_NFL_LOG:-/var/log/legendarypicks-nfl-daily.log}"
DEV_DB=/root/legendarypicks/backend/data/picks.dev.db
PROD_DB=/root/legendarypicks/backend/data/picks.db

. /root/legendarypicks/scripts/news-lib.sh   # log(), run_step(), finish()

log "=== nfl daily start ==="

for env_name in DEV PROD; do
  case "$env_name" in
    DEV)  export LP_DB_PATH="$DEV_DB" ;;
    PROD) export LP_DB_PATH="$PROD_DB" ;;
  esac
  export LP_STEP_LABEL="$env_name"

  # A missing database is fatal for THIS environment only. Skipping to the next
  # one is deliberate: losing dev must never cost prod its daily refresh, which
  # is the whole reason the old units were separate.
  if [ ! -f "$LP_DB_PATH" ]; then
    log "  SKIP $env_name: $LP_DB_PATH does not exist"
    STEP_FAILURES=$(( STEP_FAILURES + 1 ))
    FAILED_STEPS="$FAILED_STEPS $env_name(no-db)"
    continue
  fi

  log "--- $env_name ($LP_DB_PATH)"
  before=$STEP_FAILURES
  run_step 300 ingest_nfl_adp.py
  run_step 120 nfl_transactions_sync.py
  # Team assignment. The transactions ticker was scheduled from the start but the
  # roster sync never was, so players.team and roster_memberships kept the August
  # preseason snapshot while nfl_transactions recorded every trade: Kirk Cousins
  # read LV for 102 days after the Vikings acquired him. Cheap (one ESPN roster
  # pull per team), so it rides the daily job ahead of the stats it feeds.
  run_step 300 roster_sync.py nfl
  # This season's per-game box scores (2026-10-05: never scheduled, so player_game_logs had
  # no 2026 NFL row and no target share). nflverse rewrites the file weekly; the ingest
  # refetches after 6 h. Season = Sep-Feb; nothing to load Mar-Aug.
  month=$(date +%-m); year=$(date +%Y)
  if [ "$month" -le 2 ]; then season=$(( year - 1 )); else season=$year; fi
  if [ "$month" -ge 9 ] || [ "$month" -le 2 ]; then
    run_step 300 ingest_nfl_weekly_stats.py --year "$season" --all-positions
    # Longest catch, run and completion per game, from play-by-play. After the weekly step: it
    # adds to that step's rows and checks each player's plays against their totals.
    run_step 300 ingest_nfl_longest_plays.py --year "$season"
    # Season totals for the leaderboard. Never scheduled before 2026-12-23, so it served 2025.
    run_step 300 ingest_nfl_season_stats.py --year "$season" --apply
    # Per-game shares (player_game_shares). DEV only: the PROD write needs its own authorization.
    if [ "$env_name" = DEV ]; then
      run_step 300 build_player_game_shares.py --season "$season"
    fi
    # Each player's share of his team's targets, air yards, carries, TDs (player_team_shares).
    run_step 120 build_player_shares.py --league nfl --season "$season"
    # Play-by-play, DEV and PROD: the v2 EPA lock refuses a week whose earlier games have no plays
    # (nfl_lock.assert_inputs_complete, pbp=True), and nothing else ingests it. The load updates the current
    # season in place and fails if the file lost a stored game. nflverse publishes a game's plays overnight,
    # so Monday night's game lands in the Tuesday run, with Wednesday and Thursday as retries before the next lock.
    # --check-finished fails the step if a finished game still has no plays after 30 hours. It gets its own alert
    # line: the unit's alert names no step, and another failing step would hide this one.
    pbp_before=$STEP_FAILURES
    run_step 900 ingest_nfl_pbp_logs.py --year "$season" --check-finished
    if [ "$STEP_FAILURES" -gt "$pbp_before" ]; then
      logger -p daemon.alert -t legendarypicks-alert "$env_name NFL play-by-play load failed; v2 locks stop without it; see $LOG"
    fi
  fi
  # Every NFL prop market a book offered this week has a chart field and a settlement field.
  # Fails the step, and so the job, on a market nobody has mapped.
  run_step 300 audit_nfl_prop_markets.py --since "$(date -d '-7 days' +%F)" --check --allow-empty-offseason
  log "--- $env_name: $(( STEP_FAILURES - before )) step(s) failed"
done

unset LP_STEP_LABEL
log "=== nfl daily done ==="
finish
