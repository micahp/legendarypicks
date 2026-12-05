"""Far-window UFC card harvest: identity only, 90 days ahead, one lock with the near job.

The near job (run_ufc_current_card_ingest) owns the 21-day window and the UFCStats history
fetch. The far job only harvests fighters we do not hold, so a fight booked 2 to 3 months out
gets its fighters into `players` before the near window reaches it. It never fetches UFCStats.
"""

import datetime as dt
import os
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock

import history_refresh_common as common
import run_ufc_current_card_ingest as near
import run_ufc_far_card_ingest as far
from ingest_ufc_fight_stats import roster


def _fight(home_id, home, away_id, away):
    return {
        "home": {"id": home_id, "name": home},
        "away": {"id": away_id, "name": away},
        "event_id": "600060620",
        "game_id": "401887532",
    }


def _schema(con):
    con.execute(
        "CREATE TABLE players(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,"
        " team TEXT, league TEXT NOT NULL, espn_id TEXT, active INTEGER DEFAULT 1,"
        " updated_at TEXT, UNIQUE(espn_id, league))"
    )
    con.execute(
        "CREATE TABLE name_alias(id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " player_id INTEGER NOT NULL REFERENCES players(id), alias_norm TEXT NOT NULL,"
        " UNIQUE(player_id, alias_norm))"
    )


class HarvestWriterTests(unittest.TestCase):
    """Writer 1 of 5: the harvest must not store the opponent as the team or force active=1."""

    def test_harvested_rows_have_no_team_and_no_forced_active(self):
        con = sqlite3.connect(":memory:")
        _schema(con)
        plan = roster.build_harvest_plan(
            con, today=dt.date(2026, 8, 24), emit=lambda _m: None,
            fetch=lambda s, e: ({"2026-08-29": [_fight("4569549", "Umar Nurmagomedov",
                                                       "3151289", "Song Yadong")]}, 1),
        )
        self.assertEqual(roster.apply_harvest(con, plan), 2)
        rows = con.execute(
            "SELECT espn_id, team, active FROM players WHERE league='ufc' ORDER BY espn_id"
        ).fetchall()
        self.assertEqual(rows, [("3151289", None, None), ("4569549", None, None)])


class FarWindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.db = os.path.join(self.tmp, "picks.test.db")
        con = sqlite3.connect(self.db)
        _schema(con)
        con.commit()
        con.close()
        self.today = dt.date(2026, 12, 5)

    def _fetch_recorder(self, games_by_day):
        calls = []

        def fetch(start, end):
            calls.append((start, end))
            return games_by_day, 1

        return fetch, calls

    def test_far_window_is_today_through_ninety_days(self):
        fetch, calls = self._fetch_recorder({})
        far.run_far_harvest(self.db, now=dt.datetime(2026, 12, 5, 12), emit=lambda _m: None,
                            fetch=fetch)
        self.assertEqual(calls, [("2026-12-05", (self.today + dt.timedelta(days=90)).isoformat())])

    def test_near_window_is_unchanged(self):
        # The near job keeps its 14 back / 21 ahead harvest window. Pinned so a shared
        # helper cannot widen the job every 6 hours.
        self.assertEqual(near.HARVEST_LOOKBACK_DAYS, 14)
        self.assertEqual(near.HARVEST_LOOKAHEAD_DAYS, 21)

    def test_far_and_near_share_one_lock_file(self):
        self.assertEqual(far.lock_path_for(self.db), near.lock_path_for(self.db))
        self.assertTrue(far.lock_path_for(self.db).endswith(".ufc-run.lock"))

    def test_far_job_never_fetches_ufcstats(self):
        fetch, _ = self._fetch_recorder({})
        with mock.patch.object(near, "UfcStatsClient", side_effect=AssertionError("UFCStats")):
            far.run_far_harvest(self.db, now=dt.datetime(2026, 12, 5, 12), emit=lambda _m: None,
                                fetch=fetch)

    def test_dry_run_writes_nothing(self):
        games = {"2027-01-16": [_fight("4569549", "Umar Nurmagomedov", "3151289", "Song Yadong")]}
        fetch, _ = self._fetch_recorder(games)
        before = sqlite3.connect(self.db).execute("SELECT COUNT(*) FROM players").fetchone()[0]
        result = far.run_far_harvest(self.db, now=dt.datetime(2026, 12, 5, 12),
                                     emit=lambda _m: None, fetch=fetch, apply=False)
        after = sqlite3.connect(self.db).execute("SELECT COUNT(*) FROM players").fetchone()[0]
        self.assertEqual((before, after), (0, 0))
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(result["would_harvest"], 2)

    def test_apply_backs_up_then_inserts_the_far_fighters(self):
        games = {"2027-01-16": [_fight("4569549", "Umar Nurmagomedov", "3151289", "Song Yadong")]}
        fetch, _ = self._fetch_recorder(games)
        with mock.patch.object(far.common, "backup_database", wraps=common.backup_database) as bk:
            result = far.run_far_harvest(self.db, now=dt.datetime(2026, 12, 5, 12),
                                         emit=lambda _m: None, fetch=fetch)
        self.assertEqual(bk.call_count, 1)
        self.assertEqual(result["status"], "applied")
        held = dict(sqlite3.connect(self.db).execute(
            "SELECT espn_id, name FROM players WHERE league='ufc'").fetchall())
        self.assertEqual(held, {"4569549": "Umar Nurmagomedov", "3151289": "Song Yadong"})

    def test_a_second_run_of_the_same_window_inserts_nothing(self):
        games = {"2027-01-16": [_fight("4569549", "Umar Nurmagomedov", "3151289", "Song Yadong")]}
        fetch, _ = self._fetch_recorder(games)
        far.run_far_harvest(self.db, now=dt.datetime(2026, 12, 5, 12), emit=lambda _m: None,
                            fetch=fetch)
        second = far.run_far_harvest(self.db, now=dt.datetime(2026, 12, 5, 12),
                                     emit=lambda _m: None, fetch=fetch)
        self.assertEqual(second["status"], "current")


if __name__ == "__main__":
    unittest.main()
