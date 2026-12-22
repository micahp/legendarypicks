"""Parser and storage checks on a real NBA official injury report (2026-12-22 5:45 PM ET).

Expected counts were taken from `pdftotext -layout` of the same file, independently of the
word-position parser: 113 player rows (78 Out, 3 Doubtful, 26 Questionable, 3 Probable,
3 Available) and 14 teams NOT YET SUBMITTED.
"""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))

import ingest_nba_injury_report as ingest
from roster_membership import create_roster_schema

PDF = os.path.join(os.path.dirname(__file__), "fixtures", "nba_injury_report_2026-12-22_05_45PM.pdf")


class ParseRealReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PDF, "rb") as fh:
            cls.report = ingest.parse_report(fh.read())

    def test_counts_match_the_text_layout(self):
        entries = self.report["entries"]
        self.assertEqual(len(entries), 113)
        counts = {s: sum(1 for e in entries if e["status"] == s) for s in ingest.STATUSES}
        self.assertEqual(counts, {"Out": 78, "Doubtful": 3, "Questionable": 26, "Probable": 3, "Available": 3})
        self.assertEqual(sum(1 for t in self.report["teams"] if not t["submitted"]), 14)
        self.assertEqual(self.report["published_at"].isoformat(), "2026-12-22T22:45:00+00:00")

    def test_wrapped_reasons_join_and_rows_keep_their_game(self):
        by_name = {e["player_name"]: e for e in self.report["entries"]}
        tre = by_name["Johnson, Tre"]
        self.assertEqual((tre["status"], tre["reason"], tre["matchup"], tre["team_name"]),
                         ("Questionable", "Injury/Illness - Right Knee Contusion / Bone Bruise",
                          "TOR@WAS", "Washington Wizards"))
        self.assertEqual(by_name["Watkins, Jamir"]["reason"], "Injury/Illness - Left ACL Repair / Surgery")
        self.assertEqual(by_name["Holmgren, Chet"]["team_name"], "Oklahoma City Thunder")
        self.assertEqual(by_name["Prince, Taurean"]["team_name"], "Detroit Pistons")

    def test_team_codes_come_from_the_matchup(self):
        self.assertEqual(ingest.team_code("LA Clippers", "GSW@LAC"), "LAC")
        self.assertEqual(ingest.team_code("Golden State Warriors", "GSW@LAC"), "GS")
        self.assertEqual(ingest.team_code("Portland Trail Blazers", "POR@BOS"), "POR")
        with self.assertRaises(ingest.ReportError):
            ingest.team_code("Boston Celtics", "GSW@LAC")

    def test_names(self):
        self.assertEqual(ingest.display_name("Porter Jr., Michael"), "Michael Porter Jr.")


class Resolve(unittest.TestCase):
    def test_team_and_name_with_short_first_name_and_family_name_first(self):
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT)")
        create_roster_schema(c)
        snap = c.execute("""INSERT INTO roster_snapshots (league, season, source, captured_at, published_at,
                source_checksum, source_payload, team_count, player_count, status)
            VALUES ('nba', 2027, 'nba.com:team-roster', 'x', 'x', 'x', '[]', 2, 4, 'published')""").lastrowid
        for pid, name, team in [(1, "Chris Cenac Jr.", "BOS"), (2, "Yang Hansen", "POR"),
                                (3, "Tre Johnson", "WSH"), (4, "Chris Smith", "LAL"), (5, "Christian Smith", "LAL")]:
            c.execute("INSERT INTO players VALUES (?, ?)", (pid, name))
            c.execute("""INSERT INTO roster_memberships (snapshot_id, player_id, source_player_key, team,
                    position, jersey, roster_status, display_name) VALUES (?, ?, ?, ?, 'G', '0', 'active', ?)""",
                      (snap, pid, str(pid), team, name))
        rows = {"BOS": [{"player_name": "Cenac Jr., Christopher"}], "POR": [{"player_name": "Yang, Hansen"}],
                "WSH": [{"player_name": "Johnson, Tre"}, {"player_name": "Nobody, Here"}],
                "LAL": [{"player_name": "Smith, Chris"}, {"player_name": "Smith, Chri"}],
                "NY": [{"player_name": "Johnson, Tre"}]}
        out = ingest.resolve(c, rows)
        self.assertEqual([r["player_id"] for r in rows["BOS"]], [1])
        self.assertEqual([r["player_id"] for r in rows["POR"]], [2])
        self.assertEqual([r["player_id"] for r in rows["WSH"]], [3, None])
        self.assertEqual(rows["LAL"][0]["player_id"], 4, "exact name wins")
        self.assertIsNone(rows["LAL"][1]["player_id"], "two short-name fits: not guessed")
        self.assertIsNone(rows["NY"][0]["player_id"], "a name on another team is not a match")
        self.assertEqual(out["unresolved"], 3)


if __name__ == "__main__":
    unittest.main()
