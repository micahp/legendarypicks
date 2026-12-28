"""Tests for the reusable SLC family runner: plans and commands only, no simulation."""
import json
import tempfile
import unittest
from pathlib import Path

import slc_family_runner as fr

CFG = {
    "out_dir": "/tmp/unused", "db": __file__, "snapshot_dir": "/tmp/unused", "game_glob": "2026_10_*",
    "source_repo": "/tmp/unused",
    "models": [{"name": "v1", "ref": "origin/slc-v1", "extra_args": []},
               {"name": "v2", "ref": "origin/slc-v2", "extra_args": ["--slc-v2", "--rng-protocol", "v2"]}],
    "shared_args": ["--slc-profile", "v1_full_stack", "--progress-every", "250"],
    "blocker_fixes": ["run_scramble_backoff", "safety_free_kick_boundaries"],
    "seeds": {"start": 300001, "total": 1000, "chunk": 250},
    "concurrency": 4,
}


class Command(unittest.TestCase):
    def test_shared_blockers_and_model_extras_are_all_in_the_command(self):
        out = Path("/tmp/x.json")
        v1 = fr.build_command(CFG, CFG["models"][0], "snap.json", 300001, 250, out)
        v2 = fr.build_command(CFG, CFG["models"][1], "snap.json", 300001, 250, out)
        self.assertIn("--slc-profile", v1)
        self.assertNotIn("--slc-v2", v1)
        self.assertIn("--slc-v2", v2)
        self.assertEqual(2, v1.count("--slc-blocker-fix"))
        self.assertEqual(["--games", "250", "--seed-start", "300001"],
                         v1[v1.index("--games"):v1.index("--out")])
        self.assertEqual(["--slc-v2", "--rng-protocol", "v2"], v2[-3:])   # model extras come last


class BatchCommand(unittest.TestCase):
    def test_one_command_per_model_carries_jobs_file_not_per_chunk_flags(self):
        jobs = Path("/tmp/jobs.json")
        streak = Path("/tmp/2026_13_KC_LA.streak.json")
        v2 = fr.build_batch_command(CFG, CFG["models"][1], jobs, streak)
        self.assertEqual(["--jobs", str(jobs)], v2[v2.index("--jobs"):v2.index("--jobs") + 2])
        self.assertNotIn("--snapshot-file", v2)
        self.assertNotIn("--games", v2)
        self.assertNotIn("--out", v2)
        self.assertIn("--slc-v2", v2)
        self.assertEqual(2, v2.count("--slc-blocker-fix"))
        self.assertEqual(["--playcall-streak-file", str(streak)],
                         v2[v2.index("--playcall-streak-file"):v2.index("--playcall-streak-file") + 2])

    def test_chunk_controlled_flags_are_refused_in_the_batch_command_too(self):
        bad = dict(CFG, shared_args=CFG["shared_args"] + ["--jobs=elsewhere.json"])
        with self.assertRaises(ValueError):
            fr.build_batch_command(bad, bad["models"][0], Path("/tmp/jobs.json"), Path("/tmp/s.json"))


class StreakFile(unittest.TestCase):
    GAME = "2026_13_KC_LA"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / (self.GAME + ".streak.json")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, teams, cutoff="2026-12-03T18:00:00Z", game=None):
        payload = {"game_id": game or self.GAME, "as_of_utc": cutoff, "teams": teams}
        self.path.write_text(json.dumps(payload))
        return fr.sha256(self.path)

    def snapshot(self, sha, as_of="2026-12-03T18:30:00Z", game=None):
        return {"as_of": as_of, "schedule": {"game_id": self.GAME, "home_team": "LA", "away_team": "KC"},
                "model_reference": {"current_streak_context": {"game_id": game or self.GAME, "source_sha256": sha}}}

    def test_a_pinned_file_covering_both_teams_is_accepted(self):
        teams = {"LA": {"streak": "W3"}, "LAR": {"streak": "W3"}, "KC": {"streak": "L1"}}
        sha = self.write(teams)
        fr.check_streak_file(self.path, self.snapshot(sha), self.GAME)

    def test_a_file_without_the_los_angeles_team_is_refused(self):
        sha = self.write({"KC": {"streak": "L1"}, "WAS": {"streak": "W2"}})
        with self.assertRaisesRegex(ValueError, "STREAK_FILE_TEAMS_MISSING"):
            fr.check_streak_file(self.path, self.snapshot(sha), self.GAME)

    def test_a_file_the_snapshot_does_not_pin_is_refused(self):
        self.write({"LA": {"streak": "W3"}, "KC": {"streak": "L1"}})
        with self.assertRaisesRegex(ValueError, "STREAK_FILE_NOT_PINNED_BY_SNAPSHOT"):
            fr.check_streak_file(self.path, self.snapshot("0" * 64), self.GAME)

    def test_a_cutoff_after_the_snapshot_is_refused(self):
        sha = self.write({"LA": {"streak": "W3"}, "KC": {"streak": "L1"}}, cutoff="2026-12-03T19:00:00Z")
        with self.assertRaisesRegex(ValueError, "STREAK_FILE_CUTOFF_AFTER_SNAPSHOT"):
            fr.check_streak_file(self.path, self.snapshot(sha), self.GAME)

    def test_a_file_for_another_game_is_refused(self):
        sha = self.write({"LA": {"streak": "W3"}, "KC": {"streak": "L1"}}, game="2026_13_DEN_PIT")
        with self.assertRaisesRegex(ValueError, "STREAK_FILE_GAME_MISMATCH"):
            fr.check_streak_file(self.path, self.snapshot(sha), self.GAME)

    def test_a_missing_file_is_refused(self):
        with self.assertRaisesRegex(ValueError, "STREAK_FILE_MISSING"):
            fr.check_streak_file(self.path, self.snapshot("0" * 64), self.GAME)

    def test_the_streak_file_is_per_game_beside_the_snapshot(self):
        self.assertEqual(Path("/x/2026_13_KC_LA/2026_13_KC_LA.streak.json"),
                         fr.streak_file_for("/x/2026_13_KC_LA/prospective-merged.json", "2026_13_KC_LA"))

    def test_a_fixed_streak_flag_in_the_shared_arguments_is_refused(self):
        bad = dict(CFG, shared_args=CFG["shared_args"] + ["--playcall-streak-file", "/x.json"])
        with self.assertRaisesRegex(ValueError, "RUNNER_CONTROLLED_ARGUMENT"):
            fr.build_batch_command(bad, bad["models"][0], Path("/tmp/jobs.json"), Path("/tmp/s.json"))


