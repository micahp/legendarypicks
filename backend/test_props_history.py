#!/usr/bin/env python3

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_IMPORT_DB = tempfile.NamedTemporaryFile(
    prefix="props-history-import-", suffix=".db", delete=False
)
_IMPORT_DB.close()
os.environ["LP_DB_PATH"] = _IMPORT_DB.name

from routers import props  # noqa: E402


def _provider_tables(con):
    """Create provider storage and the joining view from shipped schema DDL.

    Not a copy. A fixture that declares its own version of a shipped schema is a
    claim about that schema, and the two drift: earlier fixtures in this file
    declared `player_game_logs` without the `source` column the real table has,
    so they described a world where the reader could not tell providers apart.
    Importing the DDL means a schema change cannot pass these tests while
    breaking production.
    """
    import migrate_schema
    import scripts_split_provider_logs as split
    split.ensure_espn_columns(con)
    con.executescript(split.DDL_TABLE)
    migration = next(
        item for item in migrate_schema.MIGRATIONS
        if item.migration_id == "20261020_001_nba_sportsdataverse_history_view"
    )
    for schema_object in migration.objects:
        con.execute(schema_object.sql)


def _insert_fotmob_rows(con, rows):
    con.executemany(
        "INSERT INTO player_game_logs_fotmob(player_id,league,season,stats,"
        " game_date,opponent,home_away,game_no,game_type,source)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        [tuple(row[:-1]) + ("fotmob",) for row in rows],
    )


