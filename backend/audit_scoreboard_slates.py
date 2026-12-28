#!/usr/bin/env python3
"""audit_scoreboard_slates.py -- does each finished day show every game we know of?

Compares, per league and slate day, the games in `scoreboard_snapshots` with the
finals in `team_game_results`, through the same reconcile the board serves. It
reads the database only: no publisher request, no write.

  results   finals usable from team_game_results
  slate     games in scoreboard_snapshots
  before    what the board served when any stored final hid the snapshot
  after     what the board serves now
  missing   games a source expects and neither source can show
  uncaptured  the publisher was never asked about this day while the league played

Exit 1 when a game is missing or a day in season was never captured.

Usage:
  LP_DB_PATH=/abs/picks.dev.db python audit_scoreboard_slates.py [--days 30]
                                                 [--end YYYY-MM-DD] [--verbose]
"""
import argparse
import datetime as dt
import sys

import league_activity
import scoreboard_store
from ingest_scoreboards import BOARD_LEAGUES
from routers.games.scoreboard import (
    _LOCAL_ONLY_LEAGUES, _reconcile_slate, _results_for_day)


def audit_day(league, day):
    results, gaps = _results_for_day(league, day)
    stored = scoreboard_store.read(league, day)
    slate = (stored or {}).get("games") or []
    games, added, missing = _reconcile_slate(league, results, gaps, slate)
    open_games = [str(g["game_id"]) for g in added if g.get("state") != "post"]
    uncaptured = (stored is None and league in BOARD_LEAGUES
                  and league_activity.plays_on(league, day) is not False)
    return {
        "results": len(results), "slate": len(slate),
        "before": len(results) or len(slate), "after": len(games),
        "missing": missing + open_games, "uncaptured": uncaptured,
        "added": [str(g["game_id"]) for g in added] if results else [],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--end", help="last day, default yesterday")
    parser.add_argument("--verbose", action="store_true", help="print every day")
    args = parser.parse_args(argv)
    end = (dt.date.fromisoformat(args.end) if args.end
           else dt.date.today() - dt.timedelta(days=1))
    days = [(end - dt.timedelta(days=n)).isoformat() for n in range(args.days - 1, -1, -1)]

    failed = False
    columns = ("results", "slate", "before", "after")
    print(f"{'league':12}" + "".join(f"{c:>9}" for c in columns) + "  missing  uncaptured")
    for league in sorted(set(BOARD_LEAGUES) | _LOCAL_ONLY_LEAGUES | {"cod"}):
        totals = dict.fromkeys(columns, 0)
        missing, uncaptured = [], []
        for day in days:
            row = audit_day(league, day)
            for column in columns:
                totals[column] += row[column]
            missing += [f"{day}:{game_id}" for game_id in row["missing"]]
            if row["uncaptured"]:
                uncaptured.append(day)
            if args.verbose and (row["after"] or row["missing"]):
                print(f"  {day} {league:8} {row}")
        print(f"{league:12}" + "".join(f"{totals[c]:9}" for c in columns)
              + f"{len(missing):9}{len(uncaptured):12}")
        for item in missing:
            print(f"  MISSING {league} {item}")
        if uncaptured:
            print(f"  UNCAPTURED {league} {', '.join(uncaptured)}")
        failed = failed or bool(missing or uncaptured)
    print(f"checked {days[0]} to {days[-1]}: {'GAPS FOUND' if failed else 'complete'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
