"""Offline scheduling integration checks, without launching expensive simulations."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import slc_scheduled_runs as scheduler


class ScheduledRuns(unittest.TestCase):
    def test_freeze_db_preserves_original_bytes_after_source_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "live.sqlite"
            with sqlite3.connect(source) as con:
                con.execute("CREATE TABLE plays (x)")
                con.execute("INSERT INTO plays VALUES (1)")
            folder = root / "frozen"
            folder.mkdir()
            frozen = scheduler.freeze_db(source, folder)
            with sqlite3.connect(source) as con:
                con.execute("INSERT INTO plays VALUES (2)")
            self.assertEqual(scheduler.freeze_db(source, folder), frozen)
            with sqlite3.connect(frozen) as con:
                self.assertEqual(con.execute("SELECT x FROM plays").fetchall(), [(1,)])

    def test_independent_model_failure_does_not_block_other_and_success_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "g.json"
            snapshot.write_text("{}")
            db = root / "live.sqlite"
            with sqlite3.connect(db) as con:
                con.execute("CREATE TABLE plays (x)")
            out = root / "out"
            args = SimpleNamespace(out=out, db=db, models=["v1-reconciled", "v1.5-reconciled"],
                                   seeds=100, seed_start=300001, workers=1)
            snap = {"schedule": {"game_id": "g", "gameday": "2026-12-14"}, "snapshot_sha256": "sealed-g"}
            calls = []
            def execute(cmd, env, log):
                calls.append(cmd)
                if "prepare" in cmd:
                    model = cmd[cmd.index("--model")+1]
                    return int(model == "v1-reconciled")
                self.assertIn("run", cmd)
                self.assertIn("--inputs", cmd)
                return 0
            with patch.object(scheduler, "source_run_completed", return_value=True):
                first = scheduler.process_game(args, snapshot, snap, execute_cmd=execute)
                self.assertEqual(first["models"]["v1-reconciled"]["status"], "blocked_input")
                self.assertEqual(first["models"]["v1.5-reconciled"]["status"], "completed")
                scheduler.process_game(args, snapshot, snap, execute_cmd=execute)
            self.assertEqual(len(calls), 4)
            self.assertEqual(calls[-1][calls[-1].index("--model")+1], "v1-reconciled")
            self.assertTrue(all("pack" not in cmd and "compile_portable_pack.py" not in cmd for cmd in calls))

    def test_kicker_uses_exact_snapshot_sibling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "g.kicker-table.json"
            path.write_text(json.dumps({"built_for_snapshot": {"game_ids": ["g"], "season": 2026, "week": 13}}))
            snap = {"schedule": {"game_id": "g", "season": 2026, "week": 13}}
            self.assertEqual(scheduler.kicker_input(root / "g.json", snap), path)
            snap["schedule"]["week"] = 14
            with self.assertRaisesRegex(ValueError, "TARGET_MISMATCH"):
                scheduler.kicker_input(root / "g.json", snap)


if __name__ == "__main__":
    unittest.main()