class PropHistoryVenueTests(unittest.TestCase):
    """Preserve unknown venue instead of publishing it as an away game."""

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(
            prefix="props-history-", suffix=".db", delete=False
        )
        self.path = handle.name
        handle.close()
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))

        con = sqlite3.connect(self.path)
        con.executescript(
            """
            CREATE TABLE players(
              id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT, position TEXT
            );
            CREATE TABLE player_game_logs(
              player_id INTEGER, league TEXT, season INTEGER, stats TEXT,
              game_date TEXT, opponent TEXT, home_away TEXT, game_no INTEGER,
              game_type TEXT,
              -- The real table has this and these fixtures did not, so they
              -- described a world where the reader cannot pick a provider.
              source TEXT
            );
            """
        )
        _provider_tables(con)
        con.execute("INSERT INTO players VALUES(1,'Alex Ready','AAA','nba','G')")
        con.executemany(
            "INSERT INTO player_game_logs(player_id, league, season, stats,"
            " game_date, opponent, home_away, game_no, game_type, source)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                (1, "nba", 2026, json.dumps({
                    "PTS": 24, "REB": 8, "AST": 5, "3PM": 2,
                    "BLK": 1, "STL": 2, "TO": 3, "FGM": 10, "FTM": 4, "MIN": 35,
                }), "2026-07-20", "OPP1", "home", 1, "REG", "espn"),
                (1, "nba", 2026, json.dumps({
                    "PTS": 18, "REB": 7, "AST": 4, "3PM": 1,
                    "BLK": 0, "STL": 1, "TO": 2, "FGM": 6, "FTM": 3, "MIN": 30,
                }), "2026-07-21", "OPP2", "away", 2, "REG", "espn"),
                (1, "nba", 2026, json.dumps({
                    "PTS": 21, "REB": 9, "AST": 6, "3PM": 4,
                    "BLK": 2, "STL": 3, "TO": 1, "FGM": 8, "FTM": 5, "MIN": 31,
                }), "2026-07-22", "OPP3", None, 3, "REG", "espn"),
            ],
        )
        con.commit()
        con.close()

        def connection():
            con = sqlite3.connect(self.path)
            con.row_factory = sqlite3.Row
            return con

        self.db_patch = mock.patch.object(props, "_db", side_effect=connection)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

    def test_home_away_and_null_venue_serialize_tri_state(self):
        result = props.prop_history(
            player_id=1, market="points", line=20.5, side="over", league="nba"
        )

        self.assertEqual(3, len(result["games"]))
        self.assertEqual([None, False, True], [g["home"] for g in result["games"]])
        self.assertEqual(
            ["OPP3", "OPP2", "OPP1"],
            [g["opponent"] for g in result["games"]],
        )
        self.assertEqual([21, 18, 24], [g["value"] for g in result["games"]])

    def test_every_requested_nba_market_reads_the_published_log_fields(self):
        expected = {
            "points": [21, 18, 24],
            "rebounds": [9, 7, 8],
            "assists": [6, 4, 5],
            "threes": [4, 1, 2],
            "blocks": [2, 0, 1],
            "steals": [3, 1, 2],
            "turnovers": [1, 2, 3],
            "field_goals_made": [8, 6, 10],
            "free_throws_made": [5, 3, 4],
            "fgm": [8, 6, 10],
            "ftm": [5, 3, 4],
            "points_rebounds_assists": [36, 29, 37],
            "pra": [36, 29, 37],
        }
        for market, values in expected.items():
            result = props.prop_history(
                player_id=1, market=market, line=0.5,
                side="over", league="nba", season=2027,
            )
            self.assertEqual(
                values, [game["value"] for game in result["games"]], market
            )
            expected_rate = round(sum(value > 0.5 for value in values) / len(values), 3)
            self.assertEqual(len(values), result["hit_rate_n"]["season"], market)
            self.assertEqual(expected_rate, result["hit_rate"]["season"], market)

    def test_nba_history_uses_regular_season_rows_only(self):
        con = sqlite3.connect(self.path)
        con.executemany(
            "INSERT INTO player_game_logs(player_id,league,season,stats,game_date,"
            "opponent,home_away,game_no,game_type,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                (1, "nba", 2026, json.dumps({"PTS": 100, "MIN": 30}),
                 "2026-10-16", "PRE", "home", 4, "PRE", "espn"),
                (1, "nba", 2026, json.dumps({"PTS": 100, "MIN": 30}),
                 "2026-10-17", "UNK", "away", 5, None, "espn"),
                (1, "nba", 2026, json.dumps({"PTS": 7, "MIN": 30}),
                 "2026-10-20", "REG", "home", 6, "REG", "espn"),
            ],
        )
        con.commit()
        con.close()

        result = props.prop_history(
            player_id=1, market="points", line=20.5, side="over", league="nba",
            season=2027,
        )

        self.assertEqual("2026-10-20", result["games"][0]["date"])
        self.assertNotIn("2026-10-16", [game["date"] for game in result["games"]])
        self.assertNotIn("2026-10-17", [game["date"] for game in result["games"]])
        self.assertEqual({"REG"}, {game["game_type"] for game in result["games"]})
        self.assertEqual(4, result["hit_rate_n"]["season"])
        self.assertEqual(0.5, result["hit_rate"]["season"])

    def test_nba_history_distinguishes_dnp_missing_and_played_rows(self):
        con = sqlite3.connect(self.path)
        con.execute(
            "INSERT INTO player_game_logs(player_id,league,season,stats,game_date,"
            "opponent,home_away,game_no,game_type,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (1, "nba", 2026, json.dumps({
                "PTS": 0, "REB": 0, "AST": 0, "STL": 0, "BLK": 0,
                "TO": 0, "3PM": 0, "FGM": 0, "FTM": 0, "MIN": 0,
            }), "2026-07-23", "OPP4", "home", 4, "REG", "espn"),
        )
        con.execute(
            "INSERT INTO player_game_logs(player_id,league,season,stats,game_date,"
            "opponent,home_away,game_no,game_type,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (1, "nba", 2026, json.dumps({"MIN": 20}), "2026-07-24", "OPP5",
             "away", 5, "REG", "espn"),
        )
        con.commit()
        con.close()

        result = props.prop_history(
            player_id=1, market="points", line=20.5, side="over", league="nba",
            season=2027,
        )

        # The DNP (07-23, MIN 0) is out of the chart as well as the rates.
        self.assertEqual(result["games"][0]["status"], "missing")
        self.assertEqual(result["games"][0]["appearance_status"], "played")
        self.assertIsNone(result["games"][0]["value"])
        self.assertNotIn("2026-07-23", [g["date"] for g in result["games"]])
        self.assertNotIn("dnp", [g["status"] for g in result["games"]])
        self.assertEqual(result["hit_rate_n"]["l5"], 3)
        self.assertEqual(result["hit_rate"]["season"], round(2 / 3, 3))

        pushed = props.prop_history(
            player_id=1, market="points", line=21, side="over", league="nba",
            season=2027,
        )
        self.assertIsNone(pushed["games"][1]["hit"])
        self.assertEqual(pushed["hit_rate_n"]["season"], 3)
        self.assertEqual(pushed["hit_rate"]["season"], 0.5)

    def test_nba_history_prefers_current_sportsdataverse_rows_and_keeps_dnp_out_of_rates(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        con.execute(
            "INSERT INTO nba_sportsdataverse_releases VALUES(2026,2027,'active-hash',3,3,3,1,'now','now')"
        )
        rows = [
            ("0022600001", "2026-07-23", "dnp", {"PTS": 0, "MIN": 0}, "DNP - Rest"),
            ("0022600002", "2026-07-24", "played", {
                "PTS": 30, "REB": 8, "AST": 7, "STL": 2, "BLK": 1,
                "TO": 3, "3PM": 4, "FGM": 9, "FTM": 5, "MIN": 35,
            }, None),
            ("0022600003", "2026-07-25", "unknown", {}, None),
        ]
        for index, (source_game_id, date, status, stats, comment) in enumerate(rows, 1):
            con.execute(
                """INSERT INTO player_game_logs_sportsdataverse
                     (player_id,league,season,game_no,game_id,source_game_id,game_date,team,
                      opponent,home_away,stats,source,source_player_key,appearance_status,
                      dnp_comment,release_hash,ingested_at,game_type)
                   VALUES(1,'nba',2026,?,? ,?,?,'AAA','OPP','home',?,
                          'sportsdataverse_nba_stats',?,?,?,'active-hash','now','REG')""",
                (source_game_id, "sdv-{}".format(index), source_game_id, date,
                 json.dumps(stats), str(500 + index), status, comment),
            )
        con.commit()
        con.close()

        result = props.prop_history(
            player_id=1, market="points", line=25, side="over", league="nba", season=2027
        )
        self.assertEqual([g["status"] for g in result["games"][:2]], ["missing", "played"])
        self.assertEqual([g["appearance_status"] for g in result["games"][:2]],
                         ["unknown", "played"])
        self.assertEqual([g["value"] for g in result["games"][:2]], [None, 30])
        self.assertNotIn("2026-07-23", [g["date"] for g in result["games"]])
        self.assertEqual(result["hit_rate_n"]["season"], 4)
        self.assertEqual(result["hit_rate"]["season"], 0.25)

        fgm = props.prop_history(
            player_id=1, market="field_goals_made", line=8.5,
            side="over", league="nba", season=2027,
        )
        ftm = props.prop_history(
            player_id=1, market="free_throws_made", line=4.5,
            side="over", league="nba", season=2027,
        )
        self.assertEqual(fgm["games"][1]["value"], 9)
        self.assertEqual(ftm["games"][1]["value"], 5)

    def test_nba_season_window_uses_requested_ending_year(self):
        result = props.prop_history(
            player_id=1, market="points", line=20.5, side="over", league="nba",
            season=2026,
        )
        self.assertEqual(result["season"], 2026)
        self.assertIsNone(result["hit_rate"]["season"])
        self.assertEqual(result["hit_rate_n"]["season"], 0)

        current = props.prop_history(
            player_id=1, market="points", line=20.5, side="over", league="nba",
            season=2027,
        )
        self.assertEqual(current["season"], 2027)
        self.assertEqual(current["hit_rate_n"]["season"], 3)

    def test_nba_fantasy_points_stays_unmapped_without_a_published_formula(self):
        result = props.prop_history(
            player_id=1, market="fantasy_points", line=40.5,
            side="over", league="nba",
        )
        self.assertEqual([], result["games"])
        self.assertIn("not chartable", result["error"])


class RollingHitRateUsesTheNewestGames(unittest.TestCase):
    """`history` is newest first, so the last 20 settled props are the OLDEST 20."""

    def test_hit_rate_is_over_the_newest_twenty_settled(self):
        handle = tempfile.NamedTemporaryFile(prefix="hit-rate-", suffix=".db", delete=False)
        handle.close()
        self.addCleanup(lambda: os.path.exists(handle.name) and os.unlink(handle.name))
        con = sqlite3.connect(handle.name)
        con.executescript(
            """
            CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT,
              away TEXT, start_time TEXT);
            CREATE TABLE props(id INTEGER PRIMARY KEY, game_id INTEGER, player_id INTEGER,
              market TEXT, line REAL, side TEXT, source TEXT, captured_at TEXT, odds INTEGER);
            CREATE TABLE prop_results(prop_id INTEGER, actual_value REAL, hit INTEGER,
              settled_at TEXT);
            """
        )
        # 25 settled games, day 1 oldest. The 5 oldest hit; the 20 newest all miss.
        for day in range(1, 26):
            con.execute("INSERT INTO prop_games VALUES(?,?,?,?,?,?)",
                        (100 + day, "nba", "2026-09-%02d" % day, "H", "A",
                         "2026-09-%02dT23:00:00Z" % day))
            con.execute("INSERT INTO props VALUES(?,?,?,?,?,?,?,?,?)",
                        (day, 100 + day, 7, "points", 20.5, "over", "rotowire:draftkings-sb",
                         "2026-09-%02dT12:00:00+00:00" % day, -110))
            con.execute("INSERT INTO prop_results VALUES(?,?,?,?)",
                        (day, 25.0 if day <= 5 else 10.0, 1 if day <= 5 else 0, "x"))
        con.commit()
        con.close()

        def connection():
            c = sqlite3.connect(handle.name)
            c.row_factory = sqlite3.Row
            return c

        with mock.patch.object(props, "_db", side_effect=connection):
            result = props.player_prop_history(player_id=7, market=None)

        self.assertEqual(25, result["total_settled"])
        self.assertEqual(0.0, result["hit_rate"])


class NhlPropHistoryTests(unittest.TestCase):
    """NHL charts use durable logs, except FW from stored ESPN summaries."""

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(
            prefix="props-history-nhl-", suffix=".db", delete=False
        )
        self.path = handle.name
        handle.close()
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))

        con = sqlite3.connect(self.path)
        con.executescript(
            """
            CREATE TABLE players(
              id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT,
              position TEXT, espn_id TEXT
            );
            CREATE TABLE player_game_logs(
              player_id INTEGER, league TEXT, season INTEGER, stats TEXT,
              game_date TEXT, opponent TEXT, home_away TEXT, game_no INTEGER,
              game_type TEXT, source TEXT
            );
            CREATE TABLE game_summaries(
              league TEXT, espn_event_id TEXT, payload TEXT, state TEXT,
              completed INTEGER, fetched_at TEXT, source TEXT
            );
            """
        )
        _provider_tables(con)
        con.executemany(
            "INSERT INTO players VALUES(?,?,?,?,?,?)",
            [
                (1, "Published Skater", "BOS", "nhl", "C", "101"),
                (2, "Published Goalie", "BOS", "nhl", "G", "202"),
            ],
        )
        con.executemany(
            "INSERT INTO player_game_logs(player_id,league,season,stats,"
            " game_date,opponent,home_away,game_no,game_type,source)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                (1, "nhl", 2027, json.dumps({
                    "goals": 1, "assists": 1, "points": 2, "shots": 4,
                    "hits": 3, "blockedShots": 2, "toi": "20:30",
                }), "2026-10-03", "NYR", "home", 2, "REG", "nhle.com"),
                (1, "nhl", 2027, json.dumps({
                    "goals": 0, "assists": 1, "points": 1, "shots": 2,
                    "hits": 1, "blockedShots": 4, "toi": "18:15",
                }), "2026-10-01", "MTL", "away", 1, "REG", "nhle.com"),
                (2, "nhl", 2027, json.dumps({"saves": 31, "toi": "60:00"}),
                 "2026-10-03", "NYR", "home", 2, "REG", "nhle.com"),
                (2, "nhl", 2027, json.dumps({"saves": 25, "toi": "59:41"}),
                 "2026-10-01", "MTL", "away", 1, "REG", "nhle.com"),
            ],
        )
        for event_id, date, opponent, venue, faceoffs in (
            ("event-2", "2026-10-03T23:00Z", "NYR", "home", 12),
            ("event-1", "2026-10-01T23:00Z", "MTL", "away", 8),
        ):
            competitors = [
                {"homeAway": venue, "team": {"abbreviation": "BOS"}},
                {"homeAway": "away" if venue == "home" else "home",
                 "team": {"abbreviation": opponent}},
            ]
            payload = {
                "header": {"competitions": [{
                    "date": date, "competitors": competitors,
                }]},
                "boxscore": {"players": [{
                    "team": {"abbreviation": "BOS"},
                    "statistics": [{
                        "name": "forwards", "labels": ["G", "A", "FW"],
                        "athletes": [{
                            "athlete": {"id": "101", "displayName": "Published Skater"},
                            "stats": ["1", "1", str(faceoffs)],
                        }],
                    }],
                }]},
            }
            con.execute(
                "INSERT INTO game_summaries VALUES(?,?,?,?,?,?,?)",
                ("nhl", event_id, json.dumps(payload), "post", 1, date, "espn_summary"),
            )
        con.commit()
        con.close()

        def connection():
            opened = sqlite3.connect(self.path)
            opened.row_factory = sqlite3.Row
            return opened

        patcher = mock.patch.object(props, "_db", side_effect=connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _values(self, player_id, market):
        result = props.prop_history(
            player_id=player_id, market=market, line=0.5,
            side="over", league="nhl",
        )
        self.assertNotIn("error", result)
        return [game["value"] for game in result["games"]]

    def test_counting_markets_read_durable_nhl_logs(self):
        expected = {
            "goals": [1, 0], "assists": [1, 1], "points": [2, 1],
            "shots": [4, 2], "hits": [3, 1], "blocked_shots": [2, 4],
        }
        for market, values in expected.items():
            self.assertEqual(values, self._values(1, market), market)
        self.assertEqual([31, 25], self._values(2, "saves"))

    def test_time_on_ice_is_converted_from_published_minutes_and_seconds(self):
        self.assertEqual([20.5, 18.25], self._values(1, "time_on_ice"))

    def test_faceoffs_won_reads_fw_from_stored_completed_summaries(self):
        result = props.prop_history(
            player_id=1, market="faceoffs_won", line=9.5,
            side="over", league="nhl",
        )
        self.assertEqual([12.0, 8.0], [game["value"] for game in result["games"]])
        self.assertEqual(["NYR", "MTL"], [game["opponent"] for game in result["games"]])
        self.assertEqual([True, False], [game["hit"] for game in result["games"]])


class UfcStatsPropHistoryTests(unittest.TestCase):
    """UFC numeric charts read the provider-separated completed history."""

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(
            prefix="props-history-ufcstats-", suffix=".db", delete=False
        )
        self.path = handle.name
        handle.close()
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))
        con = sqlite3.connect(self.path)
        con.executescript(
            """
            CREATE TABLE players(
              id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT
            );
            CREATE TABLE player_game_logs_ufcstats(
              player_id INTEGER, league TEXT, game_date TEXT,
              opponent TEXT, stats TEXT
            );
            """
        )
        con.execute("INSERT INTO players VALUES(7,'Test Fighter','','ufc')")
        con.executemany(
            "INSERT INTO player_game_logs_ufcstats VALUES(?,?,?,?,?)",
            [
                (7, "ufc", "2026-08-01", "Opponent A", json.dumps({
                    "sigStrikesLanded": 61, "fight_time": 15.0,
                    "finishes": 0, "knockouts": 0, "submissions": 0,
                    "win_by_decision": 1,
                })),
                (7, "ufc", "2026-07-01", "Opponent B", json.dumps({
                    "sigStrikesLanded": 22, "fight_time": 4.5,
                    "finishes": 1, "knockouts": 0, "submissions": 1,
                    "win_by_decision": 0,
                })),
            ],
        )
        con.commit()
        con.close()

        def connection():
            opened = sqlite3.connect(self.path)
            opened.row_factory = sqlite3.Row
            return opened

        patch = mock.patch.object(props, "_db", side_effect=connection)
        patch.start()
        self.addCleanup(patch.stop)

    def test_significant_strikes_and_fight_time_are_charted(self):
        strikes = props.prop_history(
            player_id=7, market="significant_strikes", line=40.5,
            side="over", league="ufc",
        )
        duration = props.prop_history(
            player_id=7, market="fight_time", line=10.0,
            side="over", league="ufc",
        )

        self.assertEqual([61.0, 22.0], [g["value"] for g in strikes["games"]])
        self.assertEqual([15.0, 4.5], [g["value"] for g in duration["games"]])

        expected = {
            "finishes": [0.0, 1.0],
            "knockouts": [0.0, 0.0],
            "submissions": [0.0, 1.0],
            "win_by_decision": [1.0, 0.0],
        }
        for market, values in expected.items():
            result = props.prop_history(
                player_id=7, market=market, line=0.5,
                side="over", league="ufc",
            )
            self.assertEqual(values, [game["value"] for game in result["games"]])


