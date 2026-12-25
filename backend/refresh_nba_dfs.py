#!/usr/bin/env python3
"""Keep NBA daily fantasy fed: build upcoming slates, read each started game's ESPN summary once, settle.

0. Fills empty ESPN event ids in `nba_schedule` from the scoreboards already stored (no request); a game
   without one cannot be read.
1. Builds today's and tomorrow's slates if they are not built yet and their first tip is ahead (this
   freezes their pools and salaries; no request).
2. For yesterday's and today's slates (late corrections land the next morning), each game that has
   tipped and is not settled gets one `espn_client.summary` call per run, through the shared paced and
   cached fetcher the game page uses; a completed summary already in `game_summaries` is reused with no
   request. A run with no live or just-finished game issues no request at all.
3. Offers yesterday's and today's slates to `finalize`.

    python refresh_nba_dfs.py            # dry run: lists the games it would read
    python refresh_nba_dfs.py --apply
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import nba_dfs  # noqa: E402
import nba_dfs_entries as entries  # noqa: E402
import nba_weekly_stats as stats  # noqa: E402
from ingest_nba_schedule import fill_espn_ids  # noqa: E402

DB = os.environ.get("LP_DB_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")


def run(connection, now: datetime, *, apply: bool, fetch_summary=None, recheck_finals: bool = False) -> dict:
    connection.row_factory = sqlite3.Row
    entries.ensure_schema(connection)
    today = entries.et_day(now)
    report = {"as_of": now.isoformat(), "built": [], "days": []}
    if apply:
        report["espn_filled"] = fill_espn_ids(connection)
        for day in (today, today + timedelta(days=1)):
            if entries.stored_slate(connection, day) is None and entries.build_slate(connection, day, now):
                report["built"].append(day.isoformat())
    for day in (today - timedelta(days=1), today):
        starts_at, ends_at = nba_dfs.slate_window(day)
        item = {"day": day.isoformat()}
        if not apply:
            item["would_read"] = [r["game_id"] for r in stats.games_to_read(
                connection, starts_at, ends_at, now, recheck_finals=recheck_finals)]
        else:
            item["reads"] = stats.refresh_games(connection, starts_at, ends_at, now=now,
                                                fetch_summary=fetch_summary, recheck_finals=recheck_finals)
            item["finalize"] = entries.finalize(connection, day, now)
        report["days"].append(item)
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
    failed = sum(d.get("reads", {}).get("failed", 0) for d in report["days"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
