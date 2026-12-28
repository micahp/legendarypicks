#!/usr/bin/env python3
"""NBA season rows built from game logs: DNPs and the Cup final must not count."""

import json
import os
import sqlite3
import tempfile
import unittest

import ingest_nba_season_from_logs as ingest
from league_stats import PLAYER_STATS_TABLE_SQL, canonical_player_stats_row

LINE = {"PTS": 20, "REB": 5, "AST": 4, "STL": 1, "BLK": 0, "TO": 2, "MIN": 30.0,
        "3PM": 2, "FGM": 8, "FGA": 15, "FTM": 2, "FTA": 2, "PRA": 29}
DNP = {key: 0 for key in LINE}


class NBASeasonFromLogsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "t.db")
        con = sqlite3.connect(self.path)
        con.execute("CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT)")
        con.execute(PLAYER_STATS_TABLE_SQL)
        con.execute("CREATE TABLE player_game_logs(player_id, league, season, game_id,"
                    " game_date, team, game_type, stats)")
        con.execute("CREATE TABLE nba_schedule(season, season_type, game_date, away_team, home_team)")
        con.executemany("INSERT INTO players VALUES(?,?,?,'nba')",
                        [(1, "Star", "BOS"), (2, "Bench", "SA")])
        con.execute("INSERT INTO nba_schedule VALUES(2027,'CUP','2026-12-11','SA','BOS')")
        logs = [
            (1, "g1", "2026-12-08", "BOS", "REG", LINE),
            (1, "g2", "2026-12-09", "BOS", "REG", dict(LINE, PTS=31)),
            (1, "g3", "2026-12-10", "BOS", "REG", DNP),
            # On the floor, nothing in the box: still a game played.
            (2, "g4", "2026-12-10", "SA", "REG", dict(DNP, MIN=3.0)),
            (1, "cup", "2026-12-11", "BOS", "REG", dict(LINE, PTS=60)),
            (2, "cup", "2026-12-11", "SA", "REG", LINE),
            (1, "pre", "2026-10-05", "BOS", "PRE", dict(LINE, PTS=60)),
        ]
        con.executemany("INSERT INTO player_game_logs VALUES(?,'nba',2027,?,?,?,?,?)",
                        [(*row[:5], json.dumps(row[5])) for row in logs])
        con.commit()
        con.close()

    def tearDown(self):
        self.dir.cleanup()

    def row(self, player_id):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            return canonical_player_stats_row(
                con, player_id=player_id, league="nba", stat_type="season")
        finally:
            con.close()

    def test_games_and_averages(self):
        ingest.main(["--db", self.path, "--apply"])
        star = self.row(1)
        self.assertEqual((star["season"], star["games"], star["pts"]), (2027, 2, 25.5))
        self.assertEqual((star["fgm"], star["fga"], star["fg3m"]), (16, 30, 4))
        self.assertIsNone(star["fg3a"])
        self.assertEqual(self.row(2)["games"], 1)

    def test_a_rerun_replaces_the_season(self):
        ingest.main(["--db", self.path, "--apply"])
        ingest.main(["--db", self.path, "--apply"])
        con = sqlite3.connect(self.path)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM player_stats").fetchone()[0], 2)
        con.close()

    def test_dry_run_writes_nothing(self):
        ingest.main(["--db", self.path])
        self.assertIsNone(self.row(1))

    def test_an_empty_season_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "nothing published"):
            ingest.main(["--db", self.path, "--season", "2020", "--apply"])


if __name__ == "__main__":
    unittest.main()