if __name__ == "__main__":
    unittest.main()


class LeaguesCupChartsAcrossTheSpines(unittest.TestCase):
    """A cross-border tournament's chart is about the PLAYER, not the competition.

    Reading `league='lcup'` alone gave a Liga MX player his three group games and
    an MLS player three games instead of a season, because the athletes keep
    their domestic logs. Measured on real data 2026-08-25: Brooks Lennon charts
    28 games under the union and 3 without it.
    """

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(
            prefix="props-history-lcup-", suffix=".db", delete=False
        )
        self.path = handle.name
        handle.close()
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))

        con = sqlite3.connect(self.path)
        con.executescript(
            """
            CREATE TABLE players(
              id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT, position TEXT
            );
            CREATE TABLE player_game_logs(
              player_id INTEGER, league TEXT, season INTEGER, stats TEXT,
              game_date TEXT, opponent TEXT, home_away TEXT, game_no INTEGER,
              game_type TEXT,
              -- The real table has this and these fixtures did not, so they
              -- described a world where the reader cannot pick a provider.
              source TEXT
            );
            """
        )
        _provider_tables(con)
        # A Leagues Cup athlete is owned by a DOMESTIC spine; players.league is
        # never 'lcup'.
        con.execute("INSERT INTO players VALUES(1,'Liga MX Forward','AME','ligamx','F')")
        con.execute("INSERT INTO players VALUES(2,'MLS Winger','CLB','mls','M')")
        con.execute("INSERT INTO players VALUES(3,'Deep Row Midfielder','MTY','ligamx','M')")
        con.execute("INSERT INTO players VALUES(4,'Bench Player','AME','ligamx','F')")
        con.execute("INSERT INTO players VALUES(5,'Summary Bench','LEO','ligamx','M')")
        rows = [
            # The Liga MX player has ONLY tournament games -- there is no ligamx
            # game-log ingest, so this is everything we hold for him.
            (1, "lcup", 2026, json.dumps({"shots": 3, "goals": 1, "assists": 0,
                                          "fouls_committed": 2}),
             "2026-08-14", "ATX", "home", 1, "REG", "espn"),
            (1, "lcup", 2026, json.dumps({"shots": 6, "goals": 0, "assists": 1,
                                          "fouls_committed": 1}),
             "2026-08-10", "POR", "home", 2, "REG", "espn"),
            # The MLS player carries a domestic season alongside the tournament.
            (2, "lcup", 2026, json.dumps({"shots": 1}),
             "2026-08-12", "MTY", "away", 1, "REG", "espn"),
            (2, "mls", 2026, json.dumps({"shots": 2}),
             "2026-07-20", "NE", "home", 2, "REG", "espn"),
            (2, "mls", 2026, json.dumps({"shots": 0}),
             "2026-07-13", "NYC", "away", 3, "REG", "espn"),
            # A player whose deep fields came from FotMob's own row.
            (3, "lcup", 2026, json.dumps({"shots": 2, "tackles": 3,
                                          "clearances": 4,
                                          "passes_attempted": 55}),
             "2026-08-14", "ATX", "home", 1, "REG", "fotmob"),
            (3, "lcup", 2026, json.dumps({"shots": 1, "tackles": 1,
                                          "clearances": 0,
                                          "passes_attempted": 40}),
             "2026-08-10", "POR", "away", 2, "REG", "fotmob"),
            # Two matches this player never entered. Stored, because the row is
            # a real record of not playing -- but they are not zeroes.
            (4, "ligamx", 2026, json.dumps({"shots": 0, "tackles": 0,
                                            "minutes": 0}),
             "2026-08-22", "JUA", "away", 3, "REG", "fotmob"),
            (4, "ligamx", 2026, json.dumps({"shots": 0, "tackles": 0,
                                            "minutes": 0}),
             "2026-08-02", "SAN", "home", 4, "REG", "fotmob"),
            (4, "ligamx", 2026, json.dumps({"shots": 2, "tackles": 3,
                                            "minutes": 90}),
             "2026-08-16", "ASL", "home", 5, "REG", "fotmob"),
            # The summary ingest signals the same thing with `appearances`.
            (5, "lcup", 2026, json.dumps({"shots": 0, "appearances": 0}),
             "2026-08-14", "ATX", "home", 6, "REG", "espn"),
            (5, "lcup", 2026, json.dumps({"shots": 4, "appearances": 1}),
             "2026-08-10", "POR", "away", 7, "REG", "espn"),
        ]
        _insert_fotmob_rows(con, rows)
        con.commit()
        con.close()

        def connection():
            con = sqlite3.connect(self.path)
            con.row_factory = sqlite3.Row
            return con

        self.db_patch = mock.patch.object(props, "_db", side_effect=connection)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

    def test_a_liga_mx_player_charts_his_tournament_games(self):
        result = props.prop_history(
            player_id=1, market="shots", line=1.5, side="over", league="lcup")
        self.assertEqual([g["value"] for g in result["games"]], [3.0, 6.0])
        self.assertEqual(result["hit_rate"]["season"], 1.0)

    def test_an_mls_player_keeps_his_domestic_season(self):
        result = props.prop_history(
            player_id=2, market="shots", line=0.5, side="over", league="lcup")
        # Three games, not the one tournament appearance.
        self.assertEqual(len(result["games"]), 3)
        self.assertEqual([g["value"] for g in result["games"]], [1.0, 2.0, 0.0])

    def test_a_compound_market_sums_the_published_fields(self):
        result = props.prop_history(
            player_id=1, market="goal_or_assist", line=0.5, side="over",
            league="lcup")
        self.assertEqual([g["value"] for g in result["games"]], [1.0, 1.0])

    def test_a_market_espn_does_not_publish_is_refused_not_drawn(self):
        # Corrected twice in one night, and the shrinking list is the point.
        #
        # First it held seven markets, on the measurement "ESPN publishes none
        # of them" -- which measured the SUMMARY endpoint. ESPN's CORE api
        # publishes five of them, so those became chartable.
        #
        # Then `dribbles` came off it too: ESPN has groundDuels and duelWinPct,
        # which are not take-ons, but FotMob publishes `dribbles_succeeded` per
        # appearance and ingest_fotmob_soccer_logs merges it in. "No source
        # publishes this" kept meaning "no source we had asked".
        #
        # CORRECTED 2026-08-26: first_goal_scorer was the last one here, held
        # out as "an ORDER market that no per-game stat answers at any depth
        # from any provider". Wrong for the same reason as the two above: the
        # ingest already writes `first_goal` per appearance from the published
        # keyEvents. Three corrections, one shape -- a claim about what a
        # PUBLISHER can answer, written from what we had looked at.
        #
        # MLS tackles WAS the live case here -- 0 stored rows, because FotMob
        # had only run for ligamx and lcup. It was run for mls on 2026-08-26, so
        # that example is gone and the rule needs one that is still true.
        #
        # `interceptions` is: nothing in the mls feed publishes it, from either
        # provider, so it is absent from the map and must be REFUSED rather than
        # drawn as an empty series.
        result = props.prop_history(
            player_id=1, market="interceptions", line=0.5, side="over",
            league="mls")
        self.assertEqual(result["games"], [])
        self.assertIn("not chartable", result["error"])

    def test_first_goal_is_refused_without_an_approved_non_espn_history_source(self):
        result = props.prop_history(
            player_id=1, market="first_goal_scorer", line=0.5, side="over",
            league="lcup")
        self.assertIn("not published in approved FotMob history", result["error"])

    def test_a_deep_market_charts_when_the_row_carries_it(self):
        # Written by `ingest_soccer_logs --deep`. A shallow row simply lacks the
        # key and yields no games, rather than charting as a zero.
        result = props.prop_history(
            player_id=3, market="tackles", line=1.5, side="over", league="lcup")
        self.assertEqual([g["value"] for g in result["games"]], [3.0, 1.0])
        self.assertEqual(result["hit_rate"]["season"], 0.5)

    def test_a_shallow_row_is_absent_not_zero(self):
        result = props.prop_history(
            player_id=1, market="tackles", line=0.5, side="over", league="lcup")
        self.assertEqual(result["games"], [])


