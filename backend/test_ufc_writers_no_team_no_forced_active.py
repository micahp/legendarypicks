"""Writers 2 to 5 of the UFC audit: no UFC insert stores a team or forces active=1.

Source-level guard. Each UFC insert into `players` must write NULL for `team` and NULL for
`active`. Membership lives in roster_memberships, and `active` is not a membership field. The
behavioural harvest path is covered in test_run_ufc_far_card_ingest.py.
"""

import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return fh.read()


class UfcInsertWriters(unittest.TestCase):
    def test_history_merge_creates_fighters_without_forced_active(self):
        for name in ("apply_ufc_history_merge.py", "apply_ufcstats_history_merge.py"):
            src = _read(name)
            self.assertIsNotNone(
                re.search(r"INSERT INTO players\(name,team,league,espn_id,active\)\s*"
                          r"VALUES\(\?,NULL,'ufc',\?,NULL\)", src), name)
            self.assertIsNone(re.search(r"VALUES\(\?,NULL,'ufc',\?,1\)", src), name)

    def test_reviewed_identity_does_not_force_active(self):
        src = _read("apply_reviewed_ufc_identity.py")
        match = re.search(r'if "active" in columns:\s*(?:#[^\n]*\n\s*)?names\.append\("active"\)\s*'
                          r"values\.append\((\w+)\)", src)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), "None")

    def test_bovada_ufc_mint_writes_explicit_null_active(self):
        src = _read(os.path.join("bovada_scraper", "direct.py"))
        self.assertIn("INSERT INTO players(name, team, league, active) VALUES(?,?,?,NULL)", src)
        self.assertNotIn('"INSERT INTO players(name, team, league) VALUES(?,?,?)",\n        (player_name, None, "ufc")', src)


if __name__ == "__main__":
    unittest.main()
