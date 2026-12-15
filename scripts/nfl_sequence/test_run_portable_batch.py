"""Regression tests for the portable batch acceptance boundary."""
import unittest
import json
import tempfile
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import sys
import run_portable_batch as launcher
from run_portable_batch import validate_run, validate_attempts
from roster_preflight import failed


class RunAcceptance(unittest.TestCase):
    def setUp(self):
        self.data = {'game_id': 'game', 'snapshot_sha256': 'snap', 'snapshot_verified': True,
                     'run_class': 'verified_snapshot_batch', 'run_status': 'complete',
                     'pack': {'model_id': 'model', 'sha256': 'pack'},
                     'simulation': {'requested_games': 2, 'attempted_games': 2, 'valid_full_games': 2,
                                    'seed_start': 5, 'seed_end_inclusive': 6},
                     'summary': {'valid_full_games': 2, 'outcomes': [
                         {'seed': seed, 'valid_full_game': True, 'complete_game': True,
                          'score_scope': 'valid_final', 'home_points': 21, 'away_points': 17}
                         for seed in (5, 6)]},
                     'player_boxscores_by_seed': [{'seed': seed, 'players': []} for seed in (5, 6)]}

    def check(self, score_only=False):
        return failed(validate_run(self.data, 2, 5, 'game', 'model', 'pack', 'snap', score_only=score_only))

    def test_complete(self):
        self.assertFalse(self.check())

    def test_research_penalty_scope_cannot_pass_forecast_batch(self):
        self.data['run_class'] = 'verified_snapshot_research_batch'
        for row in self.data['summary']['outcomes']:
            row.update(score_scope='research_mechanically_verified_final',
                       research_only_penalty_model=True, forecast_release_validated=False)
        self.assertTrue(self.check())
        def research_check():
            return failed(validate_run(self.data, 2, 5, 'game', 'model', 'pack', 'snap',
                                       research_penalties=True))
        self.assertFalse(research_check())
        self.data['summary']['outcomes'][0]['forecast_release_validated'] = True
        self.assertTrue(research_check())

    def test_revised_scores_complete_without_forecast_classification(self):
        self.data.update(run_class='cutoff_filtered_reconstruction', forecast_eligible=False)
        self.assertTrue(self.check())
        self.assertFalse(failed(validate_run(self.data, 2, 5, 'game', 'model', 'pack', 'snap',
                                             revised_scores=True)))
        self.data['forecast_eligible'] = True
        self.assertTrue(failed(validate_run(self.data, 2, 5, 'game', 'model', 'pack', 'snap',
                                            revised_scores=True)))

    def test_unverified_snapshot_refuses_even_complete_games(self):
        self.data['snapshot_verified'] = False
        self.assertTrue(self.check())

    def test_partial_attempt_cannot_pass(self):
        self.data['simulation']['attempted_games'] = 1
        self.assertTrue(self.check())

    def test_requested_is_not_valid(self):
        self.data['simulation']['valid_full_games'] = 1
        self.assertTrue(self.check())

    def test_blocked_seed_with_falsely_complete_counts(self):
        self.data['summary']['outcomes'][1]['valid_full_game'] = False
        self.assertTrue(self.check())

    def test_duplicate_seed(self):
        self.data['summary']['outcomes'][1]['seed'] = 5
        self.assertTrue(self.check())

    def test_wrong_snapshot(self):
        self.data['snapshot_sha256'] = 'other'
        self.assertTrue(self.check())

    def test_score_only_is_explicit(self):
        self.data.pop('player_boxscores_by_seed')
        self.assertTrue(self.check())
        self.assertTrue(self.check(score_only=True))
        self.data['player_lines_available'] = False
        self.assertFalse(self.check(score_only=True))

    def test_attempt_stream_matches_final_report_and_rejects_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'attempts.jsonl'
            rows = [{'seed': row['seed'], 'result': row, 'player_boxscore': box}
                    for row, box in zip(self.data['summary']['outcomes'],
                                        self.data['player_boxscores_by_seed'])]
            lines = [json.dumps(row) + '\n' for row in rows]
            path.write_text(''.join(lines))
            self.assertEqual(validate_attempts(path, self.data)[1], 'PASS')
            for corrupt in (lines[:1], lines + lines[:1], lines[::-1],
                            [lines[0], lines[1].rstrip('\n')]):
                path.write_text(''.join(corrupt))
                self.assertEqual(validate_attempts(path, self.data)[1], 'FAIL')
            path.unlink()
            self.assertEqual(validate_attempts(path, self.data)[1], 'FAIL')

    def test_failed_attempt_can_reconcile_without_passing_batch(self):
        self.data['summary']['outcomes'][1]['valid_full_game'] = False
        self.data['player_boxscores_by_seed'].pop()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'attempts.jsonl'
            rows = self.data['summary']['outcomes']
            path.write_text(''.join(json.dumps({'seed': row['seed'], 'result': row,
                'player_boxscore': self.data['player_boxscores_by_seed'][0] if i == 0 else None}) + '\n'
                for i, row in enumerate(rows)))
            self.assertEqual(validate_attempts(path, self.data)[1], 'PASS')
            self.assertTrue(self.check())