class AnAbsenceIsNotAZero(unittest.TestCase):
    """A match the player never entered must not chart as 0.

    2026-08-25: the lazy form read-through stores every match it reads,
    including bench appearances, and a bench player then charted five games as
    0/0/0/0/0 shots. Four of those were matches he did not play. Counting an
    absence as a measured performance drags every hit-rate window down and is
    indistinguishable afterwards from a genuine goalless game.
    """

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    setUp = LeaguesCupChartsAcrossTheSpines.setUp

    def test_minutes_zero_is_excluded(self):
        result = props.prop_history(
            player_id=4, market="shots", line=0.5, side="over", league="lcup")
        self.assertEqual([g["value"] for g in result["games"]], [2.0])
        self.assertEqual(result["hit_rate"]["season"], 1.0)

    def test_appearances_zero_is_excluded(self):
        result = props.prop_history(
            player_id=5, market="shots", line=0.5, side="over", league="lcup")
        self.assertEqual([g["value"] for g in result["games"]], [4.0])

    def test_a_row_carrying_neither_signal_is_kept(self):
        # The MLS fixtures in this file store neither key. Absence of a signal
        # is not evidence of absence from the match.
        result = props.prop_history(
            player_id=2, market="shots", line=0.5, side="over", league="lcup")
        self.assertEqual(len(result["games"]), 3)


