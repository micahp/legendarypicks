"""Focused checks: the scheduled refresh captures before it freezes or projects."""
import datetime as dt
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import capture_nfl_opportunity_sources as capture
import refresh_nfl_opportunity_projections as refresh

NOW = dt.datetime(2026, 12, 2, 2, 30, tzinfo=dt.timezone.utc)


class FakeFetch:
    def __init__(self):
        self.urls = []

    def json(self, url, ttl=None):
        self.urls.append(url)
        return {"timestamp": "2026-12-02T02:31:00Z", "team": {"abbreviation": "X", "id": "1"}, "athletes": []}


class CaptureTests(unittest.TestCase):
    def test_writes_every_input_under_new_stamp_and_requests_each_team_once(self):
        def fake_download(url, path):
            Path(path).write_bytes(b"x")
            return "0" * 64
        fetch = FakeFetch()
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(capture.snapshot_builder, "download", side_effect=fake_download):
            out = Path(directory) / "cap"
            result = capture.capture(2026, out, now=NOW, fetch=fetch)
            names = sorted(p.name for p in out.iterdir())
        stamp = "20261202T023000Z"
        self.assertIn(f"games.{stamp}.csv", names)
        self.assertIn(f"depth_charts_2026.{stamp}.parquet", names)
        self.assertEqual(len([n for n in names if n.startswith("espn_roster_")]), 32)
        self.assertEqual(len(fetch.urls), 32)
        self.assertEqual(len(set(fetch.urls)), 32)
        self.assertEqual(result["espn_requests"], 32)
        self.assertNotIn("LAR", [n.split(".")[0].removeprefix("espn_roster_") for n in names])

    def test_roster_stamp_never_later_than_espn_timestamp(self):
        # ESPN's payload can be dated seconds before our request; the builder rejects a later stamp.
        class EarlyFetch(FakeFetch):
            def json(self, url, ttl=None):
                payload = super().json(url, ttl)
                payload["timestamp"] = "2026-12-02T02:29:58Z"
                return payload
        def fake_download(url, path):
            Path(path).write_bytes(b"x")
            return "0" * 64
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(capture.snapshot_builder, "download", side_effect=fake_download):
            out = Path(directory) / "cap"
            capture.capture(2026, out, now=NOW, fetch=EarlyFetch())
            rosters = [p.name for p in out.iterdir() if p.name.startswith("espn_roster_")]
        self.assertEqual(len(rosters), 32)
        self.assertTrue(all(name.endswith(".20261202T022958Z.json") for name in rosters))

    def test_refuses_existing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileExistsError):
                capture.capture(2026, Path(directory), now=NOW, fetch=FakeFetch())


class RefreshOrderTests(unittest.TestCase):
    def _run(self, fail_at=None):
        calls = []

        def runner(argv, **kwargs):
            name = Path(argv[1]).name
            calls.append(name)
            code = 1 if name == fail_at else 0
            return subprocess.CompletedProcess(argv, code, stdout="{}", stderr="boom" if code else "")

        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(refresh, "resolve_scope", return_value=(2026, 13)):
            if fail_at is None:
                result = refresh.refresh("db.sqlite", directory, now=NOW, runner=runner)
                self.assertTrue(result["capture_dir"].startswith(directory))
                self.assertIn("opportunity-slate-2026-w13-20261202T023000Z.json", result["slate"])
            else:
                with self.assertRaisesRegex(RuntimeError, "step failed"):
                    refresh.refresh("db.sqlite", directory, now=NOW, runner=runner)
        return calls

    def test_capture_runs_before_freeze_and_projection(self):
        self.assertEqual(self._run(), [
            "capture_nfl_opportunity_sources.py",
            "build_nfl_opportunity_slate.py",
            "nfl_fantasy_projection_job.py",
        ])

    def test_failed_capture_stops_before_any_projection(self):
        self.assertEqual(self._run(fail_at="capture_nfl_opportunity_sources.py"),
                         ["capture_nfl_opportunity_sources.py"])

    def test_failed_freeze_stops_before_projection(self):
        self.assertEqual(self._run(fail_at="build_nfl_opportunity_slate.py"),
                         ["capture_nfl_opportunity_sources.py", "build_nfl_opportunity_slate.py"])


class ScopeTests(unittest.TestCase):
    def test_resolves_upcoming_week_from_schedule(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "db.sqlite"
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE nfl_schedule(game_id,season,week,game_type,gameday,gametime,"
                        "home_score,away_score)")
            con.execute("INSERT INTO nfl_schedule VALUES('g12','2026',12,'REG','2026-11-26','13:00',20,17)")
            con.execute("INSERT INTO nfl_schedule VALUES('g13','2026',13,'REG','2026-12-03','20:15',NULL,NULL)")
            con.commit()
            con.close()
            self.assertEqual(refresh.resolve_scope(str(path), NOW), (2026, 13))


if __name__ == "__main__":
    unittest.main()
