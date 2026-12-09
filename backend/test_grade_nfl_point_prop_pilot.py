"""Focused checks for the read-only point-prop pilot."""
import datetime as dt
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import grade_nfl_point_prop_pilot as pilot


class PilotTests(unittest.TestCase):
    def test_probability_monotone_and_smoothed(self):
        residuals = [-10, 0, 10]
        self.assertEqual(pilot.probability(50, residuals, 39.5), .8)
        self.assertEqual(pilot.probability(50, residuals, 50.5), .4)
        self.assertEqual(pilot.probability(50, residuals, 60.5), .2)
        self.assertGreater(pilot.probability(60, residuals, 50.5),
                           pilot.probability(50, residuals, 50.5))

    def test_residuals_centered(self):
        self.assertEqual(pilot.probability(50, [0, 10, 20], 50.5),
                         pilot.probability(50, [-10, 0, 10], 50.5))

    def test_brier(self):
        rows = [{"over": 1, "probabilities": {"model": .8, "coin": .5}},
                {"over": 0, "probabilities": {"model": .2, "coin": .5}}]
        self.assertAlmostEqual(pilot.score(rows)["model"], .04)
        self.assertEqual(pilot.score(rows)["coin"], .25)

    def test_paired_intervals_report_both_clusterings(self):
        rows = [
            {"game_id": "g1", "player_id": 1, "over": 1, "probabilities": {"market": .5, "model": .9}},
            {"game_id": "g1", "player_id": 1, "over": 1, "probabilities": {"market": .5, "model": .9}},
            {"game_id": "g1", "player_id": 2, "over": 0, "probabilities": {"market": .5, "model": .5}},
            {"game_id": "g2", "player_id": 3, "over": 0, "probabilities": {"market": .5, "model": .2}},
        ]
        m = pilot.paired_intervals(rows, "market", draws=400)["model"]
        # per quote: (.9-1)^2-(.5-1)^2, twice; (.5-0)^2-(.5-0)^2; (.2-0)^2-(.5-0)^2
        self.assertAlmostEqual(m["mean_brier_difference"], (-.24 - .24 + 0 - .21) / 4)
        self.assertEqual((m["clusters_game"], m["clusters_player_game"]), (2, 3))
        for key in ("ci95_game_clustered", "ci95_player_game_clustered"):
            lo, hi = m[key]
            self.assertLessEqual(lo, hi)
            self.assertGreaterEqual(lo, -.24 - 1e-9)
            self.assertLessEqual(hi, 0 + 1e-9)

    def test_paired_intervals_identical_model_is_zero(self):
        rows = [{"game_id": "g1", "player_id": 1, "over": 1, "probabilities": {"market": .3, "model": .3}},
                {"game_id": "g2", "player_id": 2, "over": 0, "probabilities": {"market": .6, "model": .6}}]
        m = pilot.paired_intervals(rows, "market", draws=100)["model"]
        self.assertEqual(m["mean_brier_difference"], 0)
        self.assertEqual(m["ci95_game_clustered"], [0, 0])
        self.assertEqual(m["ci95_player_game_clustered"], [0, 0])

    def test_run_cutoff_and_duplicate(self):
        gid = "2026_09_A_B"
        kickoff = dt.datetime.fromisoformat("2026-11-08T18:00:00+00:00")
        schedule = {gid: (9, kickoff)}
        run = {"model_version": "opportunity-fantasy-v1", "season": 2026, "week": 9,
               "as_of": "2026-11-08T16:30:00Z",
               "players": [{"game_id": gid, "player_id": 1}]}
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory) / "one.json"
            f.write_text(json.dumps(run))
            points, _ = pilot.read_runs(directory, 2026, 9, schedule)
            self.assertIn((gid, 1), points)
            other = Path(directory) / "two.json"
            other.write_text(json.dumps(run))
            with self.assertRaisesRegex(ValueError, "duplicate"):
                pilot.read_runs(directory, 2026, 9, schedule)
            other.unlink()
            run["as_of"] = kickoff.isoformat()
            f.write_text(json.dumps(run))
            with self.assertRaisesRegex(ValueError, "cutoff"):
                pilot.read_runs(directory, 2026, 9, schedule)

    def test_espn_uses_coherent_latest_run_before_cutoff(self):
        gid = "2026_09_A_B"
        cut = dt.datetime.fromisoformat("2026-11-08T16:30:00+00:00")
        kickoff = dt.datetime.fromisoformat("2026-11-08T18:00:00+00:00")
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.execute("CREATE TABLE player_projections(game_id,player_id,run_id,as_of,mean,"
                    "league,season,week,source,model_version,scenario,stat)")
        for pid, run, time, value in (
                (1, "old", "2026-11-08T12:00:00Z", 50),
                (2, "old", "2026-11-08T12:00:00Z", 60),
                (1, "new", "2026-11-08T15:00:00Z", 55),
                (1, "late", "2026-11-08T17:00:00Z", 99)):
            con.execute("INSERT INTO player_projections VALUES(?,?,?,?,?,'nfl',2026,9,"
                        "'espn','espn-weekly','base','rec_yds')",
                        (gid, pid, run, time, value))
        points, evidence = pilot.espn_runs(con, 2026, 9, {gid: cut}, {gid: (9, kickoff)})
        self.assertEqual(points, {(gid, 1, "rec_yds"): 55})
        self.assertEqual(evidence[gid]["run_id"], "new")

    def test_participation_requires_snaps_not_a_stat_key(self):
        spec = pilot.MARKETS["receiving_yards"]
        self.assertEqual(pilot.verified_actual({"off_snaps": 40, "rec_yds": 55}, spec), (55.0, None))
        self.assertEqual(pilot.verified_actual({"off_snaps": 0, "rec_yds": 0}, spec), (None, "not_played"))
        self.assertEqual(pilot.verified_actual({"off_snaps": 12}, spec), (None, "missing_active_stat"))
        self.assertEqual(pilot.verified_actual({"rec_yds": 4}, spec), (None, "no_participation_field"))
        self.assertEqual(pilot.verified_actual(None, spec), (None, "no_log_row"))

    def test_rushing_has_no_raw_v2_distribution(self):
        self.assertIsNone(pilot.MARKETS["rushing_yards"]["v2"])
        self.assertIsNotNone(pilot.MARKETS["receptions"]["v2"])

    def test_equal_weight_player_game_brier(self):
        rows = [
            {"game_id": "g1", "player_id": 1, "over": 1, "probabilities": {"model": .5}},
            {"game_id": "g1", "player_id": 1, "over": 1, "probabilities": {"model": .5}},
            {"game_id": "g1", "player_id": 1, "over": 1, "probabilities": {"model": .5}},
            {"game_id": "g2", "player_id": 2, "over": 0, "probabilities": {"model": .0}},
        ]
        # quote-weighted: (3 * .25 + 0) / 4; player-game equal: (.25 + 0) / 2
        self.assertAlmostEqual(pilot.score(rows)["model"], .1875)
        self.assertAlmostEqual(pilot.score_player_games(rows)["model"], .125)


if __name__ == "__main__":
    unittest.main()