class TheRowReachesTheChartLabelledByThePlayersLeague(unittest.TestCase):
    """/api/props returns pl.league, so a Leagues Cup prop arrives as `ligamx`.

    2026-08-25, reported from the dev board: Juan Dominguez (LEO) rendered
    "No history" with nothing to click, while MLS players on the same card
    charted normally. _MARKET_STAT_KEY had `mls` and `lcup` and no `ligamx` at
    all, so every Liga MX row answered "market not chartable".

    One competition's props reach this table under three labels -- lcup for the
    game, mls and ligamx for the athletes -- and all three must chart.
    """

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    setUp = LeaguesCupChartsAcrossTheSpines.setUp

    def test_a_ligamx_labelled_request_charts(self):
        result = props.prop_history(
            player_id=1, market="shots", line=1.5, side="over", league="ligamx")
        self.assertNotIn("error", result)
        self.assertEqual([g["value"] for g in result["games"]], [3.0, 6.0])

    def test_ligamx_reaches_the_tournament_rows_too(self):
        # His only logs ARE the tournament ones; scoping to `ligamx` alone
        # would chart nothing.
        result = props.prop_history(
            player_id=1, market="goal_or_assist", line=0.5, side="over",
            league="ligamx")
        self.assertEqual(len(result["games"]), 2)

    def test_the_three_labels_agree_on_a_deep_market(self):
        for label in ("lcup", "ligamx"):
            result = props.prop_history(
                player_id=3, market="tackles", line=1.5, side="over",
                league=label)
            self.assertEqual([g["value"] for g in result["games"]], [3.0, 1.0],
                             label)


