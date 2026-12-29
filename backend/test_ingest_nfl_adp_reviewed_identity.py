"""The ADP snapshot and the reviewed NFL identity list.

ESPN's fantasy universe lists Billy Kilmer (born 1939, last season 1978) on
Washington under ESPN id 2548591. The crosswalk has no ESPN id for him, and our
Billy Kilmer/WSH row holds his register id KIL638910, so the identity check can
never confirm the match. Before the reviewed entry existed, that refusal rolled
back the whole snapshot every day. The guard itself must stay strict for every
id that is not reviewed.
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))

import ingest_nfl_adp  # noqa: E402
import nfl_identity  # noqa: E402

TEAMS = [
    "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN", "DET",
    "GB", "HOU", "IND", "JAX", "KC", "LV", "LAC", "LAR", "MIA", "MIN", "NE",
    "NO", "NYG", "NYJ", "PHI", "PIT", "SF", "SEA", "TB", "TEN", "WSH",
]
PRO_TEAMS = {i + 1: abbr for i, abbr in enumerate(TEAMS)}
WSH = TEAMS.index("WSH") + 1


def _dst(pro_team_id):
    return {
        "id": -16000 - pro_team_id, "fullName": f"{PRO_TEAMS[pro_team_id]} D/ST",
        "defaultPositionId": 16, "proTeamId": pro_team_id,
        "ownership": {"averageDraftPosition": 150.0, "percentOwned": 50.0},
        "draftRanksByRankType": {"PPR": {"rank": pro_team_id}, "STANDARD": {"rank": pro_team_id}},
    }


def _skill(espn_id, name, pro_team_id, adp, injury=None):
    return {
        "id": espn_id, "fullName": name, "defaultPositionId": 2, "proTeamId": pro_team_id,
        "active": True, "injuryStatus": injury,
        "ownership": {"averageDraftPosition": adp, "percentOwned": 10.0},
        "draftRanksByRankType": {"PPR": {"rank": 5}, "STANDARD": {"rank": 6}},
    }


class ReviewedFileTests(unittest.TestCase):
    def test_committed_file_lists_kilmer_against_his_register_id(self):
        reviewed = nfl_identity.load_espn_not_current()
        self.assertIn("2548591", reviewed)
        with open(nfl_identity.REVIEWED, encoding="utf-8") as handle:
            entry = json.load(handle)["espn_not_current"]["2548591"]
        self.assertEqual("KIL638910", entry["nflverse_gsis_id"])

    def test_an_entry_without_evidence_is_refused(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({"espn_not_current": {"123": {"reason": "says so"}}}, handle)
        try:
            with self.assertRaises(nfl_identity.IdentityCrosswalkError):
                nfl_identity.load_espn_not_current(handle.name)
        finally:
            os.unlink(handle.name)


class AdpReviewedIdentityTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.db_path = handle.name
        with sqlite3.connect(self.db_path) as con:
            con.execute(
                """CREATE TABLE players(
                     id INTEGER PRIMARY KEY, name TEXT, league TEXT, team TEXT,
                     position TEXT, entity_type TEXT, espn_id TEXT, nfl_gsis_id TEXT,
                     active INTEGER, updated_at TEXT,
                     injury_status TEXT, last_news_date TEXT)"""
            )
            for i, abbr in enumerate(TEAMS, start=1):
                con.execute(
                    "INSERT INTO players(id,name,league,team,entity_type,espn_id,active)"
                    " VALUES(?,?,'nfl',?,'team_defense',?,0)", (i, f"{abbr} D/ST", abbr, str(-16000 - i)))
            con.execute(
                "INSERT INTO players(id,name,league,team,position,espn_id,active)"
                " VALUES(100,'Current Back','nfl','ARI','RB','4000001',1)")
            con.execute(
                "INSERT INTO players(id,name,league,team,position,nfl_gsis_id,active)"
                " VALUES(200,'Billy Kilmer','nfl','WSH','QB','KIL638910',0)")
        self.feed = [_dst(t) for t in PRO_TEAMS] + [
            _skill(4000001, "Current Back", 1, 12.0, injury="QUESTIONABLE"),
            _skill(2548591, "Billy Kilmer", WSH, None),
        ]
        self._db = mock.patch.object(ingest_nfl_adp, "DB", self.db_path)
        self._db.start()

    def tearDown(self):
        self._db.stop()
        os.unlink(self.db_path)

    def _run(self, feed, reviewed):
        with mock.patch.object(ingest_nfl_adp, "_build_pro_team_map", return_value=PRO_TEAMS), \
             mock.patch.object(ingest_nfl_adp, "_fetch_all", return_value=feed), \
             mock.patch.object(ingest_nfl_adp, "load_espn_to_gsis", return_value=({}, set())), \
             mock.patch.object(ingest_nfl_adp, "load_espn_not_current", return_value=reviewed):
            ingest_nfl_adp.ingest()

    def test_reviewed_entry_is_left_out_and_the_snapshot_lands(self):
        self._run(self.feed, nfl_identity.load_espn_not_current())
        with sqlite3.connect(self.db_path) as con:
            adp = dict(con.execute("SELECT player_id, adp FROM nfl_adp WHERE season=2026"))
            kilmer = con.execute("SELECT espn_id, nfl_gsis_id, active FROM players WHERE id=200").fetchone()
            named = con.execute("SELECT COUNT(*) FROM players WHERE name='Billy Kilmer'").fetchone()[0]
            injury = con.execute("SELECT injury_status FROM players WHERE id=100").fetchone()[0]
        self.assertEqual(12.0, adp[100])
        self.assertEqual("QUESTIONABLE", injury)          # the rest of the load committed
        self.assertEqual(32, sum(1 for pid in adp if pid <= 32))
        self.assertNotIn(200, adp)
        self.assertEqual((None, "KIL638910", 0), kilmer)  # never bound, never activated
        self.assertEqual(1, named)                        # no second Billy Kilmer

    def test_without_the_entry_the_guard_still_stops_everything(self):
        with self.assertRaisesRegex(RuntimeError, "refusing ADP name\\+team identity backfill for 'Billy Kilmer'"):
            self._run(self.feed, {})
        with sqlite3.connect(self.db_path) as con:
            self.assertIsNone(con.execute(
                "SELECT 1 FROM sqlite_master WHERE name='nfl_adp'").fetchone())
            self.assertIsNone(con.execute("SELECT injury_status FROM players WHERE id=100").fetchone()[0])

    def test_any_other_unconfirmable_id_still_stops_everything(self):
        feed = self.feed + [_skill(5000001, "Name Only", WSH, 200.0)]
        with sqlite3.connect(self.db_path) as con:
            con.execute("INSERT INTO players(name,league,team,position,nfl_gsis_id,active)"
                        " VALUES('Name Only','nfl','WSH','WR','00-0099999',1)")
        with self.assertRaisesRegex(RuntimeError, "'Name Only': unverified_published_espn_id"):
            self._run(feed, nfl_identity.load_espn_not_current())


if __name__ == "__main__":
    unittest.main()