class Plan(unittest.TestCase):
    def test_one_job_per_game_model_and_chunk_and_seeds_add_up(self):
        games = [((("2026-11-19", "20:15")), "g1", Path("a")), (("2026-11-22", "13:00"), "g2", Path("b")),
                 (("2026-11-22", "13:00"), "g3", Path("c"))]
        jobs = fr.plan_jobs(CFG, games)
        self.assertEqual(3 * 2 * 4, len(jobs))
        per = {}
        for name, game, _path, _start, count in jobs:
            per[(name, game)] = per.get((name, game), 0) + count
        self.assertEqual({k: 1000 for k in per}, per)

    def test_only_filters_to_the_named_games(self):
        games = [((("2026-11-19", "20:15")), "g1", Path("a")), (("2026-11-22", "13:00"), "g2", Path("b"))]
        jobs = fr.plan_jobs(CFG, games, only=["g2"])
        self.assertEqual({"g2"}, {j[1] for j in jobs})

    def test_games_come_back_in_kickoff_order(self):
        with tempfile.TemporaryDirectory() as d:
            for name, when in (("2026_10_B_A", ("2026-11-22", "13:00")), ("2026_10_A_B", ("2026-11-19", "20:15"))):
                folder = Path(d) / name
                folder.mkdir()
                (folder / "prospective-1.json").write_text(json.dumps(
                    {"schedule": {"gameday": when[0], "gametime": when[1]}}))
            games = fr.games_in_kickoff_order(d, "2026_10_*")
            self.assertEqual(["2026_10_A_B", "2026_10_B_A"], [g[1] for g in games])


class ReportAcceptance(unittest.TestCase):
    def test_complete_census_not_legacy_ot_aggregate(self):
        report = {'game_id': 'g', 'data_sources': {'source_snapshot_sha256': 'snap'},
                  'source': {'base_commit': 'commit', 'producer_worktree_dirty': False},
                  'pregame_snapshot': {'evaluation': {'verified': True}},
                  'simulation': {'requested_games': 1, 'seed_start': 7, 'seed_end_inclusive': 7},
                  'summary': {'valid_full_games': 0, 'outcomes': [
                      {'seed': 7, 'valid_full_game': True, 'complete_game': True,
                       'score_scope': 'valid_final', 'home_points': 24, 'away_points': 24}]}}
        self.assertEqual(fr.require_report(report, 'g', 'snap', 'commit', 7, 1), 1)
        report['summary']['outcomes'][0]['valid_full_game'] = False
        with self.assertRaisesRegex(ValueError, 'INVALID_SEED'):
            fr.require_report(report, 'g', 'snap', 'commit', 7, 1)
        report['source']['base_commit'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'IDENTITY'):
            fr.require_report(report, 'g', 'snap', 'commit', 7, 1)


class Pins(unittest.TestCase):
    def test_a_changed_pinned_file_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            pinned = Path(d) / "kicker.json"
            pinned.write_text("{}")
            cfg = dict(CFG, db=str(pinned), pinned_files=[{"path": str(pinned), "sha256": "0" * 64}])
            with self.assertRaises(ValueError):
                fr.check_pins(cfg)
            cfg["pinned_files"] = [{"path": str(pinned), "sha256": fr.sha256(pinned)}]
            fr.check_pins(cfg)

    def test_config_missing_a_required_key_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "c.json"
            path.write_text(json.dumps({"out_dir": "x"}))
            with self.assertRaises(ValueError):
                fr.load_config(path)


if __name__ == "__main__":
    unittest.main()
