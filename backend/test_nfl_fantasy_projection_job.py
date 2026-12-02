import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

import nfl_fantasy_projection_job as job


def stats(**changes):
    return dict(dict.fromkeys(job.model.CORE + ("intc", "fum_lost"), 0), **changes)


class FantasyProjectionJobTest(unittest.TestCase):
    def setUp(self):
        self.dbfile = tempfile.NamedTemporaryFile(prefix="opfv1-job-", suffix=".db", delete=False)
        self.dbfile.close()
        self.inputfile = tempfile.NamedTemporaryFile(prefix="opfv1-input-", suffix=".json", delete=False)
        self.inputfile.close()
        self.addCleanup(lambda: os.path.exists(self.dbfile.name) and os.unlink(self.dbfile.name))
        self.addCleanup(lambda: os.path.exists(self.inputfile.name) and os.unlink(self.inputfile.name))
        con = sqlite3.connect(self.dbfile.name)
        con.executescript("""
            CREATE TABLE model_runs (run_id TEXT PRIMARY KEY, league TEXT, season INTEGER, week INTEGER, model TEXT,
                model_version TEXT, started_at TEXT, finished_at TEXT, params_json TEXT, status TEXT, error TEXT);
            CREATE TABLE players (id INTEGER, position TEXT, league TEXT);
            CREATE TABLE nfl_schedule (game_id TEXT, season INTEGER, week INTEGER, away_team TEXT, home_team TEXT,
                game_type TEXT, gameday TEXT, gametime TEXT, home_score INTEGER, away_score INTEGER);
            CREATE TABLE player_game_logs (player_id INTEGER, team TEXT, game_id TEXT, stats TEXT,
                league TEXT, source TEXT, season INTEGER);
        """)
        rosters = {}
        for team, offset in (("A", 0), ("B", 10)):
            roster = []
            for index, position in enumerate(("QB", "RB", "WR", "TE"), 1):
                pid = offset + index
                con.execute("INSERT INTO players VALUES (?,?,'nfl')", (pid, position))
                roster.append({"player_id": pid, "position": position, "availability": "available",
                               "depth_rank": index})
            rosters[team] = roster
        for season, week in ((2025, 1), (2026, 1)):
            game_id = f"{season}_{week:02d}_A_B"
            con.execute("INSERT INTO nfl_schedule VALUES (?,?,?,'A','B','REG','2026-09-13','13:00',NULL,NULL)",
                        (game_id, season, week))
            for team, offset in (("A", 0), ("B", 10)):
                for index, line in enumerate((
                    stats(att=30, cmp=20, pass_yds=240, pass_td=2, intc=1),
                    stats(carries=18, rush_yds=80, rush_td=1, targets=4, rec=3, rec_yds=20),
                    stats(targets=10, rec=8, rec_yds=100, rec_td=1),
                    stats(targets=8, rec=7, rec_yds=105, rec_td=1)), 1):
                    con.execute("INSERT INTO player_game_logs VALUES (?,?,?,?, 'nfl','nflverse_weekly',?)",
                                (offset + index, team, game_id, json.dumps(line), season))
        con.execute("INSERT INTO nfl_schedule VALUES ('2026_02_A_B',2026,2,'A','B','REG',"
                    "'2026-09-20','13:00',NULL,NULL)")
        con.commit()
        con.close()
        self.slate = {"season": 2026, "week": 2, "as_of": "2026-09-20T11:00:00-04:00",
                      "source_status": "prospective_verified", "sources": {"schedule": {"sha256": "s"}},
                      "games": [{"game_id": "2026_02_A_B", "away": "A", "home": "B",
                                 "kickoff": "2026-09-20T13:00:00-04:00", "rosters": rosters}]}
        with open(self.inputfile.name, "w") as handle:
            json.dump(self.slate, handle)

    def test_status_label_alone_is_not_source_evidence(self):
        with self.assertRaisesRegex(ValueError, "raw source directory required"):
            job.verify_sources(self.dbfile.name, self.slate, job.lifecycle.instant("2026-09-20T15:30Z"))

    def test_refuses_late_or_stale_persistence(self):
        for now in ("2026-09-20T17:00:00Z", "2026-09-19T15:00:00Z", "2026-09-22T16:00:00Z"):
            with mock.patch.object(job.lifecycle, "utcnow", return_value=job.lifecycle.instant(now)), \
                    mock.patch.object(job, "verify_sources"):
                with self.assertRaises(ValueError):
                    job.run(self.dbfile.name, self.inputfile.name)
        con = sqlite3.connect(self.dbfile.name)
        self.assertEqual(0, con.execute("SELECT COUNT(*) FROM nfl_fantasy_projection_runs").fetchone()[0])
        con.close()

    def test_append_only_run_persists_all_formats_and_manifest_hashes(self):
        with mock.patch.object(job.lifecycle, "utcnow", return_value=job.lifecycle.instant("2026-09-20T15:30:00Z")), \
                mock.patch.object(job, "verify_sources"):
            first = job.run(self.dbfile.name, self.inputfile.name)
            second = job.run(self.dbfile.name, self.inputfile.name)
        self.assertEqual(24, first["rows"])
        self.assertNotEqual(first["run_id"], second["run_id"])
        con = sqlite3.connect(self.dbfile.name)
        runs = con.execute("SELECT COUNT(*) FROM nfl_fantasy_projection_runs").fetchone()[0]
        rows = con.execute("SELECT scoring_format,COUNT(*) FROM nfl_fantasy_projections "
                            "GROUP BY scoring_format ORDER BY scoring_format").fetchall()
        saved = con.execute("SELECT input_sha256,stats_json FROM nfl_fantasy_projections LIMIT 1").fetchone()
        con.close()
        self.assertEqual(2, runs)
        self.assertEqual([("half_ppr", 16), ("ppr", 16), ("standard", 16)], rows)
        self.assertEqual(first["input_sha256"], saved[0])
        self.assertIn('"rec"', saved[1])


if __name__ == "__main__":
    unittest.main()
