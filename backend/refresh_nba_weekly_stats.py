#!/usr/bin/env python3
"""Keep NBA weekly lineup scoring fed: read each started game's ESPN summary once, then settle.

Covers this ET week and last week (late corrections to last Sunday's games land on Monday). For each
game that has tipped and is not yet settled, one `espn_client.summary` call per run, through the shared
paced and cached fetcher the game page uses; a completed summary already in `game_summaries` is reused
with no request. A run with no live or just-finished game issues no request at all. After the reads,
every stored contest in those weeks is offered to `finalize`, which stores final standings (and a new
revision when a correction changes a total).

    python refresh_nba_weekly_stats.py            # dry run: lists the games it would read
    python refresh_nba_weekly_stats.py --apply
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import nba_weekly_entries as entries  # noqa: E402
import nba_weekly_stats as stats  # noqa: E402
from nba_weekly_lineups import weekly_window  # noqa: E402

DB = os.environ.get("LP_DB_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")


def weeks(now: datetime):
    today = now.astimezone(ZoneInfo("America/New_York")).date()
    return [weekly_window(today - timedelta(days=7)), weekly_window(today)]


def run(connection, now: datetime, *, apply: bool, fetch_summary=None, recheck_finals: bool = False) -> dict:
    connection.row_factory = sqlite3.Row
    entries.ensure_schema(connection)
    report = {"as_of": now.isoformat(), "weeks": []}
    for starts_at, ends_at in weeks(now):
        week = {"starts_at": starts_at.isoformat()}
        if not apply:
            week["would_read"] = [r["game_id"] for r in stats.games_to_read(
                connection, starts_at, ends_at, now, recheck_finals=recheck_finals)]
        else:
            week["reads"] = stats.refresh_games(connection, starts_at, ends_at, now=now,
                                                fetch_summary=fetch_summary, recheck_finals=recheck_finals)
            cid = entries.contest_id_for(starts_at)
            week["finalize"] = entries.finalize(connection, cid, now)
        report["weeks"].append(week)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--db", default=DB)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--recheck-finals", action="store_true",
                        help="re-read finals past the correction window once (operator correction sweep)")
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    connection = sqlite3.connect(args.db, timeout=30)
    try:
        if args.apply:
            import espn_client as espn
            with espn.batch_pacing():
                report = run(connection, now, apply=True, fetch_summary=espn.summary,
                             recheck_finals=args.recheck_finals)
        else:
            report = run(connection, now, apply=False, recheck_finals=args.recheck_finals)
    finally:
        connection.close()
    print(json.dumps(report, indent=1, default=str))
    failed = sum(w.get("reads", {}).get("failed", 0) for w in report["weeks"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
