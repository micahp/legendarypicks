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
                                   seeds=100, seed_start=300001, workers=1, engine="source", packs=out / "packs")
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

    def test_pack_engine_builds_once_runs_smoke_then_chunks_and_evaluates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "g.json"
            snapshot.write_text("{}")
            db = root / "live.sqlite"
            with sqlite3.connect(db) as con:
                con.execute("CREATE TABLE plays (x)")
            out = root / "out"
            args = SimpleNamespace(out=out, db=db, models=["v1-reconciled"], seeds=30, seed_start=300001, workers=1,
                                   engine="pack", packs=out / "packs")
            snap = {"schedule": {"game_id": "g", "gameday": "2026-12-14", "season": 2026},
                    "snapshot_sha256": "sealed-g"}
            calls = []

            def execute(cmd, env, log):
                calls.append(cmd)
                if "prepare" in cmd:
                    target = Path(cmd[cmd.index("--out") + 1])
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("{}")
                elif "build" in cmd:
                    registry = Path(cmd[cmd.index("--out-dir") + 1]) / "registry.json"
                    registry.write_text(json.dumps({"packages": [{"model_id": "v1-reconciled",
                                                                  "training_season": 2026}]}))
                elif "simulate" in cmd:
                    self.assertIn("--export-boxscores", cmd)
                    self.assertEqual(cmd[cmd.index("--season-data") + 1],
                                     str(out / "frozen-db" / "2026-12-14" / "season-2026.sqlite"))
                    count = int(cmd[cmd.index("--seeds") + 1])
                    Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(
                        {"run_status": "complete", "run_class": "cutoff_filtered_reconstruction",
                         "summary": {"valid_full_games": count, "outcomes": []}}))
                return 0

            def export(source, season, path):
                path.write_text("season rows")
            with patch("export_season_data.export", side_effect=export), \
                    patch("evaluate_runs.main", return_value=0):
                status = scheduler.process_game(args, snapshot, snap, execute_cmd=execute)
                self.assertEqual(status["models"]["v1-reconciled"]["status"], "completed")
                self.assertEqual(scheduler.evaluate_game(out / "g" / scheduler.sha256(snapshot), status, snap)["status"],
                                 "complete")
            simulated = [(int(c[c.index("--seed-start") + 1]), int(c[c.index("--seeds") + 1]))
                         for c in calls if "simulate" in c]
            self.assertEqual(simulated, [(300001, 1), (300002, 25), (300027, 4)])
            self.assertEqual(sum("build" in c for c in calls), 1)
            self.assertFalse(any("run" == c[2] for c in calls))
            family = json.loads((out / "g" / scheduler.sha256(snapshot) / "family-manifest.json").read_text())
            self.assertEqual([r["games"] for r in family["results"]], [1, 25, 4])

    def test_pack_batch_stops_at_the_first_chunk_that_is_not_fully_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("inputs.json", "season.sqlite", "g.json"):
                (root / name).write_text("{}")
            args = SimpleNamespace(seeds=30, seed_start=300001, packs=root / "packs")
            snap = {"schedule": {"game_id": "g"}, "snapshot_sha256": "sealed-g"}
            calls = []

            def execute(cmd, env, log):
                calls.append(cmd)
                Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(
                    {"run_status": "incomplete", "summary": {"valid_full_games": 0}}))
                return 0
            run = root / "results" / "v1-reconciled"
            rc = scheduler.run_pack(args, "v1-reconciled", root / "g.json", snap, root / "inputs.json",
                                    root / "season.sqlite", run, {}, execute, root / "run.log")
            self.assertEqual(rc, 1)
            self.assertEqual(len(calls), 1)
            manifest = json.loads((run / "manifest.v1-reconciled.json").read_text())
            self.assertEqual(manifest["status"], "failed")
            self.assertFalse(scheduler.pack_run_completed(run / "manifest.v1-reconciled.json", root / "inputs.json",
                                                          "v1-reconciled", snap, args))

    def test_pack_chunks_run_on_the_run_host_with_the_same_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packs = root / "packs"
            packs.mkdir()
            (packs / "registry.json").write_text(json.dumps({"packages": [
                {"model_id": "v1-reconciled", "package": "v1.slcpkg"}, {"model_id": "v2", "package": "v2.slcpkg"}]}))
            kicker = root / "kicker.json"
            inputs = root / "inputs.json"
            inputs.write_text(json.dumps({"artifacts": {"--playcall-fg-kicker": {"path": str(kicker)},
                                                        "--playcall-artifact": {"path": "/not/a/game/input"}}}))
            data, snapshot = root / "season.sqlite", root / "g.json"
            for path in (data, snapshot):
                path.write_text("{}")
            args = SimpleNamespace(seeds=1, seed_start=300001, packs=packs, run_host="fast",
                                   remote_repo="/root/lp-slc-runner", remote_python="/py")
            snap = {"schedule": {"game_id": "g"}, "snapshot_sha256": "sealed-g"}
            calls = []

            def execute(cmd, env, log):
                calls.append(cmd)
                if cmd[0] == "rsync" and cmd[-1] != "fast:/":
                    Path(cmd[-1]).write_text(json.dumps({"run_status": "complete",
                                                         "summary": {"valid_full_games": 1}}))
                return 0
            run = root / "results" / "v1-reconciled"
            with patch.object(scheduler, "check_run_host") as checked:
                rc = scheduler.run_pack(args, "v1-reconciled", snapshot, snap, inputs, data, run,
                                        {"OMP_NUM_THREADS": "1"}, execute, root / "run.log")
            self.assertEqual(rc, 0)
            checked.assert_called_once()
            push, mkdir, remote, pull = calls
            self.assertEqual(push[-1], "fast:/")
            self.assertEqual(set(push[2:-1]), {str(p) for p in (snapshot, inputs, data, Path(str(data) + ".json"),
                                                                 packs / "registry.json", kicker, packs / "v1.slcpkg",
                                                                 packs / "v1.slcpkg.sha256")})
            self.assertEqual(remote[:4], ["ssh", "-o", "BatchMode=yes", "fast"])
            self.assertIn("OMP_NUM_THREADS=1 /py /root/lp-slc-runner/scripts/nfl_sequence/slc_cli.py simulate", remote[4])
            out = str(run / "seed-300001-300001.json")
            self.assertEqual(pull[-2:], ["fast:" + out, out])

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
