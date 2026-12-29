"""Scenarios from the 2026-12-28 review of the Billy Kilmer fix.

1. Kilmer's row already carries ESPN id 2548591: roster sync must not reactivate him.
2. A historical row spells the team WAS while ESPN spells it WSH: the ADP ingest must
   find that row (and run the identity check on it), never mint a duplicate active player.
3. A roster sync that does not apply must fail its step, so the daily job cannot report
   zero failures.
Each test fails on d0b36310 and passes with the fix. Nobody is skipped: only the one
reviewed ESPN id is treated differently, and the identity guard stays strict.
"""
import os
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import espn_client  # noqa: E402
import ingest_nfl_adp  # noqa: E402
import nfl_identity  # noqa: E402
import roster_sync  # noqa: E402
from roster_membership import create_roster_schema  # noqa: E402

KILMER = "2548591"


class _TempDb(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.db_path = handle.name
        self.con = sqlite3.connect(self.db_path)
        self.con.row_factory = sqlite3.Row

    def tearDown(self):
        self.con.close()
        os.unlink(self.db_path)


class RosterSyncHonoursReviewedEntry(_TempDb):
    def setUp(self):
        super().setUp()
        self.con.execute(
            """CREATE TABLE players(
                 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, league TEXT NOT NULL,
                 team TEXT, position TEXT, espn_id TEXT, nfl_gsis_id TEXT,
                 active INTEGER DEFAULT 1, updated_at TEXT)""")
        self.con.execute(
            "INSERT INTO players(id,name,league,team,position,espn_id,nfl_gsis_id,active)"
            " VALUES(1,'Current Quarterback','nfl','ARI','QB','101','00-0000101',1)")
        create_roster_schema(self.con)
        self.con.commit()
        self._teams = patch.dict(roster_sync._EXPECTED_TEAM_COUNTS, {"nfl": 2})
        self._teams.start()

    def tearDown(self):
        self._teams.stop()
        super().tearDown()

    def _sync(self):
        def roster(_league, team):
            return {
                "ARI": [{"player_id": "101", "name": "Current Quarterback", "position": "QB"}],
                "WSH": [{"player_id": "202", "name": "Current Back", "position": "RB"},
                        {"player_id": KILMER, "name": "Billy Kilmer", "position": "RB"}],
            }[team]
        with patch.object(roster_sync.espn, "team_strength",
                          return_value=[{"abbrev": "ARI"}, {"abbrev": "WSH"}]), \
             patch.object(roster_sync.espn, "roster", side_effect=roster), \
             patch.object(roster_sync, "load_espn_to_gsis",
                          return_value=({"101": "00-0000101"}, set())):
            return roster_sync.sync_league(self.con, "nfl")

    def test_kilmer_with_espn_id_already_bound_is_not_reactivated(self):
        self.con.execute(
            "INSERT INTO players(id,name,league,team,position,espn_id,nfl_gsis_id,active)"
            " VALUES(2,'Billy Kilmer','nfl','WSH','QB',?,'KIL638910',0)", (KILMER,))
        self.con.commit()
        result = self._sync()
        self.assertEqual("complete", result["status"])
        row = self.con.execute("SELECT active, team FROM players WHERE id=2").fetchone()
        self.assertEqual(0, row["active"])
        members = {r[0] for r in self.con.execute("SELECT source_player_key FROM roster_memberships")}
        self.assertNotIn(KILMER, members)
        self.assertEqual({"101", "202"}, members)
        self.assertEqual([KILMER], [r["source_player_key"] for r in result["reviewed_not_current"]])

    def test_kilmer_without_espn_id_is_neither_bound_nor_queued(self):
        self.con.execute(
            "INSERT INTO players(id,name,league,team,position,espn_id,nfl_gsis_id,active)"
            " VALUES(2,'Billy Kilmer','nfl','WAS','QB',NULL,'KIL638910',0)")
        self.con.commit()
        result = self._sync()
        self.assertEqual("complete", result["status"])
        self.assertEqual([], result["unresolved"])
        row = self.con.execute("SELECT espn_id, active FROM players WHERE id=2").fetchone()
        self.assertEqual((None, 0), tuple(row))
        self.assertEqual(1, self.con.execute(
            "SELECT COUNT(*) FROM players WHERE name='Billy Kilmer'").fetchone()[0])


TEAMS = [
    "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN", "DET",
    "GB", "HOU", "IND", "JAX", "KC", "LV", "LAC", "LAR", "MIA", "MIN", "NE",
    "NO", "NYG", "NYJ", "PHI", "PIT", "SF", "SEA", "TB", "TEN", "WSH",
]
PRO_TEAMS = {i + 1: abbr for i, abbr in enumerate(TEAMS)}
WSH = TEAMS.index("WSH") + 1


def _dst(pro_team_id):
    return {"id": -16000 - pro_team_id, "fullName": f"{PRO_TEAMS[pro_team_id]} D/ST",
            "defaultPositionId": 16, "proTeamId": pro_team_id,
            "ownership": {"averageDraftPosition": 150.0, "percentOwned": 50.0},
            "draftRanksByRankType": {"PPR": {"rank": pro_team_id}, "STANDARD": {"rank": pro_team_id}}}


def _skill(espn_id, name, pro_team_id):
    return {"id": espn_id, "fullName": name, "defaultPositionId": 2, "proTeamId": pro_team_id,
            "active": True, "ownership": {"averageDraftPosition": None, "percentOwned": 0.0},
            "draftRanksByRankType": {}}


class AdpMatchesHistoricalTeamSpellings(_TempDb):
    def setUp(self):
        super().setUp()
        self.con.execute(
            """CREATE TABLE players(
                 id INTEGER PRIMARY KEY, name TEXT, league TEXT, team TEXT, position TEXT,
                 entity_type TEXT, espn_id TEXT, nfl_gsis_id TEXT, active INTEGER,
                 updated_at TEXT, injury_status TEXT, last_news_date TEXT)""")
        for i, abbr in enumerate(TEAMS, start=1):
            self.con.execute(
                "INSERT INTO players(id,name,league,team,entity_type,espn_id,active)"
                " VALUES(?,?,'nfl',?,'team_defense',?,0)", (i, f"{abbr} D/ST", abbr, str(-16000 - i)))
        self.con.commit()
        self._db = patch.object(ingest_nfl_adp, "DB", self.db_path)
        self._db.start()

    def tearDown(self):
        self._db.stop()
        super().tearDown()

    def _run(self, feed, crosswalk=None):
        with patch.object(ingest_nfl_adp, "_build_pro_team_map", return_value=PRO_TEAMS), \
             patch.object(ingest_nfl_adp, "_fetch_all", return_value=[_dst(t) for t in PRO_TEAMS] + feed), \
             patch.object(ingest_nfl_adp, "load_espn_to_gsis", return_value=(crosswalk or {}, set())):
            ingest_nfl_adp.ingest()

    def _named(self, name):
        return self.con.execute(
            "SELECT id, team, espn_id, active FROM players WHERE name=? ORDER BY id", (name,)).fetchall()

    def test_was_row_with_an_unconfirmable_gsis_is_refused_not_duplicated(self):
        self.con.execute("INSERT INTO players(id,name,league,team,position,nfl_gsis_id,active)"
                         " VALUES(100,'Old Timer','nfl','WAS','QB','OLD100000',0)")
        self.con.commit()
        with self.assertRaisesRegex(RuntimeError, "'Old Timer': unverified_published_espn_id"):
            self._run([_skill(777001, "Old Timer", WSH)])
        self.assertEqual([(100, "WAS", None, 0)], [tuple(r) for r in self._named("Old Timer")])

    def test_was_row_without_a_gsis_is_completed_not_duplicated(self):
        self.con.execute("INSERT INTO players(id,name,league,team,position,active)"
                         " VALUES(101,'Plain Back','nfl','WAS','RB',1)")
        self.con.commit()
        self._run([_skill(777002, "Plain Back", WSH)])
        rows = self._named("Plain Back")
        self.assertEqual(1, len(rows))
        self.assertEqual((101, "777002"), (rows[0]["id"], rows[0]["espn_id"]))

    def test_reviewed_kilmer_on_a_was_row_creates_no_player(self):
        self.con.execute("INSERT INTO players(id,name,league,team,position,nfl_gsis_id,active)"
                         " VALUES(102,'Billy Kilmer','nfl','WAS','QB','KIL638910',0)")
        self.con.commit()
        self._run([_skill(int(KILMER), "Billy Kilmer", WSH)])
        self.assertEqual([(102, "WAS", None, 0)], [tuple(r) for r in self._named("Billy Kilmer")])

    def test_two_rows_for_one_name_and_team_are_refused_not_guessed(self):
        self.con.execute("INSERT INTO players(id,name,league,team,position,active)"
                         " VALUES(103,'Twin Name','nfl','WAS','WR',0)")
        self.con.execute("INSERT INTO players(id,name,league,team,position,active)"
                         " VALUES(104,'Twin Name','nfl','WSH','WR',1)")
        self.con.commit()
        with self.assertRaisesRegex(RuntimeError, "'Twin Name': ambiguous_name_team_rows"):
            self._run([_skill(777003, "Twin Name", WSH)])


class RosterSyncFailureFailsTheStep(_TempDb):
    def setUp(self):
        super().setUp()
        self.con.execute("CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, league TEXT,"
                         " team TEXT, position TEXT, espn_id TEXT, nfl_gsis_id TEXT, active INTEGER,"
                         " updated_at TEXT)")
        create_roster_schema(self.con)
        self.con.commit()

    def test_main_returns_nonzero_when_a_league_is_not_applied(self):
        with patch.object(roster_sync, "DB", self.db_path), \
             patch.object(roster_sync.espn, "team_strength", return_value=[]):
            self.assertEqual(1, roster_sync.main(["nfl"]))

    def test_daily_job_counts_an_unapplied_roster_sync_as_a_failed_step(self):
        # The real news-lib.sh run_step/finish, a real `python roster_sync.py nfl`,
        # with ESPN returning no teams (patched in a sitecustomize, no network).
        scripts = os.path.join(os.path.dirname(HERE), "scripts")
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "sitecustomize.py"), "w") as fh:
                fh.write("import espn_client\nespn_client.team_strength = lambda league: []\n")
            log = os.path.join(tmp, "job.log")
            script = textwrap.dedent(f"""
                set -uo pipefail
                PY={sys.executable!r}; LOG={log!r}
                . {os.path.join(scripts, "news-lib.sh")!r}
                cd {HERE!r}
                run_step 60 roster_sync.py nfl
                finish
            """)
            env = dict(os.environ, LP_DB_PATH=self.db_path,
                       PYTHONPATH=os.pathsep.join([tmp, HERE]))
            done = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)
            out = open(log).read()
        self.assertEqual(1, done.returncode, out + done.stderr)
        self.assertIn("roster_sync.py(exit 1)", out)


if __name__ == "__main__":
    unittest.main()