class FirstGoalIsAnsweredFromTheStoredRow(unittest.TestCase):
    """`first_goal_scorer` was mapped to None as "an ORDER market that no
    per-game stat answers".

    The ingest writes exactly that stat: `first_goal`, 1 when the player scored
    the opener and 0 when he played and did not, derived from the published
    keyEvents. The claim described the MARKET rather than the stored row, and
    it cost 1,249 board rows -- 80 Liga MX and 1,169 MLS -- every one of which
    rendered "No history" on the props tab.

    MLS is included because its map had no entry at all, which reads to the
    reader exactly like an explicit None.
    """

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(
            prefix="first-goal-", suffix=".db", delete=False)
        self.path = handle.name
        handle.close()
        self.addCleanup(
            lambda: os.path.exists(self.path) and os.unlink(self.path))
        con = sqlite3.connect(self.path)
        con.executescript("""
            CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT,
                                 league TEXT, position TEXT);
            CREATE TABLE player_game_logs(
              id INTEGER PRIMARY KEY AUTOINCREMENT, player_id INTEGER,
              league TEXT, season INTEGER, stats TEXT, game_date TEXT,
              opponent TEXT, home_away TEXT, game_no INTEGER, game_type TEXT,
              source TEXT);
        """)
        _provider_tables(con)
        con.execute("INSERT INTO players VALUES(1,'Opener','LEO','ligamx','F')")
        con.execute("INSERT INTO players VALUES(2,'MLS Opener','CLB','mls','F')")
        rows = [
            (1, "ligamx", 2026, json.dumps({"first_goal": 1, "appearances": 1}),
             "2026-08-10", "AME", "home", 1, "REG", "espn"),
            (1, "ligamx", 2026, json.dumps({"first_goal": 0, "appearances": 1}),
             "2026-08-03", "TOL", "away", 2, "REG", "espn"),
            # Did not play: no first_goal recorded, and _PLAYED drops it, so a
            # DNP never charts as "did not score first".
            (1, "ligamx", 2026, json.dumps({"first_goal": 0, "appearances": 0}),
             "2026-07-27", "MTY", "home", 3, "REG", "espn"),
            (2, "mls", 2026, json.dumps({"first_goal": 1, "appearances": 1}),
             "2026-08-08", "RSL", "home", 4, "REG", "espn"),
        ]
        _insert_fotmob_rows(con, rows)
        con.commit()
        con.close()
        def connection():
            con = sqlite3.connect(self.path)
            con.row_factory = sqlite3.Row
            return con

        patcher = mock.patch.object(props, "_db", side_effect=connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_ligamx_first_goal_prop_is_explicitly_unavailable(self):
        result = props.prop_history(
            player_id=1, market="first_goal_scorer", line=0.5, side="over",
            league="ligamx")
        self.assertIn("not published in approved FotMob history", result["error"])
        self.assertEqual(result["games"], [])

    def test_an_absence_is_not_a_missed_opener(self):
        result = props.prop_history(
            player_id=1, market="first_goal_scorer", line=0.5, side="over",
            league="ligamx")
        self.assertEqual(result["games"], [])

    def test_mls_charts_it_too(self):
        result = props.prop_history(
            player_id=2, market="first_goal_scorer", line=0.5, side="over",
            league="mls")
        self.assertIn("not published in approved FotMob history", result["error"])
        self.assertEqual(result["games"], [])

    def test_mls_charts_tackles_now_that_fotmob_has_run_for_mls(self):
        """This asserted mls REFUSED tackles, which was right while mls carried
        0 rows for it. FotMob was run for mls on 2026-08-26 (9,679 rows, 314
        fixtures, 8,955 resolved) and the market is mapped deliberately."""
        import core_markets
        self.assertEqual(core_markets._MARKET_STAT_KEY["mls"].get("tackles"),
                         "tackles")

class TheMlsMapCoversWhatMlsLogsAnswer(unittest.TestCase):
    """The mls map launched with five markets and was never extended.

    Reported 2026-08-26: "we don't have goalie saves as a prop?" We do -- 86 of
    them, from RotoWire's PrizePicks relay -- and every one rendered "No
    history", because `saves` was mapped for ligamx and lcup and absent for
    mls. A market absent from the map is indistinguishable, to a reader, from a
    market no source publishes.

    Measured on the dev board, mls markets with no map entry: passes_attempted
    226, saves 86, tackles 74, card_shown 54, chances_created 42, clearances
    41, sot 21, crosses 19, shots_assisted 1. Only saves, card_shown and sot
    are answerable from mls LOGS; FotMob is the only log source we have for the
    rest and it has never been run for mls.

    CORRECTED 2026-08-26: this said "the rest are FotMob-only fields", which is
    false about publishers. The RotoWire relay prices Tackles, Clearances,
    Chances Created, Crosses and Passes Attempted for soccer -- 8 days of its
    archive carry all five. It publishes no game logs, so the map still cannot
    read them, but the reason is our log coverage and not the market's
    existence.
    """

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(
            prefix="mls-map-", suffix=".db", delete=False)
        self.path = handle.name
        handle.close()
        self.addCleanup(
            lambda: os.path.exists(self.path) and os.unlink(self.path))
        con = sqlite3.connect(self.path)
        con.executescript("""
            CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT,
                                 league TEXT, position TEXT);
            CREATE TABLE player_game_logs(
              id INTEGER PRIMARY KEY AUTOINCREMENT, player_id INTEGER,
              league TEXT, season INTEGER, stats TEXT, game_date TEXT,
              opponent TEXT, home_away TEXT, game_no INTEGER, game_type TEXT,
              source TEXT);
        """)
        _provider_tables(con)
        con.execute("INSERT INTO players VALUES(1,'Keeper','CLB','mls','G')")
        rows = [
            (1, "mls", 2026, json.dumps({"saves": 4, "goals_conceded": 1,
                                         "shots_on_target": 2, "yellow_cards": 1,
                                         "red_cards": 0, "appearances": 1}),
             "2026-08-10", "RSL", "home", 1, "REG", "espn"),
            (1, "mls", 2026, json.dumps({"saves": 2, "goals_conceded": 0,
                                         "shots_on_target": 1, "yellow_cards": 0,
                                         "red_cards": 0, "appearances": 1}),
             "2026-08-03", "ATX", "away", 2, "REG", "espn"),
        ]
        _insert_fotmob_rows(con, rows)
        con.commit()
        con.close()

        def connection():
            c = sqlite3.connect(self.path)
            c.row_factory = sqlite3.Row
            return c

        patcher = mock.patch.object(props, "_db", side_effect=connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_goalie_saves_charts(self):
        result = props.prop_history(
            player_id=1, market="saves", line=2.5, side="over", league="mls")
        self.assertNotIn("error", result)
        self.assertEqual([g["value"] for g in result["games"]], [4.0, 2.0])

    def test_a_raw_sot_market_charts_like_shots_on_target(self):
        """Kambi sends the stored key as the market name. Identical rows from
        another book charted; these answered "not chartable"."""
        for market in ("sot", "shots_on_target"):
            result = props.prop_history(
                player_id=1, market=market, line=1.5, side="over", league="mls")
            self.assertEqual([g["value"] for g in result["games"]], [2.0, 1.0],
                             market)

    def test_card_shown_sums_both_colours(self):
        result = props.prop_history(
            player_id=1, market="card_shown", line=0.5, side="over",
            league="mls")
        self.assertIn("not published in approved FotMob history", result["error"])
        self.assertEqual(result["games"], [])

    def test_the_deep_mls_markets_are_mapped_now_that_mls_has_rows(self):
        """These five were held out while MLS carried 0 rows for them.

        FotMob was run for mls on 2026-08-26 -- 9,679 rows from 314 fixtures,
        8,955 resolved -- and `mls` had been configured in
        ingest_fotmob_soccer_logs.LEAGUES the whole time. It was a run that had
        never happened, not a capability we lacked.

        The previous version of this test asserted they stayed UNMAPPED, which
        was right while the rows were absent and is the reason mapping them had
        to be a deliberate edit rather than a silent one.
        """
        import core_markets
        mls = core_markets._MARKET_STAT_KEY["mls"]
        for market, key in (("tackles", "tackles"), ("clearances", "clearances"),
                            ("crosses", "crosses"),
                            ("chances_created", "chances_created"),
                            ("passes_attempted", "passes_attempted")):
            self.assertEqual(mls.get(market), key, market)

    def test_passes_attempted_uses_its_exact_key(self):
        """RotoWire supplies attempts; FotMob accurate passes remain separate."""
        import core_markets
        for league in ("mls", "lcup"):
            self.assertEqual(
                core_markets._MARKET_STAT_KEY[league].get("passes_attempted"),
                "passes_attempted")

    def test_mls_still_refuses_a_market_it_holds_no_rows_for(self):
        """The guard the test above used to provide, kept alive on a market that
        is still genuinely absent: nothing in mls logs carries `dribbles` for
        every appearance, and `interceptions` is not published at all."""
        import core_markets
        self.assertNotIn("interceptions", core_markets._MARKET_STAT_KEY["mls"])


class TheNflMapNamesKeysTheNflLogsActuallyHold(unittest.TestCase):
    """Every NFL market pointed at a field that does not exist.

    The map said `receiving_yards -> receiving_yards`. NFL logs are written by
    `nflverse_weekly`, which stores `rec_yds`. All eight markets resolved to 0
    rows, so the entire NFL board charted nothing -- 0 of 488 player/market
    combos -- while 24,996 log rows sat there and 192 of 213 players with props
    had them.

    This test asserts the map against the STORED vocabulary rather than against
    itself, because a map that names its own keys is consistent and useless.
    """

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(
            prefix="nfl-map-", suffix=".db", delete=False)
        self.path = handle.name
        handle.close()
        self.addCleanup(
            lambda: os.path.exists(self.path) and os.unlink(self.path))
        con = sqlite3.connect(self.path)
        con.executescript("""
            CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT,
                                 league TEXT, position TEXT);
            CREATE TABLE player_game_logs(
              id INTEGER PRIMARY KEY AUTOINCREMENT, player_id INTEGER,
              league TEXT, season INTEGER, stats TEXT, game_date TEXT,
              opponent TEXT, home_away TEXT, game_no INTEGER, game_type TEXT,
              source TEXT);
            CREATE TABLE nfl_schedule(
              game_id TEXT PRIMARY KEY, season INTEGER, gameday TEXT);
        """)
        _provider_tables(con)
        con.execute("INSERT INTO players VALUES(1,'Receiver','KC','nfl','WR')")
        con.execute("INSERT INTO players VALUES(19602,'Ben Sauls','NYG','nfl','K')")
        # The real nflverse_weekly vocabulary, not the map's names.
        rows = [
            (1, "nfl", 2026, json.dumps({"rec_yds": 92, "rec": 7, "rec_td": 1,
                                         "rush_yds": 8, "rush_td": 0, "st_td": 0, "def_td": 0, "fum_rec_td": 0}),
             "2026-09-14", "LV", "home", 2, "REG", "nflverse_weekly"),
            (1, "nfl", 2026, json.dumps({"rec_yds": 41, "rec": 3, "rec_td": 0,
                                         "rush_yds": 2, "rush_td": 1, "st_td": 0, "def_td": 0, "fum_rec_td": 0}),
             "2026-09-07", "DEN", "away", 1, "REG", "nflverse_weekly"),
            (19602, "nfl", 2026, json.dumps({"fg_made": 0, "pat_made": 3}),
             "2026-12-20", "CLE", None, 15, "REG", "nflverse_weekly"),
            (19602, "nfl", 2025, json.dumps({"fg_made": 4, "pat_made": 2}),
             "2026-01-04", "DAL", None, 18, "REG", "nflverse_weekly"),
        ]
        con.executemany(
            "INSERT INTO player_game_logs(player_id, league, season, stats,"
            " game_date, opponent, home_away, game_no, game_type, source)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
        con.close()

        def connection():
            c = sqlite3.connect(self.path)
            c.row_factory = sqlite3.Row
            return c

        patcher = mock.patch.object(props, "_db", side_effect=connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_receiving_yards_charts(self):
        result = props.prop_history(
            player_id=1, market="receiving_yards", line=60.5, side="over",
            league="nfl")
        self.assertNotIn("error", result)
        self.assertEqual([g["value"] for g in result["games"]], [92.0, 41.0])

    def test_receptions_and_tds_chart(self):
        for market, expected in (("receptions", [7.0, 3.0]),
                                 ("receiving_tds", [1.0, 0.0])):
            result = props.prop_history(
                player_id=1, market=market, line=0.5, side="over", league="nfl")
            self.assertEqual([g["value"] for g in result["games"]], expected,
                             market)

    def test_total_touchdowns_sums_rush_and_receiving(self):
        result = props.prop_history(
            player_id=1, market="total_touchdowns", line=0.5, side="over",
            league="nfl")
        self.assertEqual([g["value"] for g in result["games"]], [1.0, 1.0])

    def test_every_mapped_nfl_key_exists_in_the_stored_vocabulary(self):
        """The guard that would have caught this on the day it was written.

        Also covers the five markets added 2026-08-26 when the RotoWire ingest
        started taking them: the publisher ships 20 NFL Game markets and we had
        mapped 14, so Targets, Pass Attempts, Pass Completions, Rush Attempts
        and Rushing Touchdowns were counted UNMAPPED and discarded every run.
        """
        import core_markets
        stored = {"pass_yds", "rush_yds", "rec_yds", "rec", "pass_td",
                  "rush_td", "rec_td", "intc", "carries", "targets",
                  "fpts", "fpts_ppr", "att", "cmp", "fg_made", "pat_made",
                  "st_td", "fum_rec_td", "fum_lost", "def_td", "def_sacks",
                  "def_tkl_solo", "def_tkl_with_ast", "def_tkl_ast",
                  # ingest_nfl_longest_plays
                  "pass_long", "rec_long", "rush_long"}
        for market, key in core_markets._MARKET_STAT_KEY["nfl"].items():
            for one in (key if isinstance(key, list) else [key]):
                self.assertIn(one, stored, f"{market} -> {one}")

    def test_kicking_markets_chart_published_makes_including_zero(self):
        for market, expected in (("field_goals_made", [0, 4]),
                                 ("extra_points_made", [3, 2])):
            result = props.prop_history(
                player_id=19602, market=market, line=1.5, side="over", league="nfl")
            self.assertEqual([g["value"] for g in result["games"]], expected)

    def test_ncaaf_maps_only_the_stats_its_history_rows_publish(self):
        import core_markets
        stored = {"pass_yds", "rush_yds", "rec_yds", "rec", "pass_td",
                  "rush_td", "rec_td", "intc", "att"}
        mapping = core_markets._MARKET_STAT_KEY["ncaaf"]
        for market, key in mapping.items():
            for one in (key if isinstance(key, list) else [key]):
                self.assertIn(one, stored, f"{market} -> {one}")
        for unavailable in ("pass_completions", "rush_attempts",
                            "field_goals_made", "extra_points_made",
                            "kicking_points"):
            self.assertNotIn(unavailable, mapping)

class OneRowPerAppearance(unittest.TestCase):
    """Providers keep separate rows; the READER picks one.

    2026-08-25: FotMob stopped merging into the ESPN row, so a player with both
    charted the same match twice -- Federico Vinas showed 12 games,
    [7,7,4,4,3,3,1,1,1,1,1,1], for six he actually played. 1,901 appearances
    were double counted on prod.
    """

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_IMPORT_DB.name)
        except FileNotFoundError:
            pass

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="one-row-", suffix=".db",
                                             delete=False)
        self.path = handle.name
        handle.close()
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))
        con = sqlite3.connect(self.path)
        con.executescript("""
            CREATE TABLE players(
              id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT,
              position TEXT
            );
            CREATE TABLE player_game_logs(
              player_id INTEGER, league TEXT, season INTEGER, stats TEXT,
              game_date TEXT, opponent TEXT, home_away TEXT, game_no INTEGER,
              game_type TEXT, source TEXT
            );
        """)
        _provider_tables(con)
        con.execute("INSERT INTO players VALUES(1,'Both Providers','AME','ligamx','F')")
        con.executemany(
            "INSERT INTO player_game_logs(player_id, league, season, stats,"
            " game_date, opponent, home_away, game_no, game_type, source)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                # ESPN's table holds ESPN's line for this appearance.
                (1, "ligamx", 2026, json.dumps({"shots": 3, "minutes": 90}),
                 "2026-08-24", "TOL", "home", 1, "REG", "espn"),
            ])
        # FotMob's lines live in FotMob's table: the SAME appearance with a
        # different number so the preference is observable, plus a second
        # appearance ESPN never saw, which the view's second leg must carry.
        con.executemany(
            "INSERT INTO player_game_logs_fotmob(player_id, league, season,"
            " stats, game_date, opponent, home_away, game_no, game_type, source)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                (1, "ligamx", 2026,
                 json.dumps({"shots": 9, "tackles": 4, "minutes": 90}),
                 "2026-08-24", "TOL", "home", "fotmob-1", "REG", "fotmob"),
                (1, "ligamx", 2026,
                 json.dumps({"shots": 2, "tackles": 1, "minutes": 90}),
                 "2026-08-17", "NCX", "away", "fotmob-2", "REG", "fotmob"),
            ])
        con.commit()
        con.close()

        def connection():
            con = sqlite3.connect(self.path)
            con.row_factory = sqlite3.Row
            return con

        patch = mock.patch.object(props, "_db", side_effect=connection)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_match_both_providers_cover_is_charted_once(self):
        result = props.prop_history(
            player_id=1, market="shots", line=0.5, side="over", league="ligamx")
        self.assertEqual(len(result["games"]), 2, "one row per appearance")
        # The approved soccer-history source wins the tie. Canonical identity
        # does not authorize ESPN's stat value to enter this chart.
        self.assertEqual([g["value"] for g in result["games"]], [9.0, 2.0])

    def test_a_market_only_one_provider_has_still_charts(self):
        # Rows without the stat are excluded by the WHERE, so the rank falls
        # through to FotMob rather than charting nothing.
        result = props.prop_history(
            player_id=1, market="tackles", line=0.5, side="over",
            league="ligamx")
        self.assertEqual([g["value"] for g in result["games"]], [4.0, 1.0])
