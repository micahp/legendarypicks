"""Tests for the nflverse weekly box-score ingest.

No network: each source artifact is a small synthetic parquet file, and writes
go to a throwaway SQLite database.
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ingest_nfl_weekly_stats as mod


def _artifact_row(**overrides):
    row = {
        "player_id": "00-0000001",
        "player_display_name": "Quarterback One",
        "position": "QB",
        "position_group": "QB",
        "season": 2025,
        "week": 1,
        "season_type": "REG",
        "game_id": "2025_01_ARI_SEA",
        "team": "SEA",
        "opponent_team": "ARI",
        "attempts": 3,
        "completions": 2,
        "passing_yards": 25,
        "passing_tds": 0,
        "passing_interceptions": 0,
        "passing_air_yards": 18,
        "passing_epa": 0.6254,
        "passing_cpoe": None,
        "sacks_suffered": 1,
        "carries": 0,
        "rushing_yards": 0,
        "rushing_tds": 0,
        "targets": 0,
        "target_share": 0.0,
        "air_yards_share": 0.0,
        "wopr": 0.0,
        "receiving_air_yards": 0,
        "receptions": 0,
        "receiving_yards": 0,
        "receiving_tds": 0,
        "fantasy_points": 1,
        "fantasy_points_ppr": 1,
        "passing_2pt_conversions": 0,
        "rushing_2pt_conversions": 0,
        "receiving_2pt_conversions": 0,
        "fg_made": 0,
        "fg_att": 0,
        "fg_missed": 0,
        "fg_blocked": 0,
        "fg_long": 0,
        "fg_pct": 0.0,
        "fg_made_0_19": 0,
        "fg_made_20_29": 0,
        "fg_made_30_39": 0,
        "fg_made_40_49": 0,
        "fg_made_50_59": 0,
        "fg_made_60_": 0,
        "fg_missed_0_19": 0,
        "fg_missed_20_29": 0,
        "fg_missed_30_39": 0,
        "fg_missed_40_49": 0,
        "fg_missed_50_59": 0,
        "fg_missed_60_": 0,
        "pat_made": 0,
        "pat_att": 0,
        "pat_missed": 0,
        "gwfg_made": 0,
        "gwfg_att": 0,
        "fumbles_total": 0,
        "fumbles_lost_total": 0,
        "special_teams_tds": 0,
        "fumble_recovery_tds": 0,
        "def_sacks": 0.0,
        "def_tackles_solo": 0,
        "def_tackles_with_assist": 0,
        "def_tackle_assists": 0,
        "def_interceptions": 0,
        "def_tds": 0,
    }
    row.update(overrides)
    return row


def _write_artifact(path, rows):
    import pyarrow as pa
    import pyarrow.parquet as pq

    pq.write_table(pa.Table.from_pylist(rows), path)


class BuildRowsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "stats.parquet")

    def tearDown(self):
        self.tmp.cleanup()

    def test_num_distinguishes_null_from_zero(self):
        self.assertIsNone(mod._num(None))
        self.assertIsNone(mod._num(float("nan")))
        self.assertEqual(0, mod._num(0.0))
        self.assertEqual(2, mod._num(2.0))
        self.assertEqual(0.6256, mod._num(0.6256))

    def test_inactive_groups_do_not_add_zero_lines(self):
        _write_artifact(self.path, [_artifact_row()])

        rows = mod.build_rows(self.path)

        self.assertEqual(1, len(rows))
        stats = rows[0]["stats"]
        self.assertEqual(3, stats["att"])
        self.assertEqual(4, stats["dropbacks"])
        self.assertEqual(0, stats["pass_td"])
        self.assertEqual(0, stats["targets"])
        self.assertEqual(0, stats["target_share"])
        self.assertNotIn("rec", stats)
        self.assertNotIn("rec_yds", stats)
        self.assertEqual(0, stats["carries"])

    def test_a_rushing_only_quarterback_keeps_published_passing_zeros_for_props(self):
        from nfl_prop_actuals import actual_from_log

        _write_artifact(self.path, [_artifact_row(
            attempts=0, completions=0, sacks_suffered=0, passing_yards=0,
            passing_tds=0, passing_interceptions=0, carries=2, rushing_yards=5,
        )])
        stats = mod.build_rows(self.path, all_positions=True)[0]["stats"]
        self.assertNotIn("att", stats)
        for market in ("pass_attempts", "pass_completions", "passing_touchdowns", "interceptions_thrown"):
            self.assertEqual(actual_from_log(stats, market), 0, market)

    def test_a_defender_keeps_half_sacks_and_a_real_zero(self):
        _write_artifact(self.path, [
            _artifact_row(player_id="00-1", position="OLB", position_group="LB", attempts=0,
                          completions=0, sacks_suffered=0, def_sacks=1.5, def_tackles_solo=2),
            _artifact_row(player_id="00-2", position="CB", position_group="DB", attempts=0,
                          completions=0, sacks_suffered=0, def_tackles_solo=1),
            _artifact_row(player_id="00-3"),
        ])
        by = {r["gsis"]: r["stats"] for r in mod.build_rows(self.path, all_positions=True)}
        self.assertEqual(by["00-1"]["def_sacks"], 1.5)
        self.assertEqual(by["00-2"]["def_sacks"], 0)
        self.assertNotIn("def_sacks", by["00-3"], "a quarterback acquired a sack line")

    def test_a_kicker_never_sent_out_made_zero(self):
        _write_artifact(self.path, [_artifact_row(
            position="K", position_group="SPEC", attempts=0, completions=0, sacks_suffered=0)])
        stats = mod.build_rows(self.path, all_positions=True)[0]["stats"]
        self.assertEqual((stats["fg_made"], stats["pat_made"]), (0, 0))

    def test_reused_week_across_season_types_fails_loud(self):
        _write_artifact(self.path, [
            _artifact_row(),
            _artifact_row(
                player_id="00-0000002",
                player_display_name="Quarterback Two",
                season_type="POST",
                game_id="2025_POST_01_X_Y",
            ),
        ])

        with self.assertRaises(RuntimeError) as ctx:
            mod.build_rows(self.path)

        message = str(ctx.exception)
        self.assertIn("week 1", message)
        self.assertIn("POST", message)
        self.assertIn("REG", message)

    def test_conversion_only_player_lands_without_a_receiving_line(self):
        _write_artifact(self.path, [_artifact_row(
            player_id="00-0000002",
            player_display_name="Conversion Receiver",
            position="TE",
            attempts=0,
            completions=0,
            passing_yards=0,
            sacks_suffered=0,
            passing_air_yards=0,
            passing_epa=0,
            carries=0,
            targets=0,
            receiving_2pt_conversions=1,
            fantasy_points=2,
            fantasy_points_ppr=2,
        )])

        rows = mod.build_rows(self.path)

        self.assertEqual(1, len(rows))
        # The conversion is now *in* the row. It was the reason the row was
        # emitted at all — build_rows gates on `converted_two_point` — and until
        # the Misc block existed it was the one thing the row did not record.
        self.assertEqual(
            {
                "fpts": 2,
                "fpts_ppr": 2,
                "target_share": 0,
                "air_yards_share": 0,
                "wopr": 0,
                "targets": 0,
                "carries": 0,
                "fum": 0,
                "fum_lost": 0,
                "st_td": 0,
                "fum_rec_td": 0,
                "pass_2pt": 0,
                "rush_2pt": 0,
                "rec_2pt": 1,
            },
            rows[0]["stats"],
        )

    def test_duplicate_player_week_fails_loud(self):
        _write_artifact(self.path, [
            _artifact_row(),
            _artifact_row(game_id="2025_01_OTHER_GAME"),
        ])

        with self.assertRaises(RuntimeError) as ctx:
            mod.build_rows(self.path)

        self.assertIn("duplicate player/week", str(ctx.exception))

    def test_entityless_source_placeholder_is_not_a_player_log(self):
        _write_artifact(
            self.path,
            [
                _artifact_row(
                    player_id=None,
                    player_display_name=None,
                    position=None,
                    attempts=0,
                    sacks_suffered=0,
                    fantasy_points=0,
                    fantasy_points_ppr=0,
                )
            ],
        )

        self.assertEqual(mod.build_rows(self.path, all_positions=True), [])


class UpsertTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        self.con = sqlite3.connect(self.db)
        self.con.execute(
            """CREATE TABLE players (
                   id INTEGER PRIMARY KEY,
                   league TEXT,
                   name TEXT,
                   nfl_gsis_id TEXT,
                   espn_id TEXT
               )"""
        )
        self.con.execute(
            "INSERT INTO players VALUES (1, 'nfl', 'Quarterback One', '00-0000001', '11')"
        )
        self.con.execute(
            "CREATE TABLE nfl_schedule(game_id TEXT, season INTEGER, gameday TEXT)"
        )
        self.con.executemany(
            "INSERT INTO nfl_schedule VALUES(?,?,?)",
            [
                ("2025_01_ARI_SEA", 2025, "2025-09-07"),
                ("2026_01_ATL_NO", 2026, "2026-09-13"),
            ],
        )
        self.con.commit()
        mod.ensure_table(self.con)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_upsert_replaces_box_score_and_preserves_snap_ngs_keys(self):
        old_stats = {
            "attempts": 99,
            "passing_yards": 999,
            "interceptions": 9,
            "fantasy_points": 99,
            "pass_yds": 998,
            "fpts": 98,
            "off_snaps": 42,
            "off_pct": 0.8,
            "adot": 12.3,
            "separation": 2.4,
        }
        cursor = self.con.execute(
            """INSERT INTO player_game_logs
               (player_id, league, season, game_no, game_id, team, opponent,
                stats, source, source_player_key)
               VALUES (1, 'nfl', 2025, '1', 'old-game', 'OLD', 'OLD', ?,
                       'nflverse_pbp', '00-0000001')""",
            (json.dumps(old_stats),),
        )
        original_id = cursor.lastrowid
        self.con.commit()
        rows = [{
            "gsis": "00-0000001",
            "week": 1,
            "game_id": "2025_01_ARI_SEA",
            "team": "SEA",
            "opponent": "ARI",
            "position": "QB",
            "stats": {
                "att": 3,
                "cmp": 2,
                "pass_yds": 25,
                "dropbacks": 4,
                "fpts": 1,
                "fpts_ppr": 1,
            },
        }]

        written, preserved_rows = mod.upsert_rows(self.con, 2025, rows)

        row = self.con.execute(
            """SELECT id, player_id, game_id, game_date, team, opponent, stats, source
               FROM player_game_logs
               WHERE league='nfl' AND season=2025
                 AND source_player_key='00-0000001' AND game_no='1'"""
        ).fetchone()
        stats = json.loads(row[6])
        self.assertEqual((1, 1), (written, preserved_rows))
        self.assertEqual(original_id, row[0])
        self.assertEqual(1, row[1])
        self.assertEqual("2025_01_ARI_SEA", row[2])
        self.assertEqual("2025-09-07", row[3])
        self.assertEqual(("SEA", "ARI"), (row[4], row[5]))
        self.assertEqual(mod.SOURCE, row[7])
        self.assertEqual(25, stats["pass_yds"])
        self.assertEqual(1, stats["fpts"])
        for key in ("attempts", "passing_yards", "interceptions",
                    "fantasy_points"):
            self.assertNotIn(key, stats)
        self.assertEqual(42, stats["off_snaps"])
        self.assertEqual(0.8, stats["off_pct"])
        self.assertEqual(12.3, stats["adot"])
        self.assertEqual(2.4, stats["separation"])

    def _row(self, gsis):
        return {"gsis": gsis, "week": 1, "game_id": "2026_01_ATL_NO", "team": "ATL",
                "opponent": "NO", "position": "WR", "stats": {"targets": 2}}

    def _player_of(self, gsis):
        return self.con.execute(
            "SELECT player_id FROM player_game_logs WHERE source_player_key=?",
            (gsis,)).fetchone()[0]

    def test_rookie_with_an_espn_style_key_resolves_through_the_crosswalk(self):
        # 2026-10-05: Zachariah Branch is 'BRA531428' in players.nfl_gsis_id and
        # 00-0041044 in nflverse; only espn_id joins the two.
        self.con.execute(
            "INSERT INTO players VALUES (2, 'nfl', 'Zachariah Branch', 'BRA531428', '4870612')")
        mod.upsert_rows(self.con, 2026, [self._row("00-0041044")],
                        {"00-0041044": "4870612"})
        self.assertEqual(2, self._player_of("00-0041044"))

    def test_an_espn_id_shared_by_two_players_resolves_to_neither(self):
        self.con.execute("INSERT INTO players VALUES (2, 'nfl', 'A', 'X1', '77')")
        self.con.execute("INSERT INTO players VALUES (3, 'nfl', 'B', 'X2', '77')")
        mod.upsert_rows(self.con, 2026, [self._row("00-0099999")], {"00-0099999": "77"})
        self.assertIsNone(self._player_of("00-0099999"))

    def test_backfill_adds_fields_and_never_changes_or_inserts(self):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE player_game_logs(id INTEGER PRIMARY KEY, league TEXT, season INT,"
                    " source_player_key TEXT, game_no TEXT, stats TEXT, game_id TEXT, game_date TEXT,"
                    " game_type TEXT, team TEXT, opponent TEXT)")
        con.execute("CREATE TABLE nfl_schedule(game_id TEXT, season INT, gameday TEXT)")
        con.execute("INSERT INTO nfl_schedule VALUES('2025_03_A_B',2025,'2025-09-21')")
        con.execute("INSERT INTO player_game_logs(id,league,season,source_player_key,game_no,stats,team)"
                    " VALUES(1,'nfl',2025,'g1','3',?,'OLD')", (json.dumps({"off_snaps": 9, "carries": 4}),))
        about = {"week": 3, "game_id": "2025_03_A_B", "season_type": "REG", "team": "A", "opponent": "B"}
        rows = [{"gsis": "g1", "stats": {"carries": 5, "def_sacks": 0.5}, **about},
                {"gsis": "g2", "stats": {"def_sacks": 1}, **about}]
        self.assertEqual(mod.add_missing_keys(con, 2025, rows), (1, 1))
        self.assertEqual([json.loads(s) for s, in con.execute("SELECT stats FROM player_game_logs")],
                         [{"off_snaps": 9, "carries": 4, "def_sacks": 0.5}])
        self.assertEqual(mod.add_missing_keys(con, 2025, rows), (0, 1))
        self.assertEqual(con.execute("SELECT game_id,game_date,team,opponent FROM player_game_logs").fetchall(),
                         [("2025_03_A_B", "2025-09-21", "OLD", "B")])

    def test_postseason_rows_land_with_numeric_week_keys(self):
        artifact = os.path.join(self.tmp.name, "stats.parquet")
        rows = [_artifact_row(week=18, game_id="2025_18_A_B")]
        rows.extend(
            _artifact_row(
                player_id="00-000000{}".format(week),
                player_display_name="Postseason Player {}".format(week),
                week=week,
                season_type="POST",
                game_id="2025_{}_A_B".format(week),
            )
            for week in range(19, 23)
        )
        _write_artifact(artifact, rows)
        self.con.executemany(
            "INSERT INTO nfl_schedule VALUES(?,?,?)",
            [(row["game_id"], 2025, "2026-01-{:02d}".format(row["week"] - 18))
             for row in rows],
        )

        built = mod.build_rows(artifact)
        written, _ = mod.upsert_rows(self.con, 2025, built)

        self.assertEqual(5, written)
        landed = self.con.execute(
            """SELECT game_no, source FROM player_game_logs
               WHERE league='nfl' AND season=2025
                 AND CAST(game_no AS INTEGER) BETWEEN 19 AND 22
               ORDER BY CAST(game_no AS INTEGER)"""
        ).fetchall()
        self.assertEqual(["19", "20", "21", "22"], [row[0] for row in landed])
        self.assertEqual({mod.SOURCE}, {row[1] for row in landed})

    def test_missing_schedule_date_refuses_before_writing(self):
        row = self._row("00-0000001")
        row["game_id"] = "2026_01_MISSING"

        with self.assertRaisesRegex(RuntimeError, "no published game date"):
            mod.upsert_rows(self.con, 2026, [row])

        self.assertEqual(
            0,
            self.con.execute(
                "SELECT COUNT(*) FROM player_game_logs WHERE season=2026"
            ).fetchone()[0],
        )

    def test_upsert_removes_entityless_rows_and_stays_idempotent(self):
        self.con.execute(
            """INSERT INTO player_game_logs
               (player_id,league,season,game_no,game_id,game_type,team,opponent,
                stats,source,source_player_key)
               VALUES(NULL,'nfl',2025,'1','placeholder','REG','DAL','PHI',
                      '{"fpts":0}','nflverse_weekly',NULL)"""
        )
        row = {
            "gsis": "00-0000001",
            "week": 1,
            "game_id": "2025_01_ARI_SEA",
            "team": "SEA",
            "opponent": "ARI",
            "position": "QB",
            "season_type": "REG",
            "stats": {"fpts": 1, "fpts_ppr": 1},
        }

        mod.upsert_rows(self.con, 2025, [row])
        mod.upsert_rows(self.con, 2025, [row])

        count = self.con.execute(
            """SELECT COUNT(*) FROM player_game_logs
               WHERE league='nfl' AND season=2025"""
        ).fetchone()[0]
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
