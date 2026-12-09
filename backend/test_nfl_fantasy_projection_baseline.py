import copy
import json
import sqlite3
import unittest

import nfl_fantasy_projection_baseline as baseline


def line(**changes):
    return dict(dict.fromkeys(baseline.CORE + ("intc", "fum_lost"), 0), **changes)


class BaselineTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript("""
        CREATE TABLE players(id INTEGER, position TEXT, league TEXT);
        CREATE TABLE nfl_schedule(game_id TEXT, season INTEGER, week INTEGER,
            away_team TEXT, home_team TEXT, game_type TEXT, gameday TEXT, gametime TEXT);
        CREATE TABLE player_game_logs(player_id INTEGER, team TEXT, game_id TEXT,
            stats TEXT, league TEXT, source TEXT, season INTEGER);
        """)
        self.rosters = {}
        for team, offset in (("A", 0), ("B", 10)):
            roster = []
            for i, pos in enumerate(("QB", "RB", "RB", "WR", "TE"), 1):
                pid = offset+i
                roster.append({"player_id": pid, "position": pos, "availability": "available", "depth_rank": i})
                self.con.execute("INSERT INTO players VALUES (?,?,'nfl')", (pid, pos))
            self.rosters[team] = roster
        for s, w, date in ((2025, 1, "2025-09-07"), (2026, 1, "2026-09-13"),
                           (2026, 2, "2026-09-20")):
            gid = f"{s}_{w:02d}_A_B"
            self.con.execute("INSERT INTO nfl_schedule VALUES (?,?,?,'A','B','REG',?,'13:00')",
                             (gid,s,w,date))
            for team, offset in (("A",0), ("B",10)):
                for i, stats in enumerate((
                    line(att=30, cmp=20, pass_yds=240, pass_td=2, intc=1, carries=4, rush_yds=20),
                    line(carries=18, rush_yds=80, rush_td=1, targets=4, rec=3, rec_yds=20),
                    line(carries=5, rush_yds=24, targets=2, rec=2, rec_yds=15),
                    line(targets=10, rec=8, rec_yds=100, rec_td=1),
                    line(targets=8, rec=7, rec_yds=105, rec_td=1)), 1):
                    self.con.execute("INSERT INTO player_game_logs VALUES (?,?,?,?,'nfl','nflverse_weekly',?)",
                                     (offset+i,team,gid,json.dumps(stats),s))
        self.slate = {"season": 2026, "week": 2, "as_of": "2026-09-20T11:00:00-04:00",
                      "games": [{"game_id":"2026_02_A_B", "away":"A", "home":"B",
                                 "kickoff":"2026-09-20T13:00:00-04:00", "rosters":self.rosters}]}

    def tearDown(self):
        self.con.close()

    def run_forecast(self):
        return baseline.forecast(self.con,self.slate)

    def test_full_fixture_and_rankings(self):
        out = self.run_forecast()
        self.assertEqual(out["coverage"]["ranked_players"],10)
        for team in out["team_opportunity"]:
            ps = [p for p in out["players"] if p["team"] == team["team"]]
            for col, volume in team["volume"].items():
                self.assertAlmostEqual(sum(p["stats"][col] for p in ps)+team["unallocated"][col], volume)
        for p in out["players"]:
            self.assertIsNotNone(p["fantasy_points"])
            self.assertEqual(p["fantasy_points"],baseline.fantasy(p["stats"]))
            self.assertLessEqual(p["stats"]["rec_td"],p["stats"]["rec"])
            if p["position"] == "QB":
                self.assertIsNone(p["flex_rank"])
        rb = [p for p in out["players"] if p["position"] == "RB"]
        self.assertEqual(sorted(p["position_rank"] for p in rb),[1,2,3,4])
        self.assertTrue(all(p["position_tier"] == "RB1" for p in rb))

    def test_reused_history_matches_independent_format_forecasts(self):
        loaded = baseline.load_history(self.con, 2026, 2)
        reused = baseline.forecast(self.con, self.slate, reception_points=0.5, loaded_history=loaded)
        independent = baseline.forecast(self.con, self.slate, reception_points=0.5)
        self.assertEqual(independent, reused)
        self.assertEqual(baseline.VERSION, reused["model_version"])

    def test_sparse_phase_blocks(self):
        stats = {"targets": 0, "carries": 18, "rush_yds": 80, "rush_td": 1,
                 "fum_lost": 0}
        r = baseline.Row(2, 2026, 1, "A", "B", "2026_01_A_B", "RB", stats)
        self.assertEqual((r.att, r.intc, r.rec, r.rec_yds, r.rec_td), (0, 0, 0, 0, 0))
        stats["targets"] = 1
        with self.assertRaises(ValueError):
            baseline.Row(2, 2026, 1, "A", "B", "2026_01_A_B", "RB", stats)

    def test_lateral_receiving_touchdown(self):
        stats = {"targets": 0, "carries": 0, "rec": 0, "rec_yds": 12,
                 "rec_td": 1, "fum_lost": 0}
        r = baseline.Row(2, 2026, 1, "A", "B", "2026_01_A_B", "RB", stats)
        self.assertEqual((r.rec, r.rec_yds, r.rec_td), (0,12,1))

    def test_target_outcome_does_not_change_prediction(self):
        before = self.run_forecast()
        self.con.execute("UPDATE player_game_logs SET stats='{}' WHERE game_id='2026_02_A_B'")
        self.assertEqual(before,self.run_forecast())

    def test_injury_redistribution_and_rank(self):
        first = self.run_forecast()
        self.rosters["A"][1]["availability"] = "out"
        second = self.run_forecast()
        by_id = lambda o: {p["player_id"]:p for p in o["players"]}
        self.assertEqual(by_id(second)[2]["fantasy_points"],0)
        self.assertIsNone(by_id(second)[2]["position_rank"])
        self.assertGreater(by_id(second)[3]["stats"]["car"],by_id(first)[3]["stats"]["car"])

    def test_questionable_single_candidate_keeps_residual(self):
        roster = [{"player_id":1,"availability":"questionable"}]
        means,residual = baseline.allocate(roster,{1:1},20,0)
        self.assertAlmostEqual(means[1],20*.682)
        self.assertAlmostEqual(residual,20*(1-.682))

    def test_questionable_qb_promotes_backup(self):
        roster = [{"player_id":1,"position":"QB","depth_rank":1,"availability":"questionable"},
                  {"player_id":2,"position":"QB","depth_rank":2,"availability":"available"}]
        means,residual = baseline.allocate(roster,{1:1,2:1},30,0)
        self.assertAlmostEqual(means[1],30*.682)
        self.assertAlmostEqual(means[2],30*(1-.682))
        self.assertAlmostEqual(residual,0)

    def test_reject_bad_cutoff_and_kickoff(self):
        self.slate["as_of"]="2026-09-20T13:00:00-04:00"
        with self.assertRaises(ValueError):
            self.run_forecast()
        self.slate["as_of"]="2026-09-20T11:00:00-04:00"
        self.slate["games"][0]["kickoff"]="2026-09-20T14:00:00-04:00"
        with self.assertRaises(ValueError):
            self.run_forecast()

    def test_scoring_and_missing(self):
        stats = dict.fromkeys(baseline.SCORE_FIELDS,0)
        stats.update(rec=4,rec_yds=60,rush_yds=40,rush_td=1,pass_yds=25,pass_td=1,intc=1,fum_lost=1)
        self.assertEqual(baseline.fantasy(stats),21)
        self.assertEqual(baseline.fantasy(stats,.5),19)
        stats["fum_lost"]=None
        self.assertIsNone(baseline.fantasy(stats))

    def test_duplicate_identity_rejected(self):
        self.rosters["B"][0]["player_id"]=1
        with self.assertRaises(ValueError):
            self.run_forecast()


if __name__ == "__main__":
    unittest.main()