# A real subprocess fixture advertises --jobs, as the rejected prototype did.
# The maintained launcher must still run and validate each game separately.
RUNTIME = '''
import argparse
import hashlib
import json
from pathlib import Path

ap = argparse.ArgumentParser()
for name in ("model", "game", "snapshot", "pack", "pack-sha256", "out", "attempts-out", "jobs"):
    ap.add_argument("--" + name)
ap.add_argument("--games", type=int)
ap.add_argument("--seed-start", type=int)
ap.add_argument("--workers", type=int)
ap.add_argument("--allow-invalid-research", action="store_true")
args = ap.parse_args()
assert args.jobs is None, "unvalidated cross-game path must not be used"
out = Path(args.out)
with (Path(args.pack).parent / "calls.jsonl").open("a") as handle:
    handle.write(json.dumps({"game": args.game, "count": args.games}) + "\\n")
mode = Path(args.pack).read_text()
rows = [{"seed": seed, "valid_full_game": True, "complete_game": True,
         "score_scope": "valid_final", "home_points": 21, "away_points": 17}
        for seed in range(args.seed_start, args.seed_start + args.games)]
if args.game == "g1" and (mode == "bad_smoke" or (mode == "bad_full" and args.games > 1)):
    rows[0]["valid_full_game"] = False
boxes = [{"seed": row["seed"], "players": []} for row in rows]
report = {"game_id": args.game, "snapshot_sha256": "snap", "snapshot_verified": True,
          "run_class": "verified_snapshot_batch", "run_status": "complete",
          "pack": {"model_id": args.model, "sha256": args.pack_sha256},
          "simulation": {"requested_games": args.games, "attempted_games": args.games,
                         "valid_full_games": args.games, "seed_start": args.seed_start,
                         "seed_end_inclusive": args.seed_start + args.games - 1},
          "summary": {"valid_full_games": args.games, "outcomes": rows},
          "player_boxscores_by_seed": boxes}
out.write_text(json.dumps(report))
with Path(args.attempts_out).open("x") as handle:
    for row, box in zip(rows, boxes):
        handle.write(json.dumps({"seed": row["seed"], "result": row,
                                 "player_boxscore": box}) + "\\n")
'''


class LauncherExecution(unittest.TestCase):
    """Real CLI subprocess, journal and scheduling; synthetic input preflight/roster assertions."""
    def run_fixture(self, mode):
        import runtime_provenance
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshots, packs, out = (root / name for name in ("snapshots", "packs", "out"))
            snapshots.mkdir()
            packs.mkdir()
            runtime = root / "scripts" / "nfl_sequence" / "fixture.py"
            runtime.parent.mkdir(parents=True)
            runtime.write_text(RUNTIME)
            pack = packs / "fixture.pack"
            pack.write_text(mode)
            (packs / "registry.json").write_text(json.dumps({"packages": [{
                "model_id": "fixture", "package": pack.name, "sha256": launcher.sha256_file(pack),
                "code_commit": "a" * 40}]}))
            for game in ("g1", "g2"):
                (snapshots / (game + ".json")).write_text(json.dumps({
                    "schedule": {"game_id": game}, "evaluation": {"verified": True},
                    "snapshot_sha256": "snap", "roster_resolution": {"content_hash": "resolution"}}))
            argv = ["--name", "fixture", "--snapshots", str(snapshots), "--packs", str(packs),
                    "--runtime", str(runtime), "--out", str(out), "--models", "fixture",
                    "--games", "g1,g2", "--seeds", "2", "--seed-start", "7", "--python", sys.executable]
            # These tests isolate the launcher boundary, not the real roster/source validity.
            with patch.object(runtime_provenance, "enforce", return_value={}), \
                 patch.object(runtime_provenance, "provenance", return_value={}), \
                 patch.object(launcher.pregame_snapshot, "load_frozen_snapshot",
                              side_effect=lambda path: json.loads(Path(path).read_text())), \
                 patch.object(launcher, "validated_priced_qbs", return_value={}), \
                 patch.object(launcher.roster_preflight, "check",
                              side_effect=lambda *args: ([], {"content_hash": "resolution"})), \
                 patch.object(launcher.roster_preflight, "exclusions_applied",
                              return_value=("exclusions", "PASS", "")), \
                 patch.object(launcher.roster_preflight, "postflight",
                              side_effect=lambda snap, *args, **kwargs: [
                                  ("fixture roster postflight",
                                   "FAIL" if mode == "bad_roster" and snap["schedule"]["game_id"] == "g1" else "PASS",
                                   "")]) as postflight:
                if mode in ("bad_smoke", "bad_roster"):
                    with self.assertRaisesRegex(SystemExit, "SMOKE_TEST_FAILED"):
                        launcher.main(argv)
                else:
                    self.assertEqual(launcher.main(argv), 0 if mode == "valid" else 1)
                postflight_count = postflight.call_count
            manifest = json.loads((out / "manifest.fixture.json").read_text())
            calls = [json.loads(line) for line in (packs / "calls.jsonl").read_text().splitlines()]
            return manifest, [(row["game"], row["count"]) for row in calls], postflight_count

    def test_advertised_jobs_does_not_bypass_individual_acceptance(self):
        manifest, calls, checked = self.run_fixture("valid")
        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(calls, [("g1", 1), ("g2", 1), ("g1", 2), ("g2", 2)])
        self.assertEqual(checked, 4)

    def test_zero_exit_invalid_smoke_stops_before_second_game(self):
        manifest, calls, _ = self.run_fixture("bad_smoke")
        self.assertEqual(manifest["status"], "blocked_by_smoke_test")
        self.assertEqual(calls, [("g1", 1)])

    def test_roster_postflight_failure_stops_before_second_game(self):
        manifest, calls, checked = self.run_fixture("bad_roster")
        self.assertEqual(manifest["status"], "blocked_by_smoke_test")
        self.assertEqual(calls, [("g1", 1)])
        self.assertEqual(checked, 1)

    def test_zero_exit_invalid_full_game_stops_later_games(self):
        manifest, calls, _ = self.run_fixture("bad_full")
        self.assertEqual(manifest["status"], "aborted_after_failure")
        self.assertEqual(calls, [("g1", 1), ("g2", 1), ("g1", 2)])


if __name__ == '__main__':
    unittest.main()
