#!/usr/bin/env python3
"""Publish NBA regular-season player stats from the per-game logs we hold.

``ingest_nba_logs.py`` keeps ``player_game_logs`` current every six hours on both
databases. Nothing scheduled ever wrote the season row, so the leaderboard kept
serving last season while this season's games were already here. This job adds up
those logs, the same way NCAAF and MLS already do.

What counts as a game: the player has minutes or any other nonzero stat. The logs
also hold an all-zero line for every DNP, and counting those would divide a season
by games nobody played.

The NBA Cup Championship is not a regular-season game, but the logs tag it REG.
``nba_schedule`` publishes it as ``CUP``, so that game is matched there and left out.

Checked against ESPN's published 2025-26 season report before this was written:
per-game values agree to one decimal.

The logs carry no 3-point attempts, so ``fg3a`` stays NULL. ``ts_pct`` stays NULL
for the same reason ``ingest_nba_season_stats.py`` leaves it: nobody published it.

Usage:
  python3 ingest_nba_season_from_logs.py --db <abs path> [--season 2027] [--apply]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from league_stats import publish_player_stats  # noqa: E402

LEAGUE = "nba"
SOURCE = "espn"
GAME_TYPE = "REG"

# our column <- log stats JSON key.
_PER_GAME = {
    "pts": "PTS", "reb": "REB", "ast": "AST", "stl": "STL", "blk": "BLK",
    "tov": "TO", "minutes": "MIN",
}
_TOTALS = {"fgm": "FGM", "fga": "FGA", "fg3m": "3PM", "ftm": "FTM", "fta": "FTA"}


def latest_season(connection: sqlite3.Connection) -> int | None:
    return connection.execute(
        "SELECT MAX(season) FROM player_game_logs WHERE league=? AND game_type=?",
        (LEAGUE, GAME_TYPE),
    ).fetchone()[0]


def cup_final_game_ids(connection: sqlite3.Connection, season: int) -> set[str]:
    """Log game ids of the Cup Championship, matched on its date and two teams."""
    if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nba_schedule'"
    ).fetchone() is None:
        return set()
    finals = connection.execute(
        """SELECT game_date, away_team, home_team FROM nba_schedule
            WHERE season=? AND season_type='CUP'""",
        (season,),
    ).fetchall()
    found = set()
    for final in finals:
        day = dt.date.fromisoformat(final["game_date"])
        # The two publishers can date a late game a day apart.
        window = ((day - dt.timedelta(days=1)).isoformat(),
                  (day + dt.timedelta(days=1)).isoformat())
        teams = {final["away_team"], final["home_team"]}
        games: dict[str, set[str]] = {}
        for row in connection.execute(
            """SELECT DISTINCT game_id, team FROM player_game_logs
                WHERE league=? AND season=? AND game_type=?
                  AND game_date BETWEEN ? AND ?""",
            (LEAGUE, season, GAME_TYPE, *window),
        ):
            games.setdefault(row["game_id"], set()).add(row["team"])
        found.update(game_id for game_id, sides in games.items() if sides == teams)
    return found


def load_rows(connection: sqlite3.Connection, season: int) -> tuple[list[dict], set[str]]:
    """One dict per player who has played, plus the game ids left out."""
    excluded = cup_final_game_ids(connection, season)
    sums: dict[int, dict] = {}
    for row in connection.execute(
        """SELECT l.player_id, l.game_id, l.stats
             FROM player_game_logs l
             JOIN players p ON p.id=l.player_id AND p.league=l.league
            WHERE l.league=? AND l.season=? AND l.game_type=?""",
        (LEAGUE, season, GAME_TYPE),
    ):
        if row["game_id"] in excluded:
            continue
        stats = json.loads(row["stats"]) if row["stats"] else {}
        if not any(stats.get(key) for key in ("MIN", *_TOTALS.values(), *_PER_GAME.values())):
            continue
        player = sums.setdefault(row["player_id"], {"games": 0, "sums": {}})
        player["games"] += 1
        for key in (*_PER_GAME.values(), *_TOTALS.values()):
            if stats.get(key) is not None:
                player["sums"][key] = player["sums"].get(key, 0) + stats[key]
    rows = []
    for player_id, player in sums.items():
        values = {
            column: round(player["sums"][key] / player["games"], 1)
            for column, key in _PER_GAME.items() if key in player["sums"]
        }
        values.update({
            column: int(player["sums"][key])
            for column, key in _TOTALS.items() if key in player["sums"]
        })
        rows.append({"player_id": player_id, "games": player["games"], "values": values})
    return rows, excluded


def publish(db_path: str, season: int, rows: list[dict]) -> None:
    if not os.path.isabs(db_path) or not os.path.isfile(db_path):
        raise RuntimeError("--db must be an absolute path to an existing database")
    if not rows:
        raise RuntimeError(f"no NBA {season} regular-season logs; nothing published")
    connection = sqlite3.connect(db_path, timeout=60)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "DELETE FROM player_stats WHERE league=? AND season=?", (LEAGUE, season))
        for row in rows:
            publish_player_stats(
                connection, player_id=row["player_id"], league=LEAGUE, season=season,
                stat_type="season", source=SOURCE, games=row["games"],
                values=row["values"],
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int,
                        help="season ending year. Default: the newest season with logs")
    parser.add_argument("--db", default=os.environ.get("LP_DB_PATH"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if not args.db:
        raise RuntimeError("--db or LP_DB_PATH is required")

    connection = sqlite3.connect(args.db, timeout=60)
    connection.row_factory = sqlite3.Row
    try:
        season = args.season or latest_season(connection)
        if season is None:
            raise RuntimeError("no NBA regular-season logs in this database")
        rows, excluded = load_rows(connection, season)
    finally:
        connection.close()

    print(f"season={season} players={len(rows)} cup_final_games_left_out={len(excluded)}")
    if not args.apply:
        print("dry_run=ok (pass --apply to publish)")
        return 0
    publish(args.db, season, rows)
    print(f"published={len(rows)} season={season}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
