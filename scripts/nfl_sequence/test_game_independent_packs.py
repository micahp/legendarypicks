"""Game-independent packs: the build defers the season blend, the runtime repeats it per game from pinned inputs."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import types
from pathlib import Path
import unittest

import compile_portable_pack
import export_season_data
import simulate_portable_pack
from portable_model_pack import ModelPackError


def _fake_season_layers(calls):
    module = types.ModuleType("season_layers")

    class Evidence:
        def __init__(self, db, game, kickoff, n0):
            self.db, self.game, self.kickoff, self.n0 = db, game, kickoff, n0

        @classmethod
        def for_target(cls, db, season, target_game_id, kickoff, n0=4.0):
            calls.append(("for_target", target_game_id, n0))
            return cls(db, target_game_id, kickoff, n0)

        def manifest(self):
            return {"target_game_id": self.game, "cutoff": self.kickoff.isoformat()}

    def check_score_source(db, evidence, path=None, expected_sha256=None):
        calls.append(("check_score_source", path, expected_sha256))
        return {"path": path, "sha256": expected_sha256}

    def apply(ref, db, evidence, known_clean_only=False):
        calls.append(("apply", evidence.game, known_clean_only))
        ref.blended = getattr(ref, "blended", 0) + 1

    module.Evidence, module.check_score_source, module.apply = Evidence, check_score_source, apply
    return module


class DeferredSeasonBlendTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.saved = sys.modules.get("season_layers")
        sys.modules["season_layers"] = _fake_season_layers(self.calls)

    def tearDown(self):
        if self.saved is None:
            sys.modules.pop("season_layers", None)
        else:
            sys.modules["season_layers"] = self.saved

    def test_build_records_the_models_own_call_and_skips_the_blend(self):
        captured = {}
        compile_portable_pack._defer_season_adaptation(captured)
        layers = sys.modules["season_layers"]
        evidence = layers.Evidence.for_target("db", 2026, "2026_14_BUF_GB", "kickoff", n0=4.0)
        ref = types.SimpleNamespace()
        layers.apply(ref, "db", evidence, known_clean_only=True)
        self.assertFalse(hasattr(ref, "blended"))
        self.assertEqual(captured["season_evidence_args"], {"args": [], "kwargs": {"n0": 4.0}})
        self.assertEqual(captured["season_apply_args"], {"args": [], "kwargs": {"known_clean_only": True}})
        with self.assertRaises(ModelPackError):
            layers.apply(ref, "db", evidence, known_clean_only=True)

    def test_engine_without_season_layers_is_left_alone(self):
        sys.modules.pop("season_layers")
        captured = {}
        original = sys.path[:]
        sys.path[:] = [p for p in sys.path if not (Path(p) / "season_layers.py").exists()]
        try:
            compile_portable_pack._defer_season_adaptation(captured)
        finally:
            sys.path[:] = original
        self.assertEqual(captured, {})

    def test_runtime_repeats_the_blend_for_the_target_game(self):
        overlays = {"season_adaptation": {"evidence": {"args": [], "kwargs": {"n0": 4.0}},
                                          "apply": {"args": [], "kwargs": {"known_clean_only": True}}}}
        with tempfile.TemporaryDirectory() as temp:
            score = Path(temp) / "play_by_play_2026.parquet"
            score.write_bytes(b"scores")
            inputs = {"season_data": Path(temp) / "season.sqlite", "season_score_file": score}
            ref = types.SimpleNamespace(contextual_sampler=types.SimpleNamespace())
            snapshot = {"schedule": {"season": 2026, "week": 14, "game_id": "2026_14_PIT_JAX",
                                     "scheduled_kickoff_utc": "2026-12-15T01:15:00Z"}}
            applied = {}
            simulate_portable_pack._apply_game_overlays(ref, snapshot, overlays, inputs, "tables", applied)
            self.assertEqual(self.calls, [])
            simulate_portable_pack._apply_game_overlays(ref, snapshot, overlays, inputs, "season", applied)
        self.assertEqual(ref.blended, 1)
        self.assertEqual([c[0] for c in self.calls], ["for_target", "check_score_source", "apply"])
        self.assertEqual(self.calls[0][1:], ("2026_14_PIT_JAX", 4.0))
        self.assertEqual(self.calls[1][2], hashlib.sha256(b"scores").hexdigest())
        self.assertEqual(applied["season_adaptation"]["target_game_id"], "2026_14_PIT_JAX")

    def test_runtime_refuses_a_blend_without_its_inputs(self):
        overlays = {"season_adaptation": {"evidence": {"args": [], "kwargs": {}}, "apply": {"args": [], "kwargs": {}}}}
        ref = types.SimpleNamespace(contextual_sampler=types.SimpleNamespace())
        snapshot = {"schedule": {"season": 2026, "week": 14, "game_id": "g", "scheduled_kickoff_utc": "2026-12-15T01:15:00Z"}}
        with self.assertRaisesRegex(ModelPackError, "GAME_INPUT_REQUIRED: season_data"):
            simulate_portable_pack._apply_game_overlays(ref, snapshot, overlays, {}, "season", {})


class SnapUpdateOverlayTest(unittest.TestCase):
    def test_snap_update_is_recomputed_for_the_runtime_rosters(self):
        seen = {}
        snap_update = types.ModuleType("snap_update")

        class SnapCounts:
            season, team_snaps = 2026, {("PIT", 13): 1, ("JAX", 13): 1}

            @classmethod
            def load(cls, path, sha):
                seen["load"] = (path, sha)
                return cls()

        def apply(field, snaps, week, rosters, player_n0, group_n0):
            seen["apply"] = (week, sorted(rosters), player_n0, group_n0)
            return {"snap_counts_sha256": "abc"}

        snap_update.SnapCounts, snap_update.apply = SnapCounts, apply
        team_codes = types.ModuleType("nfl_team_codes")
        team_codes.TeamKeyed = dict
        saved = {name: sys.modules.get(name) for name in ("snap_update", "nfl_team_codes")}
        sys.modules.update(snap_update=snap_update, nfl_team_codes=team_codes)
        try:
            with tempfile.TemporaryDirectory() as temp:
                counts = Path(temp) / "counts.json"
                counts.write_text("{}")
                sampler = types.SimpleNamespace(participation_field=object(), participation_snap_update={"old": 1})
                ref = types.SimpleNamespace(contextual_sampler=sampler)
                snapshot = {"schedule": {"season": 2026, "week": 14, "game_id": "2026_14_PIT_JAX"},
                            "rosters": {"home": {"team": "JAX", "players": []}, "away": {"team": "PIT", "players": []}}}
                applied = {}
                simulate_portable_pack._apply_game_overlays(
                    ref, snapshot, {"participation_snap_update": {"player_n0": 1.0, "group_n0": 8.0}},
                    {"participation_snap_counts": counts}, "tables", applied)
        finally:
            for name, module in saved.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module
        self.assertEqual(seen["apply"], (14, ["JAX", "PIT"], 1.0, 8.0))
        self.assertEqual(sampler.participation_snap_update, {"snap_counts_sha256": "abc"})
        self.assertEqual(applied, {"participation_snap_update": "abc"})


class PinnedInputGuardTest(unittest.TestCase):
    def test_guard_admits_only_the_pinned_inputs_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            allowed = Path(temp) / "season.sqlite"
            other = Path(temp) / "source.sqlite"
            for path in (allowed, other):
                con = sqlite3.connect(path)
                con.execute("CREATE TABLE t (x)")
                con.commit()
                con.close()
            code = (
                "import sqlite3, sys\n"
                "import simulate_portable_pack as m\n"
                "m._forbid_source_table_reads([sys.argv[1]])\n"
                "sqlite3.connect('file:' + sys.argv[1] + '?mode=ro', uri=True).execute('SELECT * FROM t')\n"
                "sqlite3.connect(sys.argv[1]).execute('SELECT * FROM t')\n"
                "for target, kwargs in (('file:' + sys.argv[1] + '?mode=rw', {'uri': True}), (sys.argv[2], {})):\n"
                "    try:\n        sqlite3.connect(target, **kwargs)\n"
                "    except RuntimeError:\n        pass\n"
                "    else:\n        sys.exit(3)\n"
                "try:\n    sqlite3.connect(sys.argv[1]).execute('INSERT INTO t VALUES (1)')\n"
                "except sqlite3.OperationalError:\n    pass\n"
                "else:\n    sys.exit(4)\n")
            env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
            result = subprocess.run([sys.executable, "-c", code, str(allowed), str(other)],
                                    cwd=str(Path(__file__).resolve().parent), env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_pinned_input_hash_is_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "kicker.json"
            path.write_text("{}")
            self.assertEqual(simulate_portable_pack._pinned_game_input(path, hashlib.sha256(b"{}").hexdigest()),
                             path.resolve())
            with self.assertRaisesRegex(ModelPackError, "GAME_INPUT_HASH_MISMATCH"):
                simulate_portable_pack._pinned_game_input(path, "0" * 64)


class SeasonDataExportTest(unittest.TestCase):
    def _source(self, path):
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE nfl_schedule (game_id TEXT, season INTEGER)")
        con.execute("CREATE TABLE nfl_pbp (game_id TEXT, season INTEGER, play_id INTEGER)")
        con.execute("CREATE TABLE nfl_hist_ftn_charting (game_id TEXT, season INTEGER)")
        con.execute("CREATE TABLE players (nfl_gsis_id TEXT, league TEXT)")
        con.execute("CREATE TABLE props (x)")
        con.executemany("INSERT INTO nfl_schedule VALUES (?, ?)", [("2025_01_A_B", 2025), ("2026_01_A_B", 2026)])
        con.executemany("INSERT INTO nfl_pbp VALUES (?, ?, ?)", [("2025_01_A_B", 2025, 1), ("2026_01_A_B", 2026, 1),
                                                                 ("2026_01_A_B", 2026, 2)])
        con.executemany("INSERT INTO players VALUES (?, ?)", [("00-1", "nfl"), ("x", "nba")])
        con.commit()
        con.close()

    def test_export_holds_only_the_season_and_nfl_players(self):
        with tempfile.TemporaryDirectory() as temp:
            source, out = Path(temp) / "source.sqlite", Path(temp) / "season-2026.sqlite"
            self._source(source)
            manifest = export_season_data.export(source, 2026, out)
            con = sqlite3.connect(out)
            tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            self.assertEqual(tables, {"nfl_schedule", "nfl_pbp", "nfl_hist_ftn_charting", "players"})
            self.assertEqual(con.execute("SELECT DISTINCT season FROM nfl_pbp").fetchall(), [(2026,)])
            self.assertEqual(con.execute("SELECT nfl_gsis_id FROM players").fetchall(), [("00-1",)])
            con.close()
            self.assertEqual(manifest["tables"]["nfl_pbp"]["rows"], 2)
            self.assertEqual(manifest["sha256"], export_season_data.sha256(out))
            self.assertEqual(json.loads(Path(str(out) + ".json").read_text()), manifest)
            with self.assertRaises(FileExistsError):
                export_season_data.export(source, 2026, out)

    def test_a_season_without_rows_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.sqlite"
            self._source(source)
            with self.assertRaisesRegex(ValueError, "SEASON_HAS_NO_ROWS"):
                export_season_data.export(source, 2027, Path(temp) / "season-2027.sqlite")


if __name__ == "__main__":
    unittest.main()
