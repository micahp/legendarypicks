"""Execute the real family controller and fork driver against a tiny frozen-engine fixture.

No live data or real football engine is needed. The actual runtime preflight,
subprocess, fork, wait, output acceptance, journal and controller are exercised.
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import slc_family_runner as fr


ENGINE = '''
def load_reference(db):
    from pathlib import Path
    with Path(db + ".loads").open("a") as handle:
        handle.write("load\\n")
    return {"calls": 0}
'''

BATCH = '''
import argparse
import json
from pathlib import Path
import slc_engine

def run_batch(args):
    ref = slc_engine.load_reference(args.db)
    ref["calls"] += 1
    if ref["calls"] != 1:
        raise ValueError("reference mutation leaked across chunks")
    with Path(args.db + ".attempts").open("a") as handle:
        handle.write(str(args.seed_start) + "\\n")
    mode = Path(args.db).read_text()
    if mode == "missing" and args.seed_start == 7:
        return
    rows = [{"seed": seed, "valid_full_game": True, "complete_game": True,
             "score_scope": "valid_final", "home_points": 24, "away_points": 17}
            for seed in range(args.seed_start, args.seed_start + args.games)]
    if mode == "invalid" and args.seed_start == 7:
        rows[0]["valid_full_game"] = False
    report = {"game_id": "fixture", "data_sources": {"source_snapshot_sha256": "snap"},
              "source": {"base_commit": "wrong" if mode == "wrong_commit" else "commit",
                         "producer_worktree_dirty": False},
              "pregame_snapshot": {"evaluation": {"verified": True}},
              "simulation": {"requested_games": args.games, "seed_start": args.seed_start,
                             "seed_end_inclusive": args.seed_start + args.games - 1},
              "summary": {"outcomes": rows, "valid_full_games": len(rows)}}
    Path(args.out).write_text(json.dumps(report))
    if mode == "nonzero" and args.seed_start == 7:
        raise SystemExit(9)

def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--snapshot-file", required=True)
    ap.add_argument("--games", type=int, default=1)
    ap.add_argument("--seed-start", type=int, default=1)
    ap.add_argument("--out", required=True)
    ap.add_argument("--playcall-streak-file")
    run_batch(ap.parse_args(argv))
'''


@unittest.skipUnless(hasattr(os, "fork"), "requires POSIX fork")
class ForkDriver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "db"
        self.db.write_text("valid")
        self.snap = self.root / "snap.json"
        self.snap.write_text("{}")
        self.streak = self.root / "fixture.streak.json"
        self.streak.write_text("{}")
        self.cfg = {"out_dir": str(self.root / "output"), "db": str(self.db),
                    "models": [{"name": "fixture", "commit": "commit"}],
                    "shared_args": [], "blocker_fixes": [],
                    "snapshot_pins": {str(self.snap): {"snapshot_sha256": "snap",
                                                      "file_sha256": fr.sha256(self.snap),
                                                      "streak_file": str(self.streak),
                                                      "streak_file_sha256": fr.sha256(self.streak)}}}
        _, runtime = fr.runtime_paths(self.cfg, self.cfg["models"][0])
        scripts = runtime / "scripts" / "nfl_sequence"
        scripts.mkdir(parents=True)
        (scripts / "slc_engine.py").write_text(ENGINE)
        (scripts / "simulate_pregame_batch.py").write_text(BATCH)
        self.jobs = [("fixture", "fixture", str(self.snap), 7, 2),
                     ("fixture", "fixture", str(self.snap), 9, 2)]
        self.base = Path(self.cfg["out_dir"]) / "runs" / "fixture"
        self.journal = self.base / "fixture.batch.jobs.completion.jsonl"
        self.stop = self.base.parent / ".stop"

    def run_chunks(self):
        return fr.run_model_batch(self.cfg, "fixture", self.jobs, "runs")

    def attempts(self):
        return Path(str(self.db) + ".attempts").read_text().splitlines()

    def records(self):
        return [json.loads(line) for line in self.journal.read_text().splitlines()]

    def test_actual_fork_one_load_and_private_chunk_mutation(self):
        outcomes = self.run_chunks()
        self.assertEqual([error for _, _, error in outcomes], [None, None], outcomes)
        self.assertEqual(Path(str(self.db) + ".loads").read_text().splitlines(), ["load"])
        self.assertEqual(self.attempts(), ["7", "9"])
        self.assertEqual([r["accepted"] for r in self.records()], [True, True])
        self.assertFalse(self.stop.exists())
        self.assertEqual([result["valid_games"] for _, result, _ in outcomes], [2, 2])

    def test_invalid_zero_exit_stops_before_next_fork(self):
        self.db.write_text("invalid")
        outcomes = self.run_chunks()
        self.assertEqual(self.attempts(), ["7"])
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.records()[0]["child_exit_code"], 0)
        self.assertFalse(self.records()[0]["accepted"])
        self.assertIn("INVALID_SEED", str(outcomes[0][2]))
        self.assertIn("NO_COMPLETION_RECORD", str(outcomes[1][2]))
        self.assertTrue(self.stop.exists())
        self.assertTrue((self.base / "fixture-seed-000007-000008.json").exists())
        self.assertFalse((self.base / "fixture-seed-000009-000010.json").exists())

    def test_wrong_producer_rejects_before_next_fork(self):
        self.db.write_text("wrong_commit")
        outcomes = self.run_chunks()
        self.assertEqual(self.attempts(), ["7"])
        self.assertIn("RUN_IDENTITY_OR_PROVENANCE_MISMATCH", str(outcomes[0][2]))

    def test_nonzero_child_with_report_still_rejected(self):
        self.db.write_text("nonzero")
        outcomes = self.run_chunks()
        self.assertEqual(self.attempts(), ["7"])
        self.assertNotEqual(self.records()[0]["child_exit_code"], 0)
        self.assertIsNotNone(outcomes[0][2])

    def test_missing_report_is_rejected_even_after_zero_exit(self):
        self.db.write_text("missing")
        outcomes = self.run_chunks()
        self.assertEqual(self.attempts(), ["7"])
        self.assertFalse(self.records()[0]["accepted"])
        self.assertIsNotNone(outcomes[0][2])

    def test_parent_nonzero_even_with_all_accepted_records(self):
        real_run = subprocess.run
        def abnormal_exit(*args, **kwargs):
            result = real_run(*args, **kwargs)
            self.assertEqual(result.returncode, 0)
            return subprocess.CompletedProcess(result.args, 17)
        with patch.object(fr.subprocess, "run", side_effect=abnormal_exit):
            outcomes = self.run_chunks()
        self.assertTrue(all(error and "DRIVER_EXIT_NONZERO" in str(error) for _, _, error in outcomes))

    def test_missing_completion_journal_not_inferred_from_reports(self):
        real_run = subprocess.run
        def lose_journal(*args, **kwargs):
            result = real_run(*args, **kwargs)
            self.assertEqual(result.returncode, 0)
            self.journal.unlink()
            return result
        with patch.object(fr.subprocess, "run", side_effect=lose_journal):
            outcomes = self.run_chunks()
        self.assertTrue(all(error and "CHUNK_COMPLETION_PROTOCOL_FAILED" in str(error) for _, _, error in outcomes))

    def test_stop_marker_prevents_loading_or_attempts(self):
        self.base.mkdir(parents=True)
        self.stop.touch()
        outcomes = self.run_chunks()
        self.assertFalse(Path(str(self.db) + ".loads").exists())
        self.assertFalse(Path(str(self.db) + ".attempts").exists())
        self.assertTrue(all(error is not None for _, _, error in outcomes))


if __name__ == "__main__":
    unittest.main()
