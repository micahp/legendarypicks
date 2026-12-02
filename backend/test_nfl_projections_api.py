import os
import sqlite3
import tempfile
import unittest
from unittest import mock

_DB = tempfile.NamedTemporaryFile(prefix="nfl-proj-api-import-", suffix=".db", delete=False)
_DB.close()
os.environ["LP_DB_PATH"] = _DB.name

from fastapi import HTTPException  # noqa: E402
from routers.players import nfl_projections as api  # noqa: E402
import migrate_player_projection_tables as mig  # noqa: E402
import grade_nfl_player_projections as grader  # noqa: E402


class Api(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        os.path.exists(_DB.name) and os.unlink(_DB.name)

    def setUp(self):
        h = tempfile.NamedTemporaryFile(prefix="nfl-proj-api-", suffix=".db", delete=False)
        self.path = h.name
        h.close()
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))
        con = sqlite3.connect(self.path)
        con.executescript("""
            CREATE TABLE model_runs (run_id TEXT PRIMARY KEY, league TEXT, season INTEGER, week INTEGER, model TEXT,
                model_version TEXT, started_at TEXT, finished_at TEXT, params_json TEXT, status TEXT, error TEXT);
            CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT, position TEXT);
            CREATE TABLE nfl_schedule (game_id TEXT, season INTEGER, week INTEGER, game_type TEXT, gameday TEXT,
                gametime TEXT, home_score INTEGER, away_score INTEGER);
            CREATE TABLE player_game_logs (league TEXT, game_id TEXT, player_id INTEGER, stats TEXT, source TEXT);
        """)
        mig.migrate(con)
        con.execute("INSERT INTO players VALUES (1,'P Receiver','A','nfl','WR')")
        con.execute("INSERT INTO nfl_schedule VALUES ('g1',2026,6,'REG','2026-10-18','13:00',NULL,NULL)")
        self.con = con
        self.put("r1", "tgt", 6.0, p10=1, p90=11)
        self.put("r1", "rec", 4.0, p10=1, p90=7)
        self.put("r1", "rec_yds", 50.0, p10=10, p90=90)
        self.put("r1", "rec_td", 0.3)
        self.put("r2", "rec_yds", 55.0, p10=12, p90=95, as_of="2026-10-16T12:00:00+00:00")     # a later run wins
        self.put("r1", "rec_yds", 70.0, model="marcel-lite")
        self.put("r1", "rec_yds", 48.0, model="espn-weekly", source="espn")
        self.put("r1", "rec_yds", 80.0, scenario="if_out")
        con.commit()
        patch = mock.patch.object(api, "_db_pkg", side_effect=lambda: sqlite3.connect(self.path))
        patch.start()
        self.addCleanup(patch.stop)

    def put(self, run, stat, mean, p10=None, p90=None, model="v2", scenario="base", source="lp",
            as_of="2026-10-15T12:00:00+00:00", player=1):
        self.con.execute(
            "INSERT INTO player_projections (run_id, league, season, week, game_id, player_id, team, stat, mean, median, "
            "p10, p90, scenario, model_version, source, p_plays, as_of) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run, "nfl", 2026, 6, "g1", player, "A", stat, mean, None, p10, p90, scenario, model, source,
             0.7 if model == "v2" else None, as_of))

    def test_platt_model_applies_the_week_map_and_labels_itself(self):
        self.con.execute(
            "CREATE TABLE nfl_prop_calibration (season INTEGER, week INTEGER, model_version TEXT, a REAL, b REAL, "
            "n_items INTEGER, n_player_games INTEGER, fitted_at_utc TEXT, PRIMARY KEY (season, week, model_version))")
        self.con.execute("INSERT INTO nfl_prop_calibration VALUES (2026,6,'v2-platt',0.25,0.10,500,60,'2026-10-16T00:00:00+00:00')")
        self.con.commit()
        raw = api.nfl_player_projection(1, 6, 2026, "receptions", 2.5, model="v2")["prob_over"]
        got = api.nfl_player_projection(1, 6, 2026, "receptions", 2.5, model="v2-platt")
        self.assertEqual("v2-platt", got["model"])
        po = got["prob_over"]
        self.assertAlmostEqual(raw["p_over"], po["p_over_raw"], places=6)
        self.assertLess(abs(po["p_over"] - 0.5), abs(po["p_over_raw"] - 0.5))   # slope 0.25 shrinks toward 0.5
        self.assertEqual("applied", po["calibration"]["status"])
        self.assertAlmostEqual(0.25, po["calibration"]["a"])

    def test_platt_model_serves_raw_and_says_so_when_the_week_has_no_map(self):
        self.con.execute(
            "CREATE TABLE nfl_prop_calibration (season INTEGER, week INTEGER, model_version TEXT, a REAL, b REAL, "
            "n_items INTEGER, n_player_games INTEGER, fitted_at_utc TEXT, PRIMARY KEY (season, week, model_version))")
        self.con.commit()
        got = api.nfl_player_projection(1, 6, 2026, "receptions", 2.5, model="v2-platt")
        po = got["prob_over"]
        self.assertEqual("v2-platt", got["model"])
        self.assertEqual(po["p_over_raw"], po["p_over"])
        self.assertEqual("raw_no_map", po["calibration"]["status"])

    def test_unknown_model_is_rejected(self):
        with self.assertRaises(HTTPException):
            api.nfl_player_projection(1, 6, 2026, "receptions", 2.5, model="v3")

    def test_player_endpoint_shows_latest_v2_with_marcel_and_espn_beside(self):
        res = api.nfl_player_projection(1, week=None, season=None, market=None, line=None)
        self.assertEqual(("g1", 6, "v2"), (res["game_id"], res["week"], res["model"]))
        self.assertEqual(55.0, res["scenarios"]["base"]["rec_yds"]["mean"])
        self.assertEqual(80.0, res["scenarios"]["if_out"]["rec_yds"]["mean"])
        self.assertEqual({"rec_yds": 70.0}, res["marcel"])
        self.assertEqual({"rec_yds": 48.0}, res["espn"])
        self.assertEqual(0.7, res["p_plays"])
        self.assertTrue(res["conditional_on_playing"])

    def test_prob_over_falls_as_the_line_rises(self):
        lo = api.nfl_player_projection(1, 6, 2026, "receptions", 2.5)["prob_over"]["p_over"]
        hi = api.nfl_player_projection(1, 6, 2026, "receptions", 6.5)["prob_over"]["p_over"]
        self.assertTrue(0 < hi < lo < 1)

    def qb(self):
        self.con.execute("INSERT INTO players VALUES (3,'Q Passer','A','nfl','QB')")
        for stat, mean in (("att", 34.0), ("cmp", 22.0), ("pass_yds", 245.0), ("pass_td", 1.6)):
            self.put("r1", stat, mean, p10=mean * 0.6, p90=mean * 1.4, player=3)
        self.con.commit()

    def test_passing_prob_over_falls_as_the_line_rises(self):
        self.qb()
        lo = api.nfl_player_projection(3, 6, 2026, "passing_yards", 200.5)["prob_over"]
        hi = api.nfl_player_projection(3, 6, 2026, "passing_yards", 290.5)["prob_over"]
        self.assertEqual("passing_yards", lo["market"])
        self.assertTrue(0 < hi["p_over"] < lo["p_over"] < 1)

    def test_slate_carries_the_quarterback_with_his_passing_line(self):
        self.qb()
        res = api.nfl_projection_slate(week=6, season=2026)
        qb = [p for p in res["players"] if p["position"] == "QB"]
        self.assertEqual(1, len(qb))
        self.assertEqual(245.0, qb[0]["v2"]["pass_yds"]["mean"])

    def test_a_player_with_no_projection_says_why_rather_than_zero(self):
        self.con.execute("INSERT INTO players VALUES (2,'No Rows','A','nfl','WR')")
        self.con.commit()
        res = api.nfl_player_projection(2, 6, 2026, None, None)
        self.assertIsNone(res["projection"])
        self.assertIn("Doubtful", res["reason"])
        with self.assertRaises(HTTPException):
            api.nfl_player_projection(99, 6, 2026, None, None)

    def test_slate_lists_base_rows_with_v2_and_espn(self):
        res = api.nfl_projection_slate(week=6, season=2026)
        self.assertEqual(1, len(res["players"]))
        p = res["players"][0]
        self.assertEqual(55.0, p["v2"]["rec_yds"]["mean"])
        self.assertEqual(48.0, p["espn"]["rec_yds"])

    def test_opportunity_fantasy_slate_and_player_api_expose_ranks_formats_and_provenance(self):
        self.con.execute("""INSERT INTO nfl_fantasy_projection_runs
            VALUES ('opfv1-run','nfl',2026,6,'opportunity-fantasy-v1','2026-10-16T12:00:00Z',
                    '2026-10-16T12:01:00Z','prospective_verified','input-hash','history-hash','{}',3)""")
        for form, points, position_rank, flex_rank, tier in (
            ('ppr', 16.2, 1, 1, 'WR1'), ('half_ppr', 14.2, 1, 1, 'WR1'),
            ('standard', 12.2, 1, 1, 'WR1')):
            self.con.execute("""INSERT INTO nfl_fantasy_projections
                (run_id,league,season,week,game_id,player_id,player_name,team,opponent,position,scoring_format,
                 fantasy_points,position_rank,flex_rank,fantasy_tier,availability,p_available,prior_games,stats_json,input_sha256)
                VALUES ('opfv1-run','nfl',2026,6,'g1',1,'P Receiver','A','B','WR',?,?,?,?,?,?,?, ?,?,?)""",
                (form, points, position_rank, flex_rank, tier, 'available', 1.0, 8,
                 '{"rec":4,"rec_yds":70}', 'input-hash'))
        self.con.commit()
        slate = api.nfl_fantasy_projection_slate(6, 2026, 'ppr', 'WR')
        self.assertEqual('opportunity-fantasy-v1', slate['model'])
        self.assertEqual('prospective_verified', slate['source_status'])
        self.assertEqual('history-hash', slate['history_sha256'])
        self.assertEqual(16.2, slate['players'][0]['projected_fantasy_points'])
        self.assertEqual(1, slate['players'][0]['rank'])
        self.assertEqual({'rec': 4, 'rec_yds': 70}, slate['players'][0]['projected_stats'])
        half = api.nfl_fantasy_projection_slate(6, 2026, 'half_ppr', 'FLEX')
        self.assertEqual('flex', half['rank_basis'])
        self.assertEqual(1, half['players'][0]['rank'])
        player = api.nfl_player_fantasy_projection(1, 6, 2026, 'standard')
        self.assertEqual(12.2, player['projected_fantasy_points'])
        self.assertEqual('B', player['opponent'])

    def test_week_rollover_uses_schedule_even_without_projections(self):
        self.con.execute("INSERT INTO nfl_schedule VALUES ('g2',2026,7,'REG','2026-10-25','13:00',NULL,NULL)")
        self.con.commit()
        with mock.patch.object(api.lifecycle, "utcnow", return_value=api.lifecycle.instant("2026-10-20T12:00Z")):
            got = api.nfl_fantasy_projection_slate(None, None, "ppr", None)
        self.assertEqual((2026, 7, False), (got["season"], got["week"], got["ready"]))

    def test_staggered_refresh_composes_locked_game_and_latest_unstarted_game(self):
        self.con.execute("INSERT INTO nfl_schedule VALUES ('g2',2026,6,'REG','2026-10-19','20:00',NULL,NULL)")
        self.con.execute("INSERT INTO players VALUES (2,'Second Receiver','C','nfl','WR')")
        def put_run(rid, captured, generated, entries):
            self.con.execute("INSERT INTO nfl_fantasy_projection_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (rid,"nfl",2026,6,"opportunity-fantasy-v1",captured,generated,"prospective_verified",
                 "input","history","{}",len(entries)))
            for gid, pid, points in entries:
                self.con.execute("""INSERT INTO nfl_fantasy_projections
                    (run_id,league,season,week,game_id,player_id,player_name,team,opponent,position,
                     scoring_format,fantasy_points,position_rank,flex_rank,fantasy_tier,availability,
                     p_available,prior_games,stats_json,input_sha256)
                    VALUES (?,'nfl',2026,6,?,?,'Receiver','A','B','WR','ppr',?,1,1,'WR1','available',1,8,'{}','input')""",
                    (rid,gid,pid,points))
        put_run("early","2026-10-16T12:00Z","2026-10-16T12:01Z",[("g1",1,15),("g2",2,10)])
        put_run("refresh","2026-10-19T12:00Z","2026-10-19T12:01Z",[("g2",2,20)])
        put_run("late","2026-10-19T13:00Z","2026-10-19T13:01Z",[("g1",1,99)])
        self.con.commit()
        now = api.lifecycle.instant("2026-10-19T14:00Z")
        with mock.patch.object(api.lifecycle, "utcnow", return_value=now):
            got = api.nfl_fantasy_projection_slate(None, None, "ppr", "WR")
            player = api.nfl_player_fantasy_projection(1,None,None,"ppr")
        self.assertEqual([2,1], [r["player_id"] for r in got["players"]])
        self.assertEqual([1,2], [r["rank"] for r in got["players"]])
        self.assertEqual(2, got["games_covered"])
        self.assertIsNone(got["run_id"])
        self.assertEqual("early", player["run_id"])
        self.assertEqual(15, player["projected_fantasy_points"])
        self.assertTrue(player["locked"])
        self.assertEqual(2, player["position_rank"])

    def test_stale_and_missing_game_metadata(self):
        self.test_opportunity_fantasy_slate_and_player_api_expose_ranks_formats_and_provenance()
        self.con.execute("INSERT INTO nfl_schedule VALUES ('g2',2026,6,'REG','2026-10-19','20:00',NULL,NULL)")
        self.con.commit()
        with mock.patch.object(api.lifecycle, "utcnow", return_value=api.lifecycle.instant("2026-10-18T12:01Z")):
            got = api.nfl_fantasy_projection_slate(None,None,"ppr",None)
        self.assertEqual(["g1"], got["stale_games"])
        self.assertEqual(["g2"], got["missing_games"])
        self.assertTrue(got["players"][0]["stale"])

    def test_opportunity_fantasy_filters_reject_unknown_values(self):
        with self.assertRaises(HTTPException):
            api.nfl_fantasy_projection_slate(6, 2026, 'superflex', None)
        with self.assertRaises(HTTPException):
            api.nfl_fantasy_projection_slate(6, 2026, 'ppr', 'K')

    def test_record_reports_counts_and_common_sample_errors(self):
        self.con.execute("UPDATE nfl_schedule SET home_score=20, away_score=17")
        self.con.execute("INSERT INTO player_game_logs VALUES ('nfl','g1',1,'{\"rec_yds\": 60}','nflverse_weekly')")
        self.con.commit()
        grader.grade_week(self.con, 2026, 6, now="2026-10-19T00:00:00+00:00")
        res = api.nfl_projection_record(season=2026)
        week = res["weeks"][0]
        self.assertEqual(6, week["week"])
        self.assertEqual(1, week["counts"]["v2"]["graded"])
        s = week["stats"]["rec_yds"]
        self.assertEqual(1, s["n"])
        self.assertAlmostEqual(5.0, s["v2"]["mae"])          # latest run 55 vs 60
        self.assertAlmostEqual(10.0, s["marcel-lite"]["mae"])
        self.assertAlmostEqual(12.0, s["espn-weekly"]["mae"])


if __name__ == "__main__":
    unittest.main()
